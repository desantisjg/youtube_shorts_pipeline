"""One record per source video: which clips were made and what happened to them.

These records are what stops a clip being posted twice, so a record that
cannot be read is an error, never an empty record.
"""
import fcntl
import hashlib
import json
import os
import re
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

from yt_shorts import ShortsError

YOUTUBE_HOSTS = {"youtube.com", "music.youtube.com", "gaming.youtube.com", "youtube-nocookie.com", "youtu.be"}
YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")
# Link parts that say where to start or who shared it, not which video it is.
IGNORED_PARAMS = {"t", "start", "si", "feature"}


@dataclass
class Clip:
    number: int
    start: float
    end: float
    title: str
    description: str
    file: str | None
    state: str  # ready, uploading, posted or held
    reason: str | None = None
    video_id: str | None = None
    url: str | None = None
    privacy: str | None = None  # what YouTube last said, if it was asked
    outcome: str | None = None  # accepted, processing or unknown, once posted


@dataclass
class Run:
    source_url: str
    source_key: str
    clips: list[Clip] = field(default_factory=list)

    def next_number(self) -> int:
        return max((c.number for c in self.clips), default=0) + 1

    def get(self, number: int) -> Clip:
        for clip in self.clips:
            if clip.number == number:
                return clip
        raise ShortsError(f"there is no clip {number} for this video; run `yt-shorts show` to list them")


def source_key(url: str) -> str:
    """A file-safe name for a video, the same however its link is written."""
    parts = urlsplit(url.strip())
    host = re.sub(r"^(www|m)\.", "", (parts.hostname or "").lower())
    if parts.scheme not in ("http", "https") or not host:
        raise ShortsError(f"not a video link: {url!r}")
    if host in YOUTUBE_HOSTS:
        return f"youtube-{_youtube_id(host, parts, url)}"
    query = sorted((k, v) for k, v in parse_qsl(parts.query)
                   if k not in IGNORED_PARAMS and not k.startswith("utm_"))
    identity = host + parts.path.rstrip("/") + "?" + urlencode(query)
    return f"{host}-{hashlib.sha1(identity.encode()).hexdigest()[:12]}"


def _youtube_id(host, parts, url) -> str:
    segments = [s for s in parts.path.split("/") if s]
    if host == "youtu.be":
        candidate = segments[0] if segments else ""
    elif segments[:1] == ["watch"]:
        candidate = parse_qs(parts.query).get("v", [""])[0]
    elif len(segments) > 1 and segments[0] in ("live", "shorts", "embed", "v"):
        candidate = segments[1]
    else:
        candidate = ""
    if not YOUTUBE_ID.fullmatch(candidate):
        raise ShortsError(f"that YouTube link does not point to a single video: {url!r}")
    return candidate


@contextmanager
def locked(runs_dir: Path, source_url: str):
    """Hold a video's record for one command, from reading it to the last write.

    Two commands working from their own copies would undo each other's
    changes, and a clip could be posted twice.
    """
    runs_dir.mkdir(parents=True, exist_ok=True)
    with open(runs_dir / f"{source_key(source_url)}.lock", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            raise ShortsError("another yt-shorts command is working on this video; "
                              "wait for it to finish, then try again") from e
        yield  # closing the file releases the lock, even if the program is killed


def load_run(runs_dir: Path, source_url: str) -> Run:
    key = source_key(source_url)
    path = runs_dir / f"{key}.json"
    if not path.exists():
        return Run(source_url=source_url, source_key=key)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Run(source_url=data["source_url"], source_key=data["source_key"],
                   clips=[Clip(**c) for c in data["clips"]])
    except (ValueError, KeyError, TypeError) as e:
        raise ShortsError(f"the record {path} is damaged ({e}). Repair it before posting from this video "
                          "again; without it, clips could be posted twice") from e


def save_run(runs_dir: Path, run: Run) -> None:
    runs_dir.mkdir(parents=True, exist_ok=True)
    path = runs_dir / f"{run.source_key}.json"
    part = path.with_suffix(".json.part")
    part.write_text(json.dumps(asdict(run), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(part, path)  # all or nothing, so a crash cannot leave half a record


def overlapping(run: Run, start: float, end: float, states: set[str], ignore: int | None = None) -> list[Clip]:
    return [c for c in run.clips
            if c.state in states and c.number != ignore and c.start < end and start < c.end]
