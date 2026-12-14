"""Request parsing helpers for the REST API."""
from __future__ import annotations

import json
from typing import List, Optional

from fastapi import HTTPException

from ..config import Settings
from ..core.models import DetectionParams


def parse_params(raw: Optional[str], settings: Settings) -> DetectionParams:
    try:
        data = json.loads(raw) if raw else {}
        if not isinstance(data, dict):
            raise ValueError("params must be a JSON object")
        params = DetectionParams.from_dict(data)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid params: {exc}") from exc
    params.process_width = max(320, min(params.process_width, settings.max_process_width))
    return params


def parse_formats(raw: Optional[str], settings: Settings) -> List[str]:
    fmts = [f.strip().lower().lstrip(".") for f in (raw or "mp4").split(",") if f.strip()]
    bad = [f for f in fmts if f not in settings.allowed_formats]
    if bad:
        raise HTTPException(status_code=422, detail=f"Unsupported format(s): {', '.join(bad)}. Allowed: {', '.join(settings.allowed_formats)}")
    return fmts or ["mp4"]
