"""Drawing helpers that render the analytics HUD onto a frame (BGR, in-place)."""
from __future__ import annotations

from typing import Sequence

import cv2
import numpy as np

from .calibration import PixelScale
from .models import Detection, FrameMetrics

COLORS = {
    "primary": (212, 120, 0),     # BGR
    "secondary": (0, 140, 255),
    "accent": (62, 137, 16),
    "highlight": (0, 230, 230),
    "background": (45, 45, 45),
    "text": (240, 240, 240),
    "grid": (100, 100, 100),
    "alert": (69, 53, 220),
    "water": (155, 99, 32),
}
FONT = cv2.FONT_HERSHEY_SIMPLEX


def _text(img, s, org, scale=0.55, color=None, thick=1):
    cv2.putText(img, s, org, FONT, scale, color or COLORS["text"], thick, cv2.LINE_AA)


def blend_mask(frame: np.ndarray, mask: np.ndarray, alpha: float = 0.3) -> np.ndarray:
    tint = np.zeros_like(frame)
    tint[:] = COLORS["water"]
    tinted = np.where(mask[..., None] > 0, tint, frame)
    return cv2.addWeighted(frame, 1 - alpha, tinted, alpha, 0)


def _dashed_rect(img, x, y, w, h, color, dash=18, thick=2):
    for x0 in range(x, x + w, dash * 2):
        cv2.line(img, (x0, y), (min(x0 + dash, x + w), y), color, thick, cv2.LINE_AA)
        cv2.line(img, (x0, y + h), (min(x0 + dash, x + w), y + h), color, thick, cv2.LINE_AA)
    for y0 in range(y, y + h, dash * 2):
        cv2.line(img, (x, y0), (x, min(y0 + dash, y + h)), color, thick, cv2.LINE_AA)
        cv2.line(img, (x + w, y0), (x + w, min(y0 + dash, y + h)), color, thick, cv2.LINE_AA)


def _panel(img, x, y, w, h, alpha=0.78):
    overlay = img.copy()
    cv2.rectangle(overlay, (x, y), (x + w, y + h), COLORS["background"], -1)
    cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)
    cv2.rectangle(img, (x, y), (x + w, y + h), COLORS["primary"], 1)


def draw_banner(img, title: str, time_s: float):
    h, w = img.shape[:2]
    bar = max(36, h // 16)
    cv2.rectangle(img, (0, 0), (w, bar), COLORS["background"], -1)
    scale = max(0.55, w / 1500)
    _text(img, title, (14, int(bar * 0.68)), scale, thick=2)
    clock = f"T+ {int(time_s // 60):02d}:{time_s % 60:05.2f}"
    (tw, _), _ = cv2.getTextSize(clock, FONT, 0.55, 1)
    _text(img, clock, (w - tw - 14, int(bar * 0.66)), 0.55)
    return bar


def draw_detection(img, det: Detection):
    if det.contour is None:
        return
    cv2.drawContours(img, [det.contour], -1, COLORS["accent"], 3, cv2.LINE_AA)
    x, y, w, h = cv2.boundingRect(det.contour)
    _dashed_rect(img, x, y, w, h, COLORS["primary"])
    ly = max(det.leftmost[1] - 24, 50)
    cv2.arrowedLine(img, (det.leftmost[0], ly), (det.rightmost[0], ly), COLORS["highlight"], 2, cv2.LINE_AA, tipLength=0.02)
    cv2.arrowedLine(img, (det.rightmost[0], ly), (det.leftmost[0], ly), COLORS["highlight"], 2, cv2.LINE_AA, tipLength=0.02)
    for p, c in ((det.leftmost, "highlight"), (det.rightmost, "highlight"), (det.topmost, "secondary"), (det.bottommost, "secondary")):
        cv2.circle(img, p, 5, COLORS[c], -1, cv2.LINE_AA)


def hud_scale(img) -> float:
    """HUD elements shrink on small frames so they never swallow the picture."""
    return max(0.6, min(1.0, img.shape[1] / 960))


def draw_metrics_panel(img, m: FrameMetrics, y0: int):
    s = hud_scale(img)
    pw, ph = int(330 * s), int(176 * s)
    _panel(img, 10, y0, pw, ph)
    _text(img, "ICE BREAK MEASUREMENTS", (20, y0 + int(24 * s)), 0.6 * s, COLORS["secondary"], 2)
    cv2.line(img, (20, y0 + int(32 * s)), (pw, y0 + int(32 * s)), COLORS["grid"], 1)
    rows = [
        f"Extent:        {m.extent_km:6.2f} km",
        f"Mean width:    {m.mean_width_km:6.2f} km",
        f"Length:        {m.length_km:6.2f} km",
        f"Open water:    {m.area_km2:6.1f} sq km ({m.water_pct:.0f}%)",
        f"From shore:    {m.shore_distance_km:6.2f} km",
        f"Change:        {m.width_rate_km_per_s:+6.2f} km/s",
    ]
    for i, r in enumerate(rows):
        _text(img, r, (20, y0 + int(55 * s) + i * int(20 * s)), 0.48 * s)


def draw_trend_graph(img, series: Sequence[float], alerts: Sequence[bool]):
    h, w = img.shape[:2]
    sc = hud_scale(img)
    gw, gh = int(230 * sc), int(110 * sc)
    gx, gy = w - gw - 14, max(36, h // 16) + 10
    _panel(img, gx, gy, gw, gh)
    _text(img, "EXTENT TREND (km)", (gx + 10, gy + int(18 * sc)), 0.45 * sc)
    recent = list(series[-60:])
    flags = list(alerts[-60:])
    if len(recent) < 2:
        return
    lo, hi = min(recent), max(recent)
    span = hi - lo if hi > lo else 1.0
    n = len(recent)
    pts = [
        (gx + 10 + int(i * (gw - 20) / (n - 1)), gy + gh - 12 - int((v - lo) / span * (gh - 44 * sc)))
        for i, v in enumerate(recent)
    ]
    for i in range(1, n):
        cv2.line(img, pts[i - 1], pts[i], COLORS["secondary"], 2, cv2.LINE_AA)
    for p, f in zip(pts, flags, strict=False):
        if f:
            cv2.circle(img, p, 3, COLORS["alert"], -1, cv2.LINE_AA)
    _text(img, f"{hi:.1f}", (gx + gw - 44, gy + 34), 0.38, COLORS["grid"])
    _text(img, f"{lo:.1f}", (gx + gw - 44, gy + gh - 4), 0.38, COLORS["grid"])


def draw_gauge(img, confidence: float):
    h, w = img.shape[:2]
    cx, cy, r = w - 70, h - 90, 34
    cv2.ellipse(img, (cx, cy), (r, r), 0, 135, 405, COLORS["background"], -1)
    cv2.ellipse(img, (cx, cy), (r, r), 0, 135, 405, COLORS["grid"], 2, cv2.LINE_AA)
    cv2.ellipse(img, (cx, cy), (r, r), 0, 135, 135 + 270 * confidence, COLORS["secondary"], 4, cv2.LINE_AA)
    _text(img, f"{int(confidence * 100)}%", (cx - 17, cy + 5), 0.5)
    _text(img, "CONFIDENCE", (cx - 38, cy + r + 18), 0.4)


def draw_scale_bar(img, scale: PixelScale):
    h, w = img.shape[:2]
    km = 10 if scale.lake_width_km >= 40 else 5 if scale.lake_width_km >= 15 else 1
    px = scale.px_for_km(km)
    x0, y = 16, h - 26
    cv2.rectangle(img, (x0 - 6, y - 22), (x0 + px + 62, y + 12), COLORS["background"], -1)
    cv2.line(img, (x0, y), (x0 + px, y), COLORS["text"], 2, cv2.LINE_AA)
    for xx in (x0, x0 + px):
        cv2.line(img, (xx, y - 5), (xx, y + 5), COLORS["text"], 2, cv2.LINE_AA)
    _text(img, f"{km} km", (x0 + px + 8, y + 5), 0.5)


def draw_alert(img, bar_h: int):
    h, w = img.shape[:2]
    label = "RAPID CHANGE"
    (tw, th), _ = cv2.getTextSize(label, FONT, 0.6, 2)
    x = (w - tw) // 2
    cv2.rectangle(img, (x - 12, bar_h + 8), (x + tw + 12, bar_h + 14 + th + 8), COLORS["alert"], -1)
    _text(img, label, (x, bar_h + 14 + th), 0.6, thick=2)


def render_frame(
    frame: np.ndarray,
    det: Detection,
    metrics: FrameMetrics,
    scale: PixelScale,
    series: Sequence[float],
    alerts: Sequence[bool],
    title: str,
    frame_idx: int,
    total_frames: int,
) -> np.ndarray:
    out = blend_mask(frame, det.mask)
    bar = draw_banner(out, title, metrics.time_s)
    if det.contour is not None:
        draw_detection(out, det)
        draw_metrics_panel(out, metrics, bar + 10)
        draw_trend_graph(out, series, alerts)
        draw_gauge(out, metrics.confidence)
        if metrics.alert:
            draw_alert(out, bar)
    else:
        _text(out, "NO ICE BREAK DETECTED", (16, bar + 30), 0.7, COLORS["alert"], 2)
    draw_scale_bar(out, scale)
    h = out.shape[0]
    _text(out, f"Frame {frame_idx + 1}/{total_frames}", (16, h - 40), 0.42, COLORS["grid"])
    return out
