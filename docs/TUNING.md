# Tuning detection

1. Open the dashboard, upload your video, set **Preview at (s)** to a representative moment and click **Preview frame**.
2. The tinted blue area is what the detector considers open water; the green outline is the tracked region.
3. Adjust, then preview again:

| Symptom | Fix |
|---|---|
| Sky/clouds or dark ice are tinted | Raise **S min** (e.g. 30 → 50) or **V min**; use **Ignore top of frame** to drop sky |
| Real water not tinted | Lower S min / V min; widen **H min / H max** (OpenCV hue is 0–179; blue ≈ 90–130) |
| Watermark / banner confuses it | Increase **Ignore top of frame (%)** |
| Outline flickers frame to frame | Lower smoothing (`smoothing_alpha`) → more smoothing; raise `kernel_size` |
| Too many "rapid change" alerts | Raise `alert_zscore` (default 2.5) |
| Km values look off | Set **Visible lake width (km)** to the real width the frame covers |

CLI equivalents: `--hsv-lower H S V --hsv-upper H S V --ignore-top 0.1 --lake-width-km 40`.

Sampling every 3rd frame (`sample_every=3`) is a good default for speed; the output video keeps correct playback speed.
