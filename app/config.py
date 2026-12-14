"""Runtime configuration, read from environment variables (12-factor style)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("DATA_DIR", "./data")).resolve())
    max_upload_mb: int = field(default_factory=lambda: _env_int("MAX_UPLOAD_MB", 100))
    max_process_width: int = field(default_factory=lambda: _env_int("MAX_PROCESS_WIDTH", 960))
    max_concurrent_jobs: int = field(default_factory=lambda: _env_int("MAX_CONCURRENT_JOBS", 1))
    job_ttl_hours: int = field(default_factory=lambda: _env_int("JOB_TTL_HOURS", 6))
    max_video_seconds: int = field(default_factory=lambda: _env_int("MAX_VIDEO_SECONDS", 180))
    allowed_extensions: tuple = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".wmv")
    allowed_formats: tuple = ("mp4", "avi", "mov", "webm")

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


def get_settings() -> Settings:
    s = Settings()
    s.jobs_dir.mkdir(parents=True, exist_ok=True)
    return s
