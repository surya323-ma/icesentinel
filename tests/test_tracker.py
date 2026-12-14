import pytest

from app.core.models import DetectionParams
from app.core.tracker import BreakTracker, ExponentialSmoother, classify_trend, linear_trend


def test_ema_converges():
    s = ExponentialSmoother(0.5)
    assert s.update(10) == 10
    assert s.update(20) == 15


def test_linear_trend_and_label():
    t = list(range(0, 60, 2))
    tr = linear_trend(t, [0.5 * x for x in t])
    assert tr["slope_per_s"] == pytest.approx(0.5)
    assert tr["r2"] == pytest.approx(1.0)
    assert classify_trend(tr["slope_per_s"], tr["r2"]) == "widening"
    assert classify_trend(-1.0, 0.9) == "narrowing"
    assert classify_trend(0.0, 0.9) == "stable"


def test_alert_fires_on_sudden_jump():
    tr = BreakTracker(fps=10, alpha=1.0, zscore=3)
    for i in range(40):
        r = tr.update(10 + 0.01 * (i % 3))
    assert not r["alert"]
    assert tr.update(40)["alert"]


def test_param_validation():
    with pytest.raises(ValueError):
        DetectionParams(kernel_size=4).validate()
    with pytest.raises(ValueError):
        DetectionParams(lake_width_km=0).validate()
    with pytest.raises(ValueError):
        DetectionParams(hsv_lower=(100, 0, 0), hsv_upper=(50, 255, 255)).validate()
    assert DetectionParams.from_dict({"lake_width_km": 30, "bogus": 1}).lake_width_km == 30
