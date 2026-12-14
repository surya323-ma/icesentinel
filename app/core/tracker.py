"""Temporal analysis: smoothing, rate-of-change, anomaly alerts, trend fitting."""
from __future__ import annotations

from collections import deque
from typing import Deque, List, Optional

import numpy as np


class ExponentialSmoother:
    """EMA filter to suppress frame-to-frame jitter in measurements."""

    def __init__(self, alpha: float = 0.25):
        self.alpha = alpha
        self.value: Optional[float] = None

    def update(self, x: float) -> float:
        self.value = x if self.value is None else self.alpha * x + (1 - self.alpha) * self.value
        return self.value


class BreakTracker:
    """Tracks the smoothed break extent and flags abnormally fast changes.

    The rate (km per second of video time) is computed on the smoothed series over a short window. A frame is
    alerted when its rate deviates from the rolling mean by more than ``zscore`` std-devs.
    """

    def __init__(self, fps: float, alpha: float = 0.25, zscore: float = 2.5, window: int = 90):
        self.fps = max(fps, 1e-6)
        self.smoother = ExponentialSmoother(alpha)
        self.zscore = zscore
        self.history: Deque[float] = deque(maxlen=window)
        self.rates: Deque[float] = deque(maxlen=window)

    def update(self, extent_km: float, dt_frames: int = 1) -> dict:
        smoothed = self.smoother.update(extent_km)
        rate = 0.0
        if self.history:
            dt_s = dt_frames / self.fps
            rate = (smoothed - self.history[-1]) / dt_s if dt_s > 0 else 0.0
        alert = False
        if len(self.rates) >= 15:
            mu, sd = float(np.mean(self.rates)), float(np.std(self.rates))
            alert = sd > 1e-9 and abs(rate - mu) > self.zscore * sd
        self.history.append(smoothed)
        self.rates.append(rate)
        return {"smoothed": smoothed, "rate_km_per_s": rate, "alert": alert}


def linear_trend(times_s: List[float], values: List[float]) -> dict:
    """Least-squares slope of a series (units per second of video time) and R^2."""
    if len(values) < 3:
        return {"slope_per_s": 0.0, "r2": 0.0}
    t = np.asarray(times_s, dtype=float)
    y = np.asarray(values, dtype=float)
    slope, intercept = np.polyfit(t, y, 1)
    pred = slope * t + intercept
    ss_res = float(np.sum((y - pred) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return {"slope_per_s": float(slope), "r2": float(r2)}


def classify_trend(slope_per_s: float, r2: float, tol: float = 0.05) -> str:
    if r2 < 0.2 or abs(slope_per_s) < tol:
        return "stable"
    return "widening" if slope_per_s > 0 else "narrowing"
