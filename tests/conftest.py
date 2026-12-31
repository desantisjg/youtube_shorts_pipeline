import json

import cv2
import numpy as np
import pytest
from googleapiclient.discovery import build
from googleapiclient.http import HttpMockSequence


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


def reply(body=None, status=200, **headers):
    """One canned answer from YouTube."""
    return {"status": str(status), **headers}, json.dumps(body if body is not None else {})


@pytest.fixture
def youtube():
    """The real YouTube client talking to canned answers, in order. Nothing leaves the machine."""
    def make(*replies):
        http = HttpMockSequence(list(replies))
        return build("youtube", "v3", http=http, static_discovery=True), http
    return make
