"""Uploading one video, and finding out what YouTube did with it.

The important distinction here is between an upload that certainly failed and
one that might have gone through. Only the first kind is safe to try again.
"""
import random
import time
from dataclasses import dataclass
from pathlib import Path

from google.auth.exceptions import GoogleAuthError
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from yt_shorts import ShortsError
from yt_shorts.account import CONNECTION_ERRORS

MAX_RETRIES = 10
RETRY_STATUSES = {500, 502, 503, 504}


class UploadRefused(ShortsError):
    """The video is definitely not on YouTube."""


class UploadUncertain(ShortsError):
    """The video might be on YouTube."""


@dataclass(frozen=True)
class Outcome:
    status: str  # accepted, processing, rejected or unknown
    privacy: str | None
    reason: str | None


def upload_video(service, path: Path, title: str, description: str, privacy: str, *, sleep=time.sleep) -> str:
    request = service.videos().insert(
        part="snippet,status",
        body={
            "snippet": {"title": title, "description": description},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False},
        },
        media_body=MediaFileUpload(str(path), mimetype="video/mp4", chunksize=5 * 1024 * 1024, resumable=True),
    )
    retries, response = 0, None
    while response is None:
        try:
            # After an error, next_chunk first asks YouTube what already arrived.
            _, response = request.next_chunk()
        except (HttpError, GoogleAuthError, *CONNECTION_ERRORS) as e:
            retry = isinstance(e, CONNECTION_ERRORS) or (isinstance(e, HttpError) and e.resp.status in RETRY_STATUSES)
            if retry and retries < MAX_RETRIES:
                sleep(random.random() * min(2 ** retries, 60))
                retries += 1
                continue
            message = e.reason if isinstance(e, HttpError) else str(e)
            # Only an upload that never began is certainly not on YouTube. Once bytes
            # are moving, httplib2 may have quietly resent a request whose first
            # copy went through, so even a plain refusal proves nothing.
            if request.resumable_uri is None:
                raise UploadRefused(f"YouTube did not take the upload: {message}") from e
            raise UploadUncertain(f"the upload broke off and may or may not have finished: {message}") from e
    if not isinstance(response, dict) or not response.get("id"):
        raise UploadUncertain("YouTube accepted the upload but did not say which video it became")
    return response["id"]


def check_outcome(service, video_id: str, *, attempts: int = 20, wait: float = 15, sleep=time.sleep) -> Outcome:
    outcome = Outcome("unknown", None, None)
    for attempt in range(attempts):
        if attempt:
            sleep(wait)
        try:
            items = service.videos().list(part="status", id=video_id).execute().get("items", [])
        except (HttpError, GoogleAuthError, *CONNECTION_ERRORS):
            continue
        if not items:
            continue
        status = items[0]["status"]
        privacy, state = status.get("privacyStatus"), status.get("uploadStatus")
        if state == "processed":
            return Outcome("accepted", privacy, None)
        if state in ("rejected", "failed", "deleted"):
            return Outcome("rejected", privacy, status.get("rejectionReason") or status.get("failureReason") or state)
        outcome = Outcome("processing", privacy, None)
    return outcome
