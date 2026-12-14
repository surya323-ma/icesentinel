"""Background job manager: queue, progress, persistence, cancellation, expiry."""
from __future__ import annotations

import json
import shutil
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from ..config import Settings
from ..core.models import DetectionParams
from ..core.pipeline import Cancelled, analyze_video

TERMINAL = {"done", "failed", "cancelled"}


@dataclass
class JobRecord:
    id: str
    filename: str
    status: str = "queued"          # queued | running | done | failed | cancelled
    progress: float = 0.0
    message: str = "Queued"
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    params: dict = field(default_factory=dict)
    formats: List[str] = field(default_factory=lambda: ["mp4"])
    summary: Optional[dict] = None
    files: Dict[str, str] = field(default_factory=dict)
    error: Optional[str] = None

    def public(self) -> dict:
        return asdict(self)


class JobManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.pool = ThreadPoolExecutor(max_workers=settings.max_concurrent_jobs, thread_name_prefix="job")
        self.jobs: Dict[str, JobRecord] = {}
        self.cancel_flags: Dict[str, threading.Event] = {}
        self.lock = threading.Lock()
        self._load_existing()

    # -- paths -----------------------------------------------------------------
    def job_dir(self, job_id: str) -> Path:
        return self.settings.jobs_dir / job_id

    def _persist(self, rec: JobRecord) -> None:
        d = self.job_dir(rec.id)
        d.mkdir(parents=True, exist_ok=True)
        (d / "job.json").write_text(json.dumps(rec.public()))

    def _load_existing(self) -> None:
        for p in self.settings.jobs_dir.glob("*/job.json"):
            try:
                rec = JobRecord(**json.loads(p.read_text()))
            except Exception:
                continue
            if rec.status in ("queued", "running"):      # server restarted mid-job
                rec.status, rec.error, rec.message = "failed", "Server restarted while the job was running", "Failed"
                self._persist(rec)
            self.jobs[rec.id] = rec

    # -- API -------------------------------------------------------------------
    def create(self, filename: str, params: DetectionParams, formats: List[str]) -> JobRecord:
        rec = JobRecord(id=uuid.uuid4().hex[:12], filename=filename, params=params.to_dict(), formats=formats)
        with self.lock:
            self.jobs[rec.id] = rec
            self.cancel_flags[rec.id] = threading.Event()
        self.job_dir(rec.id).mkdir(parents=True, exist_ok=True)
        self._persist(rec)
        return rec

    def submit(self, rec: JobRecord, input_path: Path) -> None:
        self.pool.submit(self._run, rec.id, input_path)

    def get(self, job_id: str) -> Optional[JobRecord]:
        return self.jobs.get(job_id)

    def list(self) -> List[JobRecord]:
        return sorted(self.jobs.values(), key=lambda r: r.created_at, reverse=True)

    def cancel(self, job_id: str) -> bool:
        rec = self.jobs.get(job_id)
        if not rec or rec.status in TERMINAL:
            return False
        self.cancel_flags[job_id].set()
        if rec.status == "queued":
            self._finish(rec, "cancelled", message="Cancelled")
        return True

    def delete(self, job_id: str) -> bool:
        rec = self.jobs.get(job_id)
        if not rec:
            return False
        if rec.status not in TERMINAL:
            self.cancel(job_id)
        with self.lock:
            self.jobs.pop(job_id, None)
            self.cancel_flags.pop(job_id, None)
        shutil.rmtree(self.job_dir(job_id), ignore_errors=True)
        return True

    def cleanup_expired(self) -> int:
        cutoff = time.time() - self.settings.job_ttl_hours * 3600
        stale = [j.id for j in self.jobs.values() if j.status in TERMINAL and (j.finished_at or j.created_at) < cutoff]
        for jid in stale:
            self.delete(jid)
        return len(stale)

    def stats(self) -> dict:
        counts: Dict[str, int] = {}
        for j in self.jobs.values():
            counts[j.status] = counts.get(j.status, 0) + 1
        return {"total": len(self.jobs), **counts}

    def shutdown(self) -> None:
        for flag in self.cancel_flags.values():
            flag.set()
        self.pool.shutdown(wait=False, cancel_futures=True)

    # -- worker ----------------------------------------------------------------
    def _finish(self, rec: JobRecord, status: str, **kw) -> None:
        rec.status = status
        rec.finished_at = time.time()
        for k, v in kw.items():
            setattr(rec, k, v)
        self._persist(rec)

    def _run(self, job_id: str, input_path: Path) -> None:
        rec = self.jobs.get(job_id)
        if not rec or rec.status == "cancelled":
            return
        rec.status, rec.started_at, rec.message = "running", time.time(), "Starting"
        self._persist(rec)

        def on_progress(p: float, msg: str) -> None:
            rec.progress, rec.message = round(p, 3), msg

        try:
            result = analyze_video(
                input_path, self.job_dir(job_id) / "output", DetectionParams.from_dict(rec.params),
                rec.formats, on_progress, self.cancel_flags[job_id],
            )
            self._finish(rec, "done", progress=1.0, message="Complete", summary=result["summary"], files=result["files"])
        except Cancelled:
            self._finish(rec, "cancelled", message="Cancelled")
        except Exception as exc:  # noqa: BLE001 - surface any failure to the client
            traceback.print_exc()
            self._finish(rec, "failed", message="Failed", error=str(exc))
        finally:
            input_path.unlink(missing_ok=True)       # free disk: the source upload is no longer needed
