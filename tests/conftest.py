import cv2
import numpy as np
import pytest


@pytest.fixture
def make_video(tmp_path):
    def make(name="clip.mp4", w=90, h=160, seconds=5):
        path = tmp_path / name
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (w, h))
        for _ in range(int(seconds * 10)):
            writer.write(np.zeros((h, w, 3), np.uint8))
        writer.release()
        return path
    return make
