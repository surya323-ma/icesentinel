"""Typed data containers shared by the detection pipeline and the API."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional, Tuple


@dataclass
class DetectionParams:
    """Tunable parameters. Defaults reproduce the original HSV water range."""

    hsv_lower: Tuple[int, int, int] = (90, 30, 40)
    hsv_upper: Tuple[int, int, int] = (130, 255, 255)
    kernel_size: int = 7
    open_iterations: int = 2
    close_iterations: int = 3
    min_area_frac: float = 0.002      # ignore blobs smaller than 0.2% of the frame
    lake_width_km: float = 60.0       # real-world width of the visible frame
    process_width: int = 960          # frames are down-scaled to this width
    smoothing_alpha: float = 0.25     # EMA weight for new measurements (0..1)
    alert_zscore: float = 2.5         # rate-of-change anomaly threshold
    ignore_top_frac: float = 0.0      # crop out banners/watermarks at the top
    sample_every: int = 1             # analyse every Nth frame

    def validate(self) -> "DetectionParams":
        if not (0 <= self.smoothing_alpha <= 1):
            raise ValueError("smoothing_alpha must be between 0 and 1")
        if self.lake_width_km <= 0:
            raise ValueError("lake_width_km must be positive")
        if self.kernel_size < 1 or self.kernel_size % 2 == 0:
            raise ValueError("kernel_size must be a positive odd number")
        if self.sample_every < 1:
            raise ValueError("sample_every must be >= 1")
        if not (0 <= self.ignore_top_frac < 0.5):
            raise ValueError("ignore_top_frac must be in [0, 0.5)")
        for lo, hi in zip(self.hsv_lower, self.hsv_upper, strict=True):
            if lo > hi:
                raise ValueError("hsv_lower must not exceed hsv_upper")
        return self

    @classmethod
    def from_dict(cls, data: dict) -> "DetectionParams":
        known = {k: v for k, v in (data or {}).items() if k in cls.__dataclass_fields__ and v is not None}
        for key in ("hsv_lower", "hsv_upper"):
            if key in known:
                known[key] = tuple(int(x) for x in known[key])
        return cls(**known).validate()

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class FrameMetrics:
    """Measurements for one analysed frame (kilometre units)."""

    frame: int
    time_s: float
    detected: bool
    area_km2: float = 0.0
    length_km: float = 0.0
    mean_width_km: float = 0.0
    extent_km: float = 0.0          # horizontal extent (leftmost -> rightmost)
    shore_distance_km: float = 0.0
    orientation_deg: float = 0.0
    water_pct: float = 0.0          # open water as % of analysed area
    ice_pct: float = 0.0
    solidity: float = 0.0
    confidence: float = 0.0
    smoothed_extent_km: float = 0.0
    width_rate_km_per_s: float = 0.0
    alert: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Detection:
    """Raw per-frame detection output (pixel units) before scaling to km."""

    mask: "object"
    contour: Optional["object"] = None
    area_px: float = 0.0
    length_px: float = 0.0
    mean_width_px: float = 0.0
    extent_px: int = 0
    leftmost: Optional[Tuple[int, int]] = None
    rightmost: Optional[Tuple[int, int]] = None
    topmost: Optional[Tuple[int, int]] = None
    bottommost: Optional[Tuple[int, int]] = None
    orientation_deg: float = 0.0
    solidity: float = 0.0
    water_frac: float = 0.0
    confidence: float = 0.0
    extras: dict = field(default_factory=dict)
