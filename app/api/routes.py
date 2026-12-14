"""REST endpoints."""
from __future__ import annotations

import base64
import csv
import re
import tempfile
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from .. import __version__
from ..core import video_io
from ..core.pipeline import analyze_frame
from .schemas import parse_formats, parse_params

router = APIRouter()
JOB_ID = re.compile(r"^[0-9a-f]{12}$")
MEDIA = {".mp4": "video/mp4", ".avi": "video/x-msvideo", ".mov": "video/quicktime", ".webm": "video/webm",
         ".csv": "text/csv", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg"}


def _mgr(request: Request):
    return request.app.state.jobs


def _settings(request: Request):
    return request.app.state.settings


def _job_or_404(request: Request, job_id: str):
    rec = _mgr(request).get(job_id) if JOB_ID.match(job_id) else None
    if rec is None:
        raise HTTPException(404, "Job not found")
    return rec


async def _save_upload(file: UploadFile, dest: Path, max_bytes: int) -> None:
    size = 0
    with dest.open("wb") as fh:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                fh.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File too large (limit {max_bytes // 1024 // 1024} MB)")
            fh.write(chunk)


@router.get("/health")
def health(request: Request):
    return {"status": "ok", "version": __version__, "ffmpeg": video_io.ffmpeg_available(), "jobs": _mgr(request).stats()}


@router.get("/api/config")
def config(request: Request):
    s = _settings(request)
    return {"version": __version__, "max_upload_mb": s.max_upload_mb, "max_process_width": s.max_process_width,
            "max_video_seconds": s.max_video_seconds, "formats": list(s.allowed_formats), "ffmpeg": video_io.ffmpeg_available()}


@router.post("/api/jobs", status_code=202)
async def create_job(request: Request, file: UploadFile = File(...), params: Optional[str] = Form(None), formats: Optional[str] = Form("mp4")):
    s, mgr = _settings(request), _mgr(request)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in s.allowed_extensions:
        raise HTTPException(415, f"Unsupported file type '{ext}'. Allowed: {', '.join(s.allowed_extensions)}")
    p, fmts = parse_params(params, s), parse_formats(formats, s)
    mgr.cleanup_expired()

    rec = mgr.create(Path(file.filename).name, p, fmts)
    src = mgr.job_dir(rec.id) / f"input{ext}"
    try:
        await _save_upload(file, src, s.max_upload_bytes)
        info = video_io.probe(src)
        if info.duration_s > s.max_video_seconds:
            raise HTTPException(413, f"Video too long ({info.duration_s:.0f}s, limit {s.max_video_seconds}s)")
    except HTTPException:
        mgr.delete(rec.id)
        raise
    except ValueError as exc:
        mgr.delete(rec.id)
        raise HTTPException(422, str(exc)) from exc
    mgr.submit(rec, src)
    return rec.public()


@router.get("/api/jobs")
def list_jobs(request: Request):
    return [j.public() for j in _mgr(request).list()]


@router.get("/api/jobs/{job_id}")
def get_job(request: Request, job_id: str):
    return _job_or_404(request, job_id).public()


@router.post("/api/jobs/{job_id}/cancel")
def cancel_job(request: Request, job_id: str):
    _job_or_404(request, job_id)
    return {"cancelled": _mgr(request).cancel(job_id)}


@router.delete("/api/jobs/{job_id}", status_code=204)
def delete_job(request: Request, job_id: str):
    _job_or_404(request, job_id)
    _mgr(request).delete(job_id)


@router.get("/api/jobs/{job_id}/metrics")
def job_metrics(request: Request, job_id: str, every: int = 1):
    """Time series for charts (downsampled with ?every=N)."""
    rec = _job_or_404(request, job_id)
    csv_path = _mgr(request).job_dir(rec.id) / "output" / "metrics.csv"
    if not csv_path.exists():
        raise HTTPException(409, "Metrics are not ready yet")
    with csv_path.open() as fh:
        rows = list(csv.DictReader(fh))[:: max(1, every)]
    keys = ["time_s", "extent_km", "smoothed_extent_km", "mean_width_km", "area_km2", "water_pct", "ice_pct", "confidence", "alert"]
    return {k: [(r[k] == "True") if k == "alert" else float(r[k]) for r in rows] for k in keys}


@router.get("/api/jobs/{job_id}/files/{name}")
def job_file(request: Request, job_id: str, name: str, download: bool = False):
    rec = _job_or_404(request, job_id)
    if name not in rec.files.values():
        raise HTTPException(404, "File not found")
    path = _mgr(request).job_dir(rec.id) / "output" / name
    if not path.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(path, media_type=MEDIA.get(path.suffix, "application/octet-stream"),
                        filename=f"icesentinel_{rec.id}_{name}" if download else None)


@router.post("/api/preview")
async def preview(request: Request, file: UploadFile = File(...), params: Optional[str] = Form(None), time_s: float = Form(0.0)):
    """Analyse a single image (or one frame of a video) so thresholds can be tuned live."""
    s = _settings(request)
    p = parse_params(params, s)
    ext = Path(file.filename or "").suffix.lower()
    is_video = ext in s.allowed_extensions
    if not is_video and ext not in (".jpg", ".jpeg", ".png", ".bmp", ".webp"):
        raise HTTPException(415, "Upload an image or a video")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"in{ext}"
        await _save_upload(file, src, s.max_upload_bytes)
        if is_video:
            try:
                frame = video_io.read_frame_at(src, max(0.0, time_s), p.process_width)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        else:
            frame = cv2.imdecode(np.fromfile(str(src), dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                raise HTTPException(422, "Could not decode image")
    rendered, metrics = analyze_frame(frame, p)
    ok, buf = cv2.imencode(".jpg", rendered, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return JSONResponse({"image": "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode(), "metrics": metrics.to_dict()})
