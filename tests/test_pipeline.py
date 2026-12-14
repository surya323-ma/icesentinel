import json
import threading

import pytest

from app.core.models import DetectionParams
from app.core.pipeline import Cancelled, analyze_frame, analyze_video

from .conftest import synthetic_frame


def test_full_pipeline_outputs(synthetic_video, tmp_path):
    res = analyze_video(synthetic_video, tmp_path, DetectionParams(process_width=320), formats=("mp4",))
    for name in ("annotated.mp4", "metrics.csv", "summary.json", "trend.png", "poster.jpg"):
        assert (tmp_path / name).stat().st_size > 0, name
    s = json.loads((tmp_path / "summary.json").read_text())
    assert s["status"] == "ok" and s["frames_analysed"] == 30
    assert s["water_trend"]["label"] == "widening"          # water band grows through the clip
    assert res["files"]["video_mp4"] == "annotated.mp4"


def test_sampling_reduces_rows(synthetic_video, tmp_path):
    res = analyze_video(synthetic_video, tmp_path, DetectionParams(process_width=320, sample_every=3))
    assert res["rows"] == 10


def test_cancel(synthetic_video, tmp_path):
    ev = threading.Event()
    ev.set()
    with pytest.raises(Cancelled):
        analyze_video(synthetic_video, tmp_path, DetectionParams(process_width=320), cancel=ev)


def test_analyze_frame_returns_overlay():
    img, m = analyze_frame(synthetic_frame(640, 360), DetectionParams())
    assert m.detected and img.shape[1] == 640
