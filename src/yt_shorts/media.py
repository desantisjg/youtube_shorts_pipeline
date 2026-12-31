"""Fetching finished clips, and the checks every clip passes before posting."""
import http.client
import os
import shutil
import urllib.request
from pathlib import Path

import cv2

from yt_shorts import ShortsError

MAX_TITLE = 100
MAX_DESCRIPTION = 5000
# YouTube blocks Shorts over a minute that carry any copyright claim.
MAX_SECONDS = 60


def check_text(title: str, description: str) -> None:
    if not title.strip():
        raise ShortsError("the title is empty")
    if len(title) > MAX_TITLE:
        raise ShortsError(f"the title is {len(title)} characters; YouTube allows {MAX_TITLE}")
    if len(description) > MAX_DESCRIPTION:
        raise ShortsError(f"the description is {len(description)} characters; YouTube allows {MAX_DESCRIPTION}")
    for name, text in (("title", title), ("description", description)):
        if "<" in text or ">" in text:
            raise ShortsError(f"the {name} contains < or >, which YouTube does not allow")


def check_video(path: Path) -> None:
    video = cv2.VideoCapture(str(path))
    try:
        width, height = video.get(cv2.CAP_PROP_FRAME_WIDTH), video.get(cv2.CAP_PROP_FRAME_HEIGHT)
        fps, frames = video.get(cv2.CAP_PROP_FPS), video.get(cv2.CAP_PROP_FRAME_COUNT)
        readable = video.isOpened() and fps > 0 and frames > 0
    finally:
        video.release()
    if not readable:
        raise ShortsError(f"{path} is not a readable video. If it came from a link, the link may have "
                          "expired; export the clip again")
    if height <= width:
        raise ShortsError(f"the clip is {width:.0f}x{height:.0f}, not vertical, so YouTube may not treat it as a Short")
    if frames / fps >= MAX_SECONDS:
        raise ShortsError(f"the clip runs {frames / fps:.1f}s; it must be under {MAX_SECONDS} seconds")


def fetch_clip(clip: str, dest: Path, *, opener=urllib.request.urlopen) -> Path:
    """Put a clip, from an https link or a local file, at `dest`."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        if clip.startswith("https://"):
            _download(clip, part, opener)
        elif clip and Path(clip).is_file():
            shutil.copyfile(clip, part)
        else:
            raise ShortsError(f"the clip must be an https link or an existing file, not {clip!r}")
        os.replace(part, dest)
    except (OSError, http.client.HTTPException) as e:
        raise ShortsError(f"could not fetch the clip: {e}. The link may have expired; export the clip again") from e
    finally:
        part.unlink(missing_ok=True)
    return dest


def _download(url, part, opener) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with opener(request, timeout=60) as response, open(part, "wb") as out:
        shutil.copyfileobj(response, out)
        expected = (getattr(response, "headers", None) or {}).get("Content-Length")
    # A dropped connection can end quietly, leaving a clip that plays but stops early.
    if expected is not None and part.stat().st_size != int(expected):
        raise ShortsError("the download was incomplete; try again")
