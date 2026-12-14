"""Command-line interface:  python -m app.cli {analyze,preview,serve} ..."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

from .core import video_io
from .core.models import DetectionParams
from .core.pipeline import analyze_frame, analyze_video


def _params(a) -> DetectionParams:
    return DetectionParams(
        lake_width_km=a.lake_width_km, sample_every=a.sample_every, smoothing_alpha=a.smoothing,
        process_width=a.width, ignore_top_frac=a.ignore_top,
        hsv_lower=tuple(a.hsv_lower), hsv_upper=tuple(a.hsv_upper),
    ).validate()


def cmd_analyze(a) -> int:
    from tqdm import tqdm

    bar = tqdm(total=100, desc="Analysing", unit="%", bar_format="{l_bar}{bar}| {n:.0f}/{total}% {postfix}")
    last = [0.0]

    def cb(p: float, msg: str) -> None:
        bar.update((p - last[0]) * 100)
        last[0] = p
        bar.set_postfix_str(msg)

    res = analyze_video(a.input, a.output, _params(a), a.formats, cb)
    bar.close()
    print(json.dumps(res["summary"], indent=2) if a.json else f"Done. Files in {Path(a.output).resolve()}:")
    for k, v in res["files"].items():
        print(f"  {k:14s} {v}")
    return 0


def cmd_preview(a) -> int:
    p = _params(a)
    frame = video_io.read_frame_at(a.input, a.time, p.process_width)
    rendered, m = analyze_frame(frame, p)
    out = Path(a.output)
    cv2.imwrite(str(out), rendered)
    print(f"Saved {out}\n{json.dumps(m.to_dict(), indent=2)}")
    return 0


def cmd_serve(a) -> int:
    import uvicorn

    uvicorn.run("app.main:app", host=a.host, port=a.port, reload=a.reload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="icesentinel", description="Lake ice break detection toolkit")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("input", help="video file")
        p.add_argument("--lake-width-km", type=float, default=60.0)
        p.add_argument("--sample-every", type=int, default=1)
        p.add_argument("--smoothing", type=float, default=0.25)
        p.add_argument("--width", type=int, default=960, help="processing width in px")
        p.add_argument("--ignore-top", type=float, default=0.0, help="fraction of frame height to ignore")
        p.add_argument("--hsv-lower", type=int, nargs=3, default=[90, 30, 40], metavar=("H", "S", "V"))
        p.add_argument("--hsv-upper", type=int, nargs=3, default=[130, 255, 255], metavar=("H", "S", "V"))

    p = sub.add_parser("analyze", help="process a whole video")
    common(p)
    p.add_argument("-o", "--output", default="output")
    p.add_argument("--formats", nargs="+", default=["mp4"], choices=["mp4", "avi", "mov", "webm"])
    p.add_argument("--json", action="store_true", help="print the full JSON summary")
    p.set_defaults(fn=cmd_analyze)

    p = sub.add_parser("preview", help="analyse one frame and save the overlay image")
    common(p)
    p.add_argument("-t", "--time", type=float, default=0.0, help="timestamp in seconds")
    p.add_argument("-o", "--output", default="preview.jpg")
    p.set_defaults(fn=cmd_preview)

    p = sub.add_parser("serve", help="start the web dashboard")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true")
    p.set_defaults(fn=cmd_serve)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
