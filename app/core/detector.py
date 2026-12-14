"""Open-water / ice-break segmentation using HSV colour thresholds and contour analysis."""
from __future__ import annotations

from typing import Optional

import cv2
import numpy as np

from .models import Detection, DetectionParams


def build_mask(frame_bgr: np.ndarray, params: DetectionParams) -> np.ndarray:
    """Binary mask (0/255) of open water: HSV threshold + morphological clean-up."""
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(params.hsv_lower, np.uint8), np.array(params.hsv_upper, np.uint8))

    if params.ignore_top_frac > 0:
        mask[: int(mask.shape[0] * params.ignore_top_frac), :] = 0

    kernel = np.ones((params.kernel_size, params.kernel_size), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=params.open_iterations)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=params.close_iterations)
    return mask


def largest_contour(mask: np.ndarray, min_area_px: float = 0.0) -> Optional[np.ndarray]:
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    best = max(contours, key=cv2.contourArea)
    return best if cv2.contourArea(best) >= min_area_px else None


def _confidence(area_frac: float, solidity: float) -> float:
    """Heuristic 0..1 score: big, compact blobs are more trustworthy than speckle."""
    size_score = min(1.0, area_frac / 0.05)
    return float(np.clip(0.6 * size_score + 0.4 * solidity, 0.0, 1.0))


def detect(frame_bgr: np.ndarray, params: DetectionParams) -> Detection:
    """Detect the main ice break (largest open-water region) in a single frame."""
    h, w = frame_bgr.shape[:2]
    mask = build_mask(frame_bgr, params)
    analysed_px = float(h * w) * (1.0 - params.ignore_top_frac)
    water_frac = float(np.count_nonzero(mask)) / max(analysed_px, 1.0)

    contour = largest_contour(mask, min_area_px=params.min_area_frac * h * w)
    if contour is None:
        return Detection(mask=mask, water_frac=water_frac)

    area = float(cv2.contourArea(contour))
    (_, _), (rw, rh), angle = cv2.minAreaRect(contour)
    length = float(max(rw, rh))
    mean_width = area / length if length > 0 else 0.0

    # minAreaRect angle -> orientation of the long axis in 0..180 degrees
    orientation = float(angle if rw >= rh else angle + 90.0) % 180.0

    hull_area = float(cv2.contourArea(cv2.convexHull(contour)))
    solidity = area / hull_area if hull_area > 0 else 0.0

    pts = contour[:, 0, :]
    left = tuple(int(v) for v in pts[pts[:, 0].argmin()])
    right = tuple(int(v) for v in pts[pts[:, 0].argmax()])
    top = tuple(int(v) for v in pts[pts[:, 1].argmin()])
    bottom = tuple(int(v) for v in pts[pts[:, 1].argmax()])

    return Detection(
        mask=mask,
        contour=contour,
        area_px=area,
        length_px=length,
        mean_width_px=mean_width,
        extent_px=right[0] - left[0],
        leftmost=left,
        rightmost=right,
        topmost=top,
        bottommost=bottom,
        orientation_deg=orientation,
        solidity=solidity,
        water_frac=water_frac,
        confidence=_confidence(area / (h * w), solidity),
    )
