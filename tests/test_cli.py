import json

from app.cli import main


def test_cli_preview_and_analyze(synthetic_video, tmp_path):
    assert main(["preview", str(synthetic_video), "-t", "1", "-o", str(tmp_path / "p.jpg"), "--width", "320"]) == 0
    assert (tmp_path / "p.jpg").exists()
    assert main(["analyze", str(synthetic_video), "-o", str(tmp_path / "out"), "--width", "320", "--sample-every", "5"]) == 0
    assert json.loads((tmp_path / "out" / "summary.json").read_text())["frames_analysed"] == 6


def test_cli_bad_file_returns_error(tmp_path):
    assert main(["analyze", str(tmp_path / "missing.mp4"), "-o", str(tmp_path)]) == 2
