"""Video reading / writing. Output is H.264 via an FFmpeg pipe (browser-playable)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Iterator, Optional, Tuple

import cv2
import numpy as np


class VideoInfo:
    def __init__(self, width: int, height: int, fps: float, frames: int):
        self.width, self.height, self.fps, self.frames = width, height, fps, frames

    @property
    def duration_s(self) -> float:
        return self.frames / self.fps if self.fps else 0.0


def probe(path: str | Path) -> VideoInfo:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(f"Could not open video: {path}")
    info = VideoInfo(
        int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        float(cap.get(cv2.CAP_PROP_FPS)) or 25.0,
        int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
    )
    cap.release()
    if info.width <= 0 or info.height <= 0 or info.frames <= 0:
        raise ValueError("Video appears to be empty or unreadable")
    return info


def resize_to_width(frame: np.ndarray, width: int) -> np.ndarray:
    h, w = frame.shape[:2]
    if w <= width:
        return frame
    new_h = int(round(h * width / w)) // 2 * 2
    return cv2.resize(frame, (width // 2 * 2, new_h), interpolation=cv2.INTER_AREA)


def read_frames(path: str | Path, target_width: int) -> Iterator[Tuple[int, np.ndarray]]:
    cap = cv2.VideoCapture(str(path))
    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            yield idx, resize_to_width(frame, target_width)
            idx += 1
    finally:
        cap.release()


def read_frame_at(path: str | Path, time_s: float, target_width: int) -> np.ndarray:
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(time_s * fps)))
        ok, frame = cap.read()
        if not ok:
            raise ValueError("Could not read a frame at that time")
        return resize_to_width(frame, target_width)
    finally:
        cap.release()


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


class VideoWriter:
    """Writes H.264 MP4 through FFmpeg when available, else OpenCV's mp4v fallback."""

    def __init__(self, path: str | Path, width: int, height: int, fps: float):
        self.path = Path(path)
        self.proc: Optional[subprocess.Popen] = None
        self.cv_writer = None
        if ffmpeg_available():
            cmd = [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", f"{fps:.3f}",
                "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(self.path),
            ]
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        else:
            self.cv_writer = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))

    def write(self, frame: np.ndarray) -> None:
        if self.proc and self.proc.stdin:
            self.proc.stdin.write(frame.tobytes())
        elif self.cv_writer:
            self.cv_writer.write(frame)

    def close(self) -> None:
        if self.proc:
            if self.proc.stdin:
                self.proc.stdin.close()
            self.proc.wait()
        if self.cv_writer:
            self.cv_writer.release()

    def abort(self) -> None:
        if self.proc:
            self.proc.kill()
        elif self.cv_writer:
            self.cv_writer.release()


def convert(src: str | Path, dst: str | Path) -> bool:
    """Convert the annotated MP4 to another container (avi / mov / webm). Needs FFmpeg."""
    if not ffmpeg_available():
        return False
    ext = Path(dst).suffix.lower()
    codec = {".avi": ["-c:v", "mpeg4", "-q:v", "4"], ".webm": ["-c:v", "libvpx-vp9", "-b:v", "1M", "-deadline", "realtime", "-cpu-used", "8"]}.get(
        ext, ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]
    )
    res = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-an", *codec, str(dst)])
    return res.returncode == 0
