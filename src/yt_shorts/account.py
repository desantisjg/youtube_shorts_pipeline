"""Signing in to Google, and making sure uploads only reach the chosen channel."""
import http.client
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

import httplib2
from google.auth.exceptions import GoogleAuthError, RefreshError, TransportError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from oauthlib.oauth2.rfc6749.errors import OAuth2Error

from yt_shorts import ShortsError

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",  # to confirm the channel and see rejections
]
CONNECTION_ERRORS = (httplib2.HttpLib2Error, http.client.HTTPException, OSError, TransportError)
SIGN_IN = "run `uv run yt-shorts sign-in`"


class SignInNeeded(ShortsError):
    """There is no usable sign-in, so someone has to sign in again."""


@dataclass(frozen=True)
class Channel:
    id: str
    title: str


def browser_flow(secrets: Path, scopes: list[str] = SCOPES) -> Credentials:
    if not secrets.exists():
        raise ShortsError(f"{secrets} is missing; download the OAuth client file from Google Cloud")
    try:
        return InstalledAppFlow.from_client_secrets_file(str(secrets), scopes).run_local_server(port=0)
    except OAuth2Error as e:
        raise ShortsError("the Google sign-in was cancelled or refused; sign in again to retry") from e
    except Warning as e:  # how the library reports that fewer permissions were granted than asked
        raise ShortsError("sign-in needs both permission boxes ticked; sign in again and tick them") from e


def build_service(creds):
    return build("youtube", "v3", credentials=creds, static_discovery=True)


def sign_in(secrets: Path, local: Path, *, change_channel: bool = False,
            flow=browser_flow, build=build_service) -> Channel:
    creds = flow(secrets)
    channel = get_channel(build(creds))
    remembered = None if change_channel else remembered_channel(local)
    if remembered and remembered.id != channel.id:
        raise ShortsError(f"you signed in to {channel.title!r}, but uploads are set to go to {remembered.title!r}. "
                          "Nothing was changed. Sign in again and pick that channel, or add --change-channel to switch")
    write_private(local / "token.json", creds.to_json())
    write_private(local / "channel.json", json.dumps(asdict(channel)))
    return channel


def connect(local: Path):
    return build_service(load_sign_in(local / "token.json"))


def load_sign_in(token: Path, scopes: list[str] = SCOPES, how: str = SIGN_IN) -> Credentials:
    """The saved sign-in, renewed if it is out of date. `how` tells the user how to replace it."""
    if not token.exists():
        raise SignInNeeded(f"not signed in to YouTube; {how}")
    try:
        creds = Credentials.from_authorized_user_file(str(token), scopes)
        if not creds.valid:
            creds.refresh(Request())
            write_private(token, creds.to_json())
    except (RefreshError, ValueError) as e:
        raise SignInNeeded(f"the YouTube sign-in has expired or is damaged; {how}") from e
    except GoogleAuthError as e:
        raise ShortsError(f"could not reach Google to check the sign-in: {e}") from e
    return creds


def get_channel(service) -> Channel:
    try:
        items = service.channels().list(part="snippet", mine=True).execute().get("items", [])
    except HttpError as e:
        if e.resp.status == 403:
            raise ShortsError(f"YouTube refused access ({e.reason}). Either a permission box was left unticked at "
                              "sign-in, or the YouTube Data API v3 is not enabled in Google Cloud") from e
        raise ShortsError(f"YouTube could not say which channel this is: {e.reason}") from e
    except (GoogleAuthError, *CONNECTION_ERRORS) as e:
        raise ShortsError(f"could not reach YouTube to check the channel: {e}") from e
    if not items:
        raise ShortsError("this Google account has no YouTube channel")
    return Channel(items[0]["id"], items[0]["snippet"]["title"])


def require_channel(service, local: Path) -> Channel:
    remembered = remembered_channel(local)
    if not remembered:
        raise ShortsError(f"no channel has been chosen yet; {SIGN_IN}")
    channel = get_channel(service)
    if channel.id != remembered.id:
        raise ShortsError(f"signed in to {channel.title!r}, but uploads are set to go to {remembered.title!r}. "
                          "Nothing was uploaded")
    return channel


def remembered_channel(local: Path) -> Channel | None:
    path = local / "channel.json"
    if not path.exists():
        return None
    try:
        return Channel(**json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, TypeError) as e:
        raise ShortsError(f"{path} is damaged, so the chosen channel is unknown; "
                          "run `uv run yt-shorts sign-in --change-channel` and pick it again") from e


def write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.unlink(missing_ok=True)
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(part, path)
