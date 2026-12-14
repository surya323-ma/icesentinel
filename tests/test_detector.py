import numpy as np

from app.core.calibration import PixelScale
from app.core.detector import detect
from app.core.models import DetectionParams

from .conftest import synthetic_frame


def test_detects_blue_band():
    det = detect(synthetic_frame(), DetectionParams())
    assert det.contour is not None
    assert abs(det.water_frac - 0.24) < 0.02       # 40% wide x 60% tall band = 24%
    assert det.extent_px > 100
    assert 0 <= det.confidence <= 1


def test_no_water_means_no_detection():
    blank = np.full((180, 320, 3), 235, np.uint8)
    det = detect(blank, DetectionParams())
    assert det.contour is None and det.water_frac == 0


def test_ignore_top_fraction_removes_region():
    f = synthetic_frame()
    full = detect(f, DetectionParams())
    cropped = detect(f, DetectionParams(ignore_top_frac=0.5))
    assert cropped.area_px < full.area_px            # top half of the band is masked out


def test_small_speckle_is_filtered():
    f = np.full((180, 320, 3), 235, np.uint8)
    f[10:14, 10:14] = (155, 99, 32)
    assert detect(f, DetectionParams()).contour is None


def test_pixel_scale():
    s = PixelScale(60, 600)
    assert s.km_per_px == 0.1
    assert abs(s.length(100) - 10) < 1e-9
    assert abs(s.area(100) - 1.0) < 1e-9
    assert s.px_for_km(10) == 100
