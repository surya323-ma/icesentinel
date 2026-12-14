"""Exports: CSV, JSON summary, trend chart, poster frame."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, List

import cv2
import numpy as np

from .models import FrameMetrics
from .tracker import classify_trend, linear_trend


def write_csv(path: Path, rows: List[FrameMetrics]) -> None:
    if not rows:
        path.write_text("")
        return
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].to_dict().keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.to_dict().items()})


def build_summary(rows: List[FrameMetrics], meta: Dict) -> Dict:
    det = [r for r in rows if r.detected]
    summary: Dict = {**meta, "frames_analysed": len(rows), "frames_detected": len(det)}
    if not det:
        summary["status"] = "no_detection"
        return summary

    def stat(attr: str) -> Dict[str, float]:
        v = np.array([getattr(r, attr) for r in det], dtype=float)
        return {"min": round(float(v.min()), 3), "max": round(float(v.max()), 3), "mean": round(float(v.mean()), 3), "last": round(float(v[-1]), 3)}

    t = [r.time_s for r in det]
    extent_trend = linear_trend(t, [r.smoothed_extent_km for r in det])
    water_trend = linear_trend(t, [r.water_pct for r in det])
    peak = max(det, key=lambda r: abs(r.width_rate_km_per_s))
    summary.update(
        status="ok",
        detection_rate=round(len(det) / len(rows), 3),
        extent_km=stat("extent_km"),
        mean_width_km=stat("mean_width_km"),
        area_km2=stat("area_km2"),
        water_pct=stat("water_pct"),
        ice_pct=stat("ice_pct"),
        confidence=stat("confidence"),
        extent_trend={**extent_trend, "label": classify_trend(extent_trend["slope_per_s"], extent_trend["r2"])},
        water_trend={**water_trend, "label": classify_trend(water_trend["slope_per_s"], water_trend["r2"], tol=0.1)},
        alert_frames=int(sum(r.alert for r in rows)),
        fastest_change={"time_s": round(peak.time_s, 2), "km_per_s": round(peak.width_rate_km_per_s, 3)},
    )
    return summary


def write_summary(path: Path, summary: Dict) -> None:
    path.write_text(json.dumps(summary, indent=2))


def plot_trends(path: Path, rows: List[FrameMetrics]) -> bool:
    det = [r for r in rows if r.detected]
    if len(det) < 2:
        return False
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = [r.time_s for r in det]
    fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    axes[0].plot(t, [r.extent_km for r in det], color="#9db4c8", lw=1, label="raw")
    axes[0].plot(t, [r.smoothed_extent_km for r in det], color="#0b6bcb", lw=2, label="smoothed")
    al = [r for r in det if r.alert]
    if al:
        axes[0].scatter([r.time_s for r in al], [r.smoothed_extent_km for r in al], color="#dc3545", s=14, zorder=3, label="rapid change")
    axes[0].set_ylabel("Extent (km)")
    axes[0].legend(loc="best", fontsize=8)
    axes[1].plot(t, [r.mean_width_km for r in det], color="#e07b00", lw=2)
    axes[1].set_ylabel("Mean width (km)")
    axes[2].plot(t, [r.water_pct for r in det], color="#107a3e", lw=2, label="open water")
    axes[2].plot(t, [r.ice_pct for r in det], color="#6c757d", lw=1.5, label="ice")
    axes[2].set_ylabel("Cover (%)")
    axes[2].set_xlabel("Time (s)")
    axes[2].legend(loc="best", fontsize=8)
    for ax in axes:
        ax.grid(alpha=0.3)
    fig.suptitle("IceSentinel - ice break trend analysis")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return True


def save_poster(path: Path, frame: np.ndarray) -> None:
    cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
