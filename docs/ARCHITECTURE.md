# Architecture

```mermaid
flowchart LR
  UI[Dashboard / curl / CLI] -->|upload| API[FastAPI routes]
  API --> JM[JobManager<br/>thread pool, 1 worker]
  JM --> PIPE[pipeline.analyze_video]
  PIPE --> RD[video_io.read_frames]
  RD --> DET[detector.detect<br/>HSV + contours]
  DET --> MEAS[measure + calibration]
  MEAS --> TRK[tracker<br/>EMA, rate, alerts]
  TRK --> OVL[overlay.render_frame]
  OVL --> WR[FFmpeg H.264 writer]
  PIPE --> REP[report: CSV, JSON, PNG]
  JM --> DISK[(DATA_DIR/jobs/id)]
  UI -->|poll status, fetch files| API
```

- **Stateless core, stateful shell.** `app/core` is pure Python/OpenCV and is used unchanged by the API, the CLI and the tests.
- **Jobs** are persisted as `job.json` beside their outputs, so finished jobs survive a restart. Jobs that were running when the server died are marked failed on boot.
- **Memory.** Frames are streamed one at a time and downscaled to `MAX_PROCESS_WIDTH`; output is piped straight into FFmpeg, so memory use stays flat regardless of video length.
- **Security.** Upload extension/size/duration limits, job ids validated against `^[0-9a-f]{12}$`, downloads restricted to files recorded on the job (no path traversal), container runs as non-root.
