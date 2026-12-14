import os
import tempfile

import cv2
import numpy as np
import pytest

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="icesentinel_test_"))


def synthetic_frame(w=320, h=180, water_frac=0.4):
    """White 'ice' with a blue 'open water' band that grows with water_frac."""
    img = np.full((h, w, 3), 235, np.uint8)
    x0 = int(w * (1 - water_frac))
    img[int(h * 0.2): int(h * 0.8), x0:] = (155, 99, 32)  # BGR deep blue
    return img


@pytest.fixture(scope="session")
def synthetic_video(tmp_path_factory):
    path = tmp_path_factory.mktemp("vid") / "synthetic.mp4"
    w, h, fps, n = 320, 180, 10, 30
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i in range(n):
        vw.write(synthetic_frame(w, h, 0.2 + 0.5 * i / n))
    vw.release()
    return path
