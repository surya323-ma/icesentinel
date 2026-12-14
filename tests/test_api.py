import json
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_index_served(client):
    assert "IceSentinel" in client.get("/").text


def test_rejects_bad_extension(client):
    r = client.post("/api/jobs", files={"file": ("x.txt", b"hello")})
    assert r.status_code == 415


def test_rejects_bad_params(client, synthetic_video):
    with open(synthetic_video, "rb") as fh:
        r = client.post("/api/jobs", files={"file": ("a.mp4", fh)}, data={"params": json.dumps({"lake_width_km": -1})})
    assert r.status_code == 422


def test_rejects_corrupt_video(client):
    r = client.post("/api/jobs", files={"file": ("a.mp4", b"not a video")})
    assert r.status_code == 422


def test_unknown_job_404(client):
    assert client.get("/api/jobs/abcdefabcdef").status_code == 404
    assert client.get("/api/jobs/../etc").status_code == 404


def test_preview(client, synthetic_video):
    with open(synthetic_video, "rb") as fh:
        r = client.post("/api/preview", files={"file": ("a.mp4", fh)}, data={"time_s": "1"})
    assert r.status_code == 200
    body = r.json()
    assert body["image"].startswith("data:image/jpeg;base64,") and body["metrics"]["detected"]


def test_job_lifecycle(client, synthetic_video):
    with open(synthetic_video, "rb") as fh:
        r = client.post("/api/jobs", files={"file": ("clip.mp4", fh)}, data={"params": json.dumps({"process_width": 320}), "formats": "mp4"})
    assert r.status_code == 202
    jid = r.json()["id"]
    for _ in range(120):
        job = client.get(f"/api/jobs/{jid}").json()
        if job["status"] in ("done", "failed"):
            break
        time.sleep(0.5)
    assert job["status"] == "done", job.get("error")
    m = client.get(f"/api/jobs/{jid}/metrics").json()
    assert len(m["time_s"]) == 30
    assert client.get(f"/api/jobs/{jid}/files/annotated.mp4").status_code == 200
    assert client.get(f"/api/jobs/{jid}/files/../job.json").status_code == 404
    assert client.get(f"/api/jobs/{jid}/files/job.json").status_code == 404
    assert client.delete(f"/api/jobs/{jid}").status_code == 204
    assert client.get(f"/api/jobs/{jid}").status_code == 404
