import json
from pathlib import Path

import google.auth.exceptions
import httplib2
import google.oauth2.credentials
import pytest
from conftest import reply
from google_auth_oauthlib.flow import InstalledAppFlow
from oauthlib.oauth2.rfc6749.errors import AccessDeniedError

from yt_shorts import ShortsError
from yt_shorts.account import Channel, browser_flow, connect, get_channel, require_channel, sign_in

SECRETS = Path("client_secrets.json")
MINE = reply({"items": [{"id": "UC1", "snippet": {"title": "My Channel"}}]})
OTHER = reply({"items": [{"id": "UC2", "snippet": {"title": "Other Channel"}}]})


class FakeCreds:
    def __init__(self, text):
        self.text = text

    def to_json(self):
        return self.text


@pytest.fixture
def sign(tmp_path, youtube):
    def do(token, channel_reply, **kw):
        return sign_in(SECRETS, tmp_path / ".local", flow=lambda s: FakeCreds(token),
                       build=lambda c: youtube(channel_reply)[0], **kw)
    return do


def test_first_sign_in_remembers_channel(sign, tmp_path, youtube):
    assert sign("one", MINE) == Channel("UC1", "My Channel")
    token = tmp_path / ".local/token.json"
    assert token.read_text() == "one"
    assert token.stat().st_mode & 0o777 == 0o600
    assert require_channel(youtube(MINE)[0], tmp_path / ".local") == Channel("UC1", "My Channel")


def test_signing_in_to_another_channel_is_refused_and_keeps_old_sign_in(sign, tmp_path, youtube):
    sign("one", MINE)
    with pytest.raises(ShortsError, match="--change-channel"):
        sign("two", OTHER)
    assert (tmp_path / ".local/token.json").read_text() == "one"
    require_channel(youtube(MINE)[0], tmp_path / ".local")


def test_signing_in_again_to_the_same_channel_replaces_the_token(sign, tmp_path):
    sign("one", MINE)
    sign("two", MINE)
    assert (tmp_path / ".local/token.json").read_text() == "two"


def test_change_channel_is_allowed_when_asked(sign, tmp_path, youtube):
    sign("one", MINE)
    assert sign("two", OTHER, change_channel=True).id == "UC2"
    require_channel(youtube(OTHER)[0], tmp_path / ".local")


def test_upload_channel_must_match(sign, tmp_path, youtube):
    sign("one", MINE)
    with pytest.raises(ShortsError, match="My Channel"):
        require_channel(youtube(OTHER)[0], tmp_path / ".local")


def test_no_remembered_channel_is_refused(tmp_path, youtube):
    with pytest.raises(ShortsError, match="yt-shorts sign-in"):
        require_channel(youtube(MINE)[0], tmp_path)


def test_account_without_channel(youtube):
    with pytest.raises(ShortsError, match="no YouTube channel"):
        get_channel(youtube(reply({"items": []}))[0])


def test_missing_permission_explains_both_causes(youtube):
    denied = reply({"error": {"code": 403, "message": "denied"}}, status=403)
    with pytest.raises(ShortsError, match="(?s)box.*enabled"):
        get_channel(youtube(denied)[0])


def test_never_signed_in(tmp_path):
    with pytest.raises(ShortsError, match="yt-shorts sign-in"):
        connect(tmp_path)


def write_token(folder, expiry):
    (folder / "token.json").write_text(json.dumps({
        "token": "old", "refresh_token": "r", "client_id": "c", "client_secret": "s",
        "token_uri": "https://oauth2.googleapis.com/token", "expiry": expiry}))


def test_expired_sign_in_says_to_sign_in_again(tmp_path, monkeypatch):
    write_token(tmp_path, "2020-01-01T00:00:00Z")

    def refuse(self, request):
        raise google.auth.exceptions.RefreshError("invalid_grant")
    monkeypatch.setattr(google.oauth2.credentials.Credentials, "refresh", refuse)
    with pytest.raises(ShortsError, match="yt-shorts sign-in"):
        connect(tmp_path)


def test_stale_token_is_refreshed_and_saved_privately(tmp_path, monkeypatch):
    write_token(tmp_path, "2020-01-01T00:00:00Z")

    def renew(self, request):
        self.token, self.expiry = "new", None
    monkeypatch.setattr(google.oauth2.credentials.Credentials, "refresh", renew)
    connect(tmp_path)
    assert json.loads((tmp_path / "token.json").read_text())["token"] == "new"
    assert (tmp_path / "token.json").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("error", [httplib2.ServerNotFoundError("no network"), ConnectionResetError("dropped"),
                                   google.auth.exceptions.TransportError("no network")])
def test_no_network_is_explained(youtube, error):
    service, http = youtube()

    def fail(*a, **k):
        raise error
    http.request = fail
    with pytest.raises(ShortsError, match="reach YouTube"):
        get_channel(service)


def test_damaged_channel_file_blocks_uploads_but_can_be_replaced(sign, tmp_path, youtube):
    sign("one", MINE)
    (tmp_path / ".local/channel.json").write_text("{")
    with pytest.raises(ShortsError, match="--change-channel"):
        require_channel(youtube(MINE)[0], tmp_path / ".local")
    with pytest.raises(ShortsError, match="--change-channel"):
        sign("two", MINE)
    assert sign("two", MINE, change_channel=True).id == "UC1"
    require_channel(youtube(MINE)[0], tmp_path / ".local")


@pytest.mark.parametrize("error,words", [(AccessDeniedError(), "cancelled"), (Warning("scope changed"), "both permission")])
def test_declining_in_the_browser_is_explained(tmp_path, monkeypatch, error, words):
    secrets = tmp_path / "secrets.json"
    secrets.write_text(json.dumps({"installed": {
        "client_id": "c", "client_secret": "s", "redirect_uris": ["http://localhost"],
        "auth_uri": "https://example.com/auth", "token_uri": "https://example.com/token"}}))

    def decline(self, **kw):
        raise error
    monkeypatch.setattr(InstalledAppFlow, "run_local_server", decline)
    with pytest.raises(ShortsError, match=words):
        browser_flow(secrets)
