"""Asking YouTube for the dashboard's figures, with a sign-in that can only read."""
import json
import re
from datetime import datetime
from itertools import batched
from pathlib import Path

from google.auth.exceptions import GoogleAuthError, RefreshError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from yt_shorts import ShortsError, account
from yt_shorts.account import CONNECTION_ERRORS, Channel, SignInNeeded
from yt_shorts.dashboard.figures import (PACIFIC, Answers, Day, Video, Watched, history_start, pacific_day, runs_to)

SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
TOKEN = "dashboard-token.json"
SIGN_IN = "run `uv run yt-shorts dashboard --sign-in`"
DATA_API, ANALYTICS_API = "YouTube Data API v3", "YouTube Analytics API"


class Unreachable(ShortsError):
    """YouTube or Google didn't answer. Trying again later may work."""


class NotEnabled(ShortsError):
    """An API is switched off in Google Cloud."""


class WrongChannel(ShortsError):
    """The sign-in belongs to a channel other than the one uploads go to."""


def sign_in(secrets: Path, local: Path, *, flow=account.browser_flow, build=account.build_service) -> Channel:
    """Sign in for reading only. Unlike the upload sign-in, this never chooses or changes the channel."""
    chosen = upload_channel(local)
    creds = flow(secrets, SCOPES)
    channel = account.get_channel(build(creds))
    _check_channel(channel.id, chosen)
    account.write_private(local / TOKEN, creds.to_json())
    return channel


def load_sign_in(local: Path) -> Credentials:
    try:
        return account.load_sign_in(local / TOKEN, SCOPES, SIGN_IN)
    except SignInNeeded as e:
        # Google also reports its own outages as a refused renewal.
        if isinstance(e.__cause__, RefreshError) and e.__cause__.retryable:
            raise Unreachable("Google couldn't check the sign-in just now") from e
        raise
    except ShortsError as e:
        raise Unreachable(str(e)) from e


def fetch(local: Path, now: datetime) -> Answers:
    """Everything the dashboard needs, or an error saying why not. Nothing partial is ever returned."""
    chosen = upload_channel(local)
    creds = load_sign_in(local)
    data = build("youtube", "v3", credentials=creds, static_discovery=True)
    analytics = build("youtubeAnalytics", "v2", credentials=creds, static_discovery=True)

    items = _ask(data.channels().list(part="snippet,contentDetails,statistics", mine=True)).get("items", [])
    _check_channel(items[0]["id"] if items else None, chosen)
    channel = items[0]
    videos = _videos(data, channel["contentDetails"]["relatedPlaylists"]["uploads"])
    days = _days(analytics, chosen.id, now)
    started, end = channel["snippet"]["publishedAt"], runs_to(days)
    watched = {}
    if end and pacific_day(started) <= end:  # YouTube refuses a range that ends before it starts
        watched = _watched(analytics, chosen.id, videos, pacific_day(started), end)
    return Answers(
        fetched=now.isoformat(), channel_id=channel["id"], channel_title=channel["snippet"]["title"], started=started,
        subscribers=None if channel["statistics"].get("hiddenSubscriberCount") else _number(channel["statistics"], "subscriberCount"),
        videos=videos, days=days, watched=watched)


def _videos(data, uploads: str) -> list[Video]:
    ids, page = [], None
    while True:
        try:
            answer = _ask(data.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=page))
        except _NotFound:  # how YouTube may answer for a channel that has never uploaded
            return []
        ids += [item["contentDetails"]["videoId"] for item in answer.get("items", [])]
        page = answer.get("nextPageToken")
        if not page:
            break
    videos = []
    for some in batched(dict.fromkeys(ids), 50):
        answer = _ask(data.videos().list(part="snippet,status,statistics", id=",".join(some), maxResults=50))
        videos += [Video(id=v["id"], title=v["snippet"]["title"], published=v["snippet"]["publishedAt"],
                         privacy=v["status"]["privacyStatus"], views=_number(v["statistics"], "viewCount"),
                         likes=_number(v["statistics"], "likeCount"), comments=_number(v["statistics"], "commentCount"))
                   for v in answer.get("items", [])]
    return videos


def _days(analytics, channel_id: str, now: datetime) -> list[Day]:
    today = now.astimezone(PACIFIC).date()
    # YouTube stops at the last day for which every metric asked for is ready. Watch time
    # is asked for only so that the day figures run to is true for it as well.
    rows = _ask(analytics.reports().query(
        ids=f"channel=={channel_id}", startDate=history_start(today).isoformat(), endDate=today.isoformat(),
        dimensions="day", sort="day",
        metrics="views,engagedViews,subscribersGained,subscribersLost,estimatedMinutesWatched")).get("rows") or []
    return [Day(day, views, engaged, gained, lost) for day, views, engaged, gained, lost, _ in rows]


def _watched(analytics, channel_id: str, videos: list[Video], start, end) -> dict[str, Watched]:
    watched = {}
    for some in batched((v.id for v in videos), 200):  # the most rows YouTube returns for a report by video
        rows = _ask(analytics.reports().query(
            ids=f"channel=={channel_id}", startDate=start.isoformat(), endDate=end.isoformat(),
            dimensions="video", filters="video==" + ",".join(some), maxResults=200, sort="-estimatedMinutesWatched",
            metrics="engagedViews,estimatedMinutesWatched")).get("rows") or []
        watched |= {video_id: Watched(engaged, minutes) for video_id, engaged, minutes in rows}
    return watched


def _number(counts: dict, name: str) -> int | None:
    return int(counts[name]) if name in counts else None


class _NotFound(ShortsError):
    pass


def _ask(request) -> dict:
    try:
        answer = request.execute()
    except HttpError as e:
        raise _refusal(e, ANALYTICS_API if "youtubeanalytics" in e.uri else DATA_API) from e
    except RefreshError as e:
        if e.retryable:
            raise Unreachable("Google couldn't check the sign-in just now") from e
        raise SignInNeeded(f"the YouTube sign-in has expired; {SIGN_IN}") from e
    except (GoogleAuthError, *CONNECTION_ERRORS) as e:
        raise Unreachable("YouTube couldn't be reached. Check the internet connection, then refresh") from e
    if not isinstance(answer, dict):  # a network's own page, such as a wifi sign-in, rather than YouTube
        raise ShortsError("YouTube's answer couldn't be read. Check the internet connection, then refresh")
    return answer


def _refusal(e: HttpError, api: str) -> ShortsError:
    status = e.resp.status
    try:
        reason = json.loads(e.content)["error"]["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        reason = None
    if reason == "accessNotConfigured":
        return NotEnabled(f"the {api} isn't enabled. Enable it in Google Cloud, wait a few minutes, then refresh")
    if status == 401 or reason == "insufficientPermissions":
        return SignInNeeded(f"YouTube refused the sign-in; {SIGN_IN}")
    if reason in ("quotaExceeded", "dailyLimitExceeded"):
        return ShortsError("YouTube's daily limit has been reached. It starts again at midnight Pacific time")
    if status >= 500:
        return ShortsError(f"YouTube has a problem at its end ({status}). Try again in a few minutes")
    words = re.sub(r"<[^>]*>", "", e.reason).rstrip(".")
    return (_NotFound if reason == "playlistNotFound" else ShortsError)(f"YouTube refused: {words}")


def upload_channel(local: Path) -> Channel:
    chosen = account.remembered_channel(local)
    if not chosen:
        raise ShortsError("no upload channel has been chosen yet; run `uv run yt-shorts sign-in` first")
    return chosen


def _check_channel(channel_id: str | None, chosen: Channel) -> None:
    if channel_id != chosen.id:
        raise WrongChannel(f"that sign-in is for a different channel. The dashboard only shows {chosen.title}, "
                           f"the channel uploads go to. To pick it, {SIGN_IN}")
