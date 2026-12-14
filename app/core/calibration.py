"""Pixel <-> kilometre conversion."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PixelScale:
    """Linear scale derived from the real-world width the frame covers."""

    lake_width_km: float
    frame_width_px: int

    @property
    def km_per_px(self) -> float:
        return self.lake_width_km / float(self.frame_width_px)

    def length(self, px: float) -> float:
        return px * self.km_per_px

    def area(self, px2: float) -> float:
        return px2 * self.km_per_px ** 2

    def px_for_km(self, km: float) -> int:
        return max(1, int(round(km / self.km_per_px)))
