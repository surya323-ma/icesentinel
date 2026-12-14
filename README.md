# 🧊 IceSentinel: Lake Ice Break Detection & Monitoring

[![CI](https://github.com/YOUR_USERNAME/icesentinel/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/icesentinel/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/YOUR_USERNAME/icesentinel)

IceSentinel turns aerial lake footage into measurable ice-break analytics. It segments open water with
HSV colour thresholds, tracks the main ice break frame by frame, converts pixels to kilometres, flags
rapid change, and exports an annotated video, CSV, JSON summary and trend chart. It ships as a **web
dashboard, REST API, CLI and Docker image**, deployable to **Render** in a few clicks.

It grew out of a single-script OpenCV prototype for Lake Michigan footage (kept in
[`legacy/app_original.py`](legacy/app_original.py)).

![Annotated frame](docs/example_overlay.jpg)

## Features

| Area | What you get |
|---|---|
| Detection | HSV water segmentation, morphological clean-up, speckle filtering, largest-region tracking, top-of-frame masking (for banners/watermarks) |
| Measurements | Extent, mean width, length, open-water area, ice/water cover %, distance from shore, orientation, solidity, confidence |
| Temporal analysis | EMA smoothing, rate of change, z-score **rapid-change alerts**, linear trend + `widening / narrowing / stable` label |
| Outputs | Annotated **H.264 MP4** (plays in browsers), optional AVI/MOV/WebM, `metrics.csv`, `summary.json`, `trend.png`, poster frame |
| Web dashboard | Drag-and-drop upload, **live frame preview for tuning thresholds**, progress, video player, KPI cards, interactive chart, downloads |
| REST API | Async jobs, cancel/delete, metrics time series, OpenAPI docs at `/docs` |
| CLI | `analyze`, `preview`, `serve` |
| Ops | Dockerfile (non-root, healthcheck), docker-compose, Render blueprint, GitHub Actions CI + deploy hook, 23 tests |

![Trend](docs/example_trend.png)

## Quick start

```bash
git clone https://github.com/YOUR_USERNAME/icesentinel.git && cd icesentinel
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt                    # install FFmpeg too (brew/apt/choco) for H.264 output

make dev            # dashboard on http://localhost:8000   (or: python -m app.cli serve)
make test           # 23 tests
make demo           # analyse the bundled 8s sample clip -> output/demo
```

### CLI

```bash
python -m app.cli preview  samples/sample_lake_michigan.mp4 -t 4 -o preview.jpg
python -m app.cli analyze  your_video.mp4 -o output --lake-width-km 60 --sample-every 2 --formats mp4 avi
python -m app.cli serve --host 0.0.0.0 --port 8000
```

### Docker

```bash
docker compose up --build            # http://localhost:8000
# or
docker build -t icesentinel . && docker run --rm -p 8000:10000 -v icesentinel-data:/data icesentinel
```

## Deploy to Render

**Option A: Blueprint (recommended)**
1. Push this repo to GitHub (steps below).
2. Render dashboard → **New → Blueprint** → select the repo → **Apply**. Render reads [`render.yaml`](render.yaml), builds the Dockerfile and uses `/health` as the health check.
3. Open `https://icesentinel.onrender.com` (your service URL will match the service name).

**Option B: manual**: New → Web Service → your repo → Runtime **Docker** → Health check path `/health` → pick a plan.

**Auto-deploy from CI (optional):** Render service → Settings → *Deploy Hook* → copy the URL → GitHub repo → Settings → Secrets → add `RENDER_DEPLOY_HOOK_URL`. The `deploy` job in [`ci.yml`](.github/workflows/ci.yml) then fires after tests and the Docker smoke test pass on `main`.

> **Free plan caveats.** The free instance has 512 MB RAM, sleeps after ~15 min idle (about a minute to wake) and has an ephemeral disk, so results are lost on restart or redeploy. The blueprint therefore uses conservative limits (50 MB upload, 90 s video, 640 px processing). For long videos or persistence, use a paid plan, raise the `MAX_*` variables and attach a disk mounted at `/data`. Check Render's current plan limits before relying on these numbers.

## Push to GitHub

```bash
git init -b main
git add . && git commit -m "feat: IceSentinel v1.0.0"
# create an empty repo named icesentinel on github.com (no README), then:
git remote add origin https://github.com/YOUR_USERNAME/icesentinel.git
git push -u origin main
# with the GitHub CLI instead:  gh repo create icesentinel --public --source=. --push
```

## REST API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness + version + FFmpeg availability |
| GET | `/api/config` | Server limits and allowed formats |
| POST | `/api/preview` | One frame (image, or video + `time_s`) → overlay JPEG (base64) + metrics |
| POST | `/api/jobs` | Upload video (`file`), optional `params` (JSON) and `formats` (`mp4,avi`) → `202` + job |
| GET | `/api/jobs` · `/api/jobs/{id}` | List jobs · job status, progress, summary |
| GET | `/api/jobs/{id}/metrics?every=N` | Time series for charting |
| GET | `/api/jobs/{id}/files/{name}` | Download outputs (`?download=true` forces attachment) |
| POST | `/api/jobs/{id}/cancel` · DELETE `/api/jobs/{id}` | Cancel · delete job and files |

```bash
curl -F file=@ic.mp4 -F 'params={"lake_width_km":60,"sample_every":2}' -F formats=mp4,avi http://localhost:8000/api/jobs
```

## Configuration

Environment variables (see [`.env.example`](.env.example)):

| Variable | Default | Meaning |
|---|---|---|
| `PORT` | `8000` local / `10000` in image | HTTP port (Render sets it) |
| `DATA_DIR` | `./data` | Where jobs and outputs are stored |
| `MAX_UPLOAD_MB` | `100` | Upload size limit |
| `MAX_VIDEO_SECONDS` | `180` | Reject longer videos |
| `MAX_PROCESS_WIDTH` | `960` | Frames are downscaled to this width for speed and memory |
| `MAX_CONCURRENT_JOBS` | `1` | Parallel analyses |
| `JOB_TTL_HOURS` | `6` | Finished jobs are deleted after this long |

Detection parameters (`params` JSON / CLI flags): `lake_width_km`, `sample_every`, `smoothing_alpha`, `ignore_top_frac`, `hsv_lower`, `hsv_upper`, `kernel_size`, `min_area_frac`, `alert_zscore`. See [docs/TUNING.md](docs/TUNING.md).

## Project layout

```
app/
  main.py            FastAPI app factory + static dashboard
  config.py          env-driven settings
  cli.py             analyze / preview / serve
  api/               routes.py, schemas.py
  services/jobs.py   background job manager (queue, progress, cancel, expiry)
  core/
    detector.py      HSV segmentation + contour analysis
    calibration.py   pixel <-> km
    tracker.py       smoothing, rate of change, alerts, trend fit
    overlay.py       HUD drawing
    video_io.py      reader, FFmpeg H.264 writer, format conversion
    report.py        CSV / JSON / chart / poster
    pipeline.py      end-to-end orchestration
  static/            dashboard (HTML, CSS, JS; no build step)
tests/               detector, tracker, pipeline, API, CLI
legacy/              the original single-file prototype
```

## Limitations (please read)

- **Colour-based, not learned.** Detection assumes open water is bluish in HSV. Glare, overcast skies, dark shadows on ice or very different footage need re-tuning (use *Preview frame*). It can pick the wrong region if the largest blue area is not the break.
- **Km values come from one assumption**: the real-world width the frame covers (`lake_width_km`, default 60). With oblique camera angles, scale varies across the image, so treat distances as estimates, not survey measurements.
- **Rates are per second of *video* time.** If your footage is a time-lapse, they are not real-world speeds.
- **Confidence is a heuristic** (region size and compactness), not a calibrated probability.
- Jobs live in one process (single worker) and on local disk, which suits demos and small teams. For multi-user production, swap in a queue (Redis/RQ or Celery) and object storage.

## Roadmap

Georeferenced scale from camera metadata · ML segmentation (U-Net) · batch/folder mode · persistent storage (S3) · auth and API keys.

## License

MIT. See [LICENSE](LICENSE).
