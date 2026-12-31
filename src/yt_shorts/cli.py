"""The yt-shorts commands."""
import argparse
import json
import sys
import time
from pathlib import Path

from yt_shorts import ShortsError
from yt_shorts import account
from yt_shorts.account import require_channel, sign_in
from yt_shorts.dashboard import server as dashboard
from yt_shorts.media import check_text, check_video, fetch_clip
from yt_shorts.records import Clip, load_run, locked, overlapping, save_run, source_key
from yt_shorts.upload import UploadRefused, UploadUncertain, check_outcome, upload_video

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None, *, root: Path = PROJECT_ROOT, connect=account.connect,
         sleep=time.sleep) -> int:
    args = _parser().parse_args(argv)
    runs, local = root / "runs", root / ".local"
    try:
        match args.command:
            case "sign-in":
                channel = sign_in(root / "client_secrets.json", local, change_channel=args.change_channel)
                print(f"signed in; uploads will go to {channel.title}")
            case "show":
                _show(runs, args.source)
            case "add":
                _add(root, runs, args.file)
            case "hold":
                _hold(runs, args)
            case "upload":
                privacy = "private" if args.private else "public"
                _upload(root, runs, local, args.source, args.clip, privacy, connect, sleep)
            case "resolve":
                _resolve(runs, args.source, args.clip, args.live)
            case "dashboard":
                dashboard.run(root, sign_in=args.sign_in)
    except ShortsError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="yt-shorts", description="Record, check and post finished shorts.")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("sign-in", help="connect a YouTube channel (opens the browser)")
    p.add_argument("--change-channel", action="store_true", help="allow switching to a different channel")

    p = commands.add_parser("show", help="list the clips made from a video")
    p.add_argument("--source", required=True, help="link to the source video")

    p = commands.add_parser("add", help="check a finished clip and record it as ready")
    p.add_argument("file", type=Path, help="JSON file: source, start, end, title, description, clip")

    p = commands.add_parser("hold", help="keep a clip from being posted: a new one from a file, or one that is ready")
    p.add_argument("file", type=Path, nargs="?", help="JSON file: source, start, end, title, reason")
    p.add_argument("--source", help="link to the source video, for a clip that is ready")
    p.add_argument("--clip", type=int, help="number of the ready clip")
    p.add_argument("--reason", help="why the ready clip should not be posted")

    p = commands.add_parser("upload", help="post one ready clip")
    p.add_argument("--source", required=True, help="link to the source video")
    p.add_argument("--clip", required=True, type=int, help="clip number from add or show")
    p.add_argument("--private", action="store_true", help="only you can see it; for testing")

    p = commands.add_parser("resolve", help="settle an upload that may or may not have finished")
    p.add_argument("--source", required=True, help="link to the source video")
    p.add_argument("--clip", required=True, type=int, help="clip number from show")
    answer = p.add_mutually_exclusive_group(required=True)
    answer.add_argument("--live", metavar="URL", help="it is on YouTube, at this link")
    answer.add_argument("--not-live", action="store_true", help="it is not on YouTube")

    p = commands.add_parser("dashboard", help="see how the channel is doing (opens the browser)")
    p.add_argument("--sign-in", action="store_true", help="connect the channel first, for reading only")
    return parser


def _show(runs, source) -> None:
    run = load_run(runs, source)
    if not run.clips:
        print("no record yet for this video")
    for c in run.clips:
        print(f"{c.number}  {_state(c):<9}  {c.start:g}-{c.end:g}s  {c.title}  {c.url or ''}  {c.reason or ''}".rstrip())


def _state(clip) -> str:
    if clip.state != "posted":
        return clip.state
    note = {"accepted": None, "processing": "still processing when last checked"}.get(clip.outcome, "not confirmed")
    return ", ".join(filter(None, ("posted", clip.privacy, note)))


def _add(root, runs, file) -> None:
    fields = _read_request(file, texts=("source", "title", "description", "clip"))
    check_text(fields["title"], fields["description"])
    with locked(runs, fields["source"]):
        run = load_run(runs, fields["source"])
        _refuse_overlap(run, fields["start"], fields["end"], {"ready", "uploading", "posted"})
        number = run.next_number()
        video = root / "clips" / f"{run.source_key}-{number}.mp4"
        fetch_clip(fields["clip"], video)
        try:
            check_video(video)
        except ShortsError:
            video.unlink()
            raise
        run.clips.append(Clip(number, fields["start"], fields["end"], fields["title"], fields["description"],
                              str(video.relative_to(root)), "ready"))
        save_run(runs, run)
    print(f"clip {number} is ready")


def _hold(runs, args) -> None:
    reference = (args.source, args.clip, args.reason)
    if args.file and reference == (None, None, None):
        number = _hold_new(runs, _read_request(args.file, texts=("source", "title", "reason")))
    elif not args.file and None not in reference:
        number = _hold_ready(runs, *reference)
    else:
        raise ShortsError("use either `hold FILE`, or `hold --source URL --clip N --reason TEXT` for a ready clip")
    print(f"clip {number} is held")


def _hold_new(runs, fields) -> int:
    with locked(runs, fields["source"]):
        run = load_run(runs, fields["source"])
        for ready in overlapping(run, fields["start"], fields["end"], {"ready"}):
            raise ShortsError(f"clip {ready.number} already covers this moment and is ready to post. To stop it, use "
                              f"`hold --source URL --clip {ready.number} --reason TEXT`")
        number = run.next_number()
        run.clips.append(Clip(number, fields["start"], fields["end"], fields["title"], "", None, "held",
                              reason=fields["reason"]))
        save_run(runs, run)
    return number


def _hold_ready(runs, source, number, reason) -> int:
    with locked(runs, source):
        run = load_run(runs, source)
        clip = run.get(number)
        if clip.state != "ready":
            raise ShortsError(f"clip {number} is {clip.state}; only ready clips can be held")
        clip.state, clip.reason = "held", reason
        save_run(runs, run)
    return number


def _upload(root, runs, local, source, number, privacy, connect, sleep) -> None:
    with locked(runs, source):
        _upload_locked(root, runs, local, source, number, privacy, connect, sleep)


def _upload_locked(root, runs, local, source, number, privacy, connect, sleep) -> None:
    run = load_run(runs, source)
    clip = run.get(number)
    if clip.state == "uploading":
        raise ShortsError(f"clip {number} may already be live from an earlier try. {_how_to_settle(source, number)}")
    if clip.state != "ready":
        raise ShortsError(f"clip {number} is {clip.state}; only ready clips can be uploaded")
    video = root / clip.file
    check_text(clip.title, clip.description)
    try:
        check_video(video)
    except ShortsError as e:  # held, not ready, so a fresh export of the same moment can be added
        clip.state, clip.reason = "held", str(e)
        save_run(runs, run)
        raise
    _refuse_overlap(run, clip.start, clip.end, {"uploading", "posted"}, ignore=number)
    service = connect(local)
    require_channel(service, local)

    # Recorded before the first byte is sent: if anything dies from here on,
    # the clip is treated as possibly live and is never sent again by itself.
    clip.state = "uploading"
    save_run(runs, run)
    try:
        video_id = upload_video(service, video, clip.title, clip.description, privacy, sleep=sleep)
    except UploadRefused:
        clip.state = "ready"
        save_run(runs, run)
        raise
    except UploadUncertain as e:
        raise ShortsError(f"{e}. {_how_to_settle(source, number)}") from e
    _mark_posted(clip, video_id)
    save_run(runs, run)

    outcome = check_outcome(service, video_id, sleep=sleep)
    if outcome.status == "rejected":
        clip.state, clip.reason = "held", f"YouTube rejected it: {outcome.reason}"
        save_run(runs, run)
        raise ShortsError(f"YouTube rejected clip {number}: {outcome.reason}")
    clip.privacy, clip.outcome = outcome.privacy, outcome.status
    save_run(runs, run)
    if outcome.privacy and outcome.privacy != privacy:
        print(f"warning: {clip.url} is {outcome.privacy}, but {privacy} was requested. Change it in YouTube Studio")
    elif outcome.status == "processing":
        print(f"posted: {clip.url} (YouTube is still processing it)")
    elif outcome.status == "unknown":
        print(f"posted: {clip.url} (could not confirm its status)")
    elif privacy == "private":
        print(f"posted: {clip.url} (private)")
    else:
        print(f"live: {clip.url}")


def _resolve(runs, source, number, live) -> None:
    with locked(runs, source):
        run = load_run(runs, source)
        clip = run.get(number)
        if clip.state != "uploading":
            raise ShortsError(f"clip {number} is {clip.state}; there is nothing to settle")
        if live:
            key = source_key(live)
            if not key.startswith("youtube-"):
                raise ShortsError(f"not a YouTube link: {live!r}")
            _mark_posted(clip, key.removeprefix("youtube-"))
        else:
            clip.state = "ready"
        save_run(runs, run)
    print(f"clip {number} is {clip.state}")


def _mark_posted(clip, video_id) -> None:
    clip.state, clip.video_id, clip.url = "posted", video_id, f"https://www.youtube.com/shorts/{video_id}"


def _how_to_settle(source, number) -> str:
    return (f"Check YouTube Studio, then run `uv run yt-shorts resolve --source '{source}' --clip {number}` "
            "with --live and its link, or --not-live")


def _refuse_overlap(run, start, end, states, ignore=None) -> None:
    for other in overlapping(run, start, end, states, ignore):
        raise ShortsError(f"this overlaps clip {other.number} ({other.title!r}, {other.start:g}-{other.end:g}s), "
                          f"which is {other.state}; pick a different moment")


def _read_request(file: Path, texts: tuple[str, ...]) -> dict:
    try:
        fields = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ShortsError(f"could not read {file}: {e}") from e
    if not isinstance(fields, dict):
        raise ShortsError(f"{file} must contain one JSON object")
    for name in texts:
        if not isinstance(fields.get(name), str):
            raise ShortsError(f"{file} needs {name!r} as text")
    for name in ("start", "end"):
        if type(fields.get(name)) not in (int, float):
            raise ShortsError(f"{file} needs {name!r} as a number of seconds")
    if not fields["start"] >= 0:
        raise ShortsError("'start' must be 0 or later")
    if not fields["end"] > fields["start"]:
        raise ShortsError("'end' must be after 'start'")
    return fields
