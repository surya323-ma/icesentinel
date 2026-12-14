"""End-to-end video analysis pipeline."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from . import report, video_io
from .calibration import PixelScale
from .detector import detect
from .models import DetectionParams, FrameMetrics
from .overlay import render_frame
from .tracker import BreakTracker

ProgressCb = Callable[[float, str], None]
TITLE = "ICESENTINEL | LAKE ICE BREAK ANALYSIS"


class Cancelled(Exception):
    """Raised when a job is cancelled mid-run."""


def measure(det, scale: PixelScale, frame: int, time_s: float, tracker: BreakTracker, dt_frames: int) -> FrameMetrics:
    """Convert a pixel-space Detection into a km-space FrameMetrics row."""
    if det.contour is None:
        t = tracker.update(tracker.smoother.value or 0.0, dt_frames)
        return FrameMetrics(frame=frame, time_s=time_s, detected=False, water_pct=det.water_frac * 100,
                            ice_pct=100 - det.water_frac * 100, smoothed_extent_km=t["smoothed"])
    extent_km = scale.length(det.extent_px)
    t = tracker.update(extent_km, dt_frames)
    return FrameMetrics(
        frame=frame, time_s=time_s, detected=True,
        area_km2=scale.area(det.area_px), length_km=scale.length(det.length_px),
        mean_width_km=scale.length(det.mean_width_px), extent_km=extent_km,
        shore_distance_km=scale.length(det.leftmost[0]), orientation_deg=det.orientation_deg,
        water_pct=det.water_frac * 100, ice_pct=100 - det.water_frac * 100, solidity=det.solidity,
        confidence=det.confidence, smoothed_extent_km=t["smoothed"],
        width_rate_km_per_s=t["rate_km_per_s"], alert=t["alert"],
    )


def analyze_video(
    input_path: str | Path,
    output_dir: str | Path,
    params: Optional[DetectionParams] = None,
    formats: Sequence[str] = ("mp4",),
    progress: Optional[ProgressCb] = None,
    cancel: Optional[threading.Event] = None,
) -> Dict:
    """Run detection on every Nth frame, render the annotated video and export reports."""
    params = (params or DetectionParams()).validate()
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    info = video_io.probe(input_path)
    started = time.time()

    first = next(video_io.read_frames(input_path, params.process_width))[1]
    h, w = first.shape[:2]
    scale = PixelScale(params.lake_width_km, w)
    tracker = BreakTracker(info.fps, params.smoothing_alpha, params.alert_zscore)
    out_fps = info.fps / params.sample_every
    video_path = out / "annotated.mp4"
    writer = video_io.VideoWriter(video_path, w, h, out_fps)

    rows: List[FrameMetrics] = []
    series: List[float] = []
    alerts: List[bool] = []
    poster_saved = False
    best_poster_conf = -1.0
    total = max(1, info.frames // params.sample_every)

    try:
        for idx, frame in video_io.read_frames(input_path, params.process_width):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if idx % params.sample_every:
                continue
            det = detect(frame, params)
            m = measure(det, scale, idx, idx / info.fps, tracker, params.sample_every)
            rows.append(m)
            series.append(m.smoothed_extent_km)
            alerts.append(m.alert)
            rendered = render_frame(frame, det, m, scale, series, alerts, TITLE, len(rows) - 1, total)
            writer.write(rendered)
            if m.detected and m.confidence > best_poster_conf:
                best_poster_conf, best_poster = m.confidence, rendered
                poster_saved = True
            if progress and len(rows) % 5 == 0:
                progress(min(0.95, len(rows) / total), f"Analysing frame {len(rows)}/{total}")
        writer.close()
    except BaseException:
        writer.abort()
        raise

    files = {"video_mp4": "annotated.mp4"}
    if progress:
        progress(0.96, "Exporting reports")
    report.write_csv(out / "metrics.csv", rows)
    files["metrics_csv"] = "metrics.csv"
    if report.plot_trends(out / "trend.png", rows):
        files["trend_png"] = "trend.png"
    if poster_saved:
        report.save_poster(out / "poster.jpg", best_poster)
        files["poster"] = "poster.jpg"

    for fmt in formats:
        fmt = fmt.lower().lstrip(".")
        if fmt == "mp4":
            continue
        if progress:
            progress(0.97, f"Converting to {fmt.upper()}")
        if video_io.convert(video_path, out / f"annotated.{fmt}"):
            files[f"video_{fmt}"] = f"annotated.{fmt}"

    summary = report.build_summary(rows, {
        "source_resolution": f"{info.width}x{info.height}", "processed_resolution": f"{w}x{h}",
        "fps": round(info.fps, 3), "duration_s": round(info.duration_s, 2),
        "lake_width_km": params.lake_width_km, "km_per_pixel": round(scale.km_per_px, 5),
        "processing_seconds": round(time.time() - started, 1), "params": params.to_dict(),
    })
    report.write_summary(out / "summary.json", summary)
    files["summary_json"] = "summary.json"
    if progress:
        progress(1.0, "Done")
    return {"summary": summary, "files": files, "rows": len(rows)}


def analyze_frame(frame, params: DetectionParams):
    """Single-image analysis used by the live-preview endpoint. Returns (rendered, metrics)."""
    params = params.validate()
    from .video_io import resize_to_width

    frame = resize_to_width(frame, params.process_width)
    scale = PixelScale(params.lake_width_km, frame.shape[1])
    tracker = BreakTracker(25.0, params.smoothing_alpha, params.alert_zscore)
    det = detect(frame, params)
    m = measure(det, scale, 0, 0.0, tracker, 1)
    rendered = render_frame(frame, det, m, scale, [m.smoothed_extent_km], [False], TITLE, 0, 1)
    return rendered, m
