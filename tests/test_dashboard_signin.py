"""The dashboard's own read-only sign-in, which must never disturb the one used for uploads."""
import json

import google.auth.exceptions
import google.oauth2.credentials
import pytest
from conftest import reply
from google_auth_oauthlib.flow import InstalledAppFlow

from yt_shorts import ShortsError, account
from yt_shorts.dashboard import youtube as dashboard

READ_ONLY = {"https://www.googleapis.com/auth/youtube.readonly",
             "https://www.googleapis.com/auth/yt-analytics.readonly"}
UPLOADING = {"https://www.googleapis.com/auth/youtube.upload",
             "https://www.googleapis.com/auth/youtube.readonly"}
MINE = reply({"items": [{"id": "UC1", "snippet": {"title": "My Channel"}}]})
OTHER = reply({"items": [{"id": "UC2", "snippet": {"title": "Other Channel"}}]})


class FakeCreds:
    def to_json(self):
        return "dashboard sign-in"


@pytest.fixture
def root(tmp_path):
    """A project that is already signed in for uploads."""
    local = tmp_path / ".local"
    local.mkdir()
    (local / "token.json").write_text("upload sign-in")
    (local / "channel.json").write_text(json.dumps({"id": "UC1", "title": "My Channel"}))
    (tmp_path / "client_secrets.json").write_text(json.dumps({"installed": {
        "client_id": "c", "client_secret": "s", "redirect_uris": ["http://localhost"],
        "auth_uri": "https://example.com/auth", "token_uri": "https://example.com/token"}}))
    return tmp_path


@pytest.fixture
def asked(monkeypatch):
    """The permissions Google's consent page would list, collected instead of opening a browser."""
    seen = []

    def consent(self, **kw):
        seen.append(set(self.oauth2session.scope))
        return FakeCreds()
    monkeypatch.setattr(InstalledAppFlow, "run_local_server", consent)
    return seen


@pytest.fixture
def sign(root, asked, youtube):
    def do(channel_reply):
        return dashboard.sign_in(root / "client_secrets.json", root / ".local",
                                 build=lambda creds: youtube(channel_reply)[0])
    return do


def files(local):
    return {p.name: p.read_bytes() for p in local.iterdir()}


def test_asks_for_exactly_the_two_read_only_permissions(sign, asked):
    sign(MINE)
    assert asked == [READ_ONLY]


def test_saves_only_its_own_private_file(sign, root):
    before = files(root / ".local")
    assert sign(MINE).id == "UC1"
    after = files(root / ".local")
    assert after.pop("dashboard-token.json") == b"dashboard sign-in"
    assert after == before
    assert (root / ".local/dashboard-token.json").stat().st_mode & 0o777 == 0o600


def test_another_channel_is_refused_and_nothing_is_saved(sign, root):
    before = files(root / ".local")
    with pytest.raises(dashboard.WrongChannel, match="(?s)My Channel.*--sign-in") as e:
        sign(OTHER)
    assert "Other Channel" not in str(e.value)
    assert files(root / ".local") == before


def test_without_an_upload_channel_says_to_choose_one_first(sign, root, asked):
    (root / ".local/channel.json").unlink()
    with pytest.raises(ShortsError, match="uv run yt-shorts sign-in` first"):
        sign(MINE)
    assert asked == []  # nobody is sent through a sign-in that can't be used
    assert not (root / ".local/dashboard-token.json").exists()


def write_token(path, expiry="2020-01-01T00:00:00Z"):
    path.write_text(json.dumps({
        "token": "old", "refresh_token": "r", "client_id": "c", "client_secret": "s",
        "token_uri": "https://oauth2.googleapis.com/token", "expiry": expiry}))


@pytest.mark.parametrize("state", ["missing", "expired", "damaged"])
def test_an_unusable_sign_in_gives_the_dashboards_command(root, monkeypatch, state):
    token = root / ".local/dashboard-token.json"
    if state == "expired":
        write_token(token)
    if state == "damaged":
        token.write_text("{")

    def refuse(self, request):
        raise google.auth.exceptions.RefreshError("invalid_grant")
    monkeypatch.setattr(google.oauth2.credentials.Credentials, "refresh", refuse)
    with pytest.raises(account.SignInNeeded) as e:
        dashboard.load_sign_in(root / ".local")
    assert "`uv run yt-shorts dashboard --sign-in`" in str(e.value)
    assert "`uv run yt-shorts sign-in`" not in str(e.value)


@pytest.mark.parametrize("error", [google.auth.exceptions.TransportError("no network"),
                                   google.auth.exceptions.RefreshError("server_error", retryable=True)])
def test_google_being_unreachable_is_not_mistaken_for_an_expired_sign_in(root, monkeypatch, error):
    write_token(root / ".local/dashboard-token.json")

    def fail(self, request):
        raise error
    monkeypatch.setattr(google.oauth2.credentials.Credentials, "refresh", fail)
    with pytest.raises(dashboard.Unreachable):
        dashboard.load_sign_in(root / ".local")


def test_uploading_still_uses_its_own_sign_in_and_permissions(root, asked, monkeypatch):
    account.browser_flow(root / "client_secrets.json")
    assert asked == [UPLOADING]

    write_token(root / ".local/token.json", expiry="2999-01-01T00:00:00Z")
    (root / ".local/dashboard-token.json").write_text("not for uploads")
    used = []
    monkeypatch.setattr(account, "build_service", used.append)
    account.connect(root / ".local")
    assert set(used[0].scopes) == UPLOADING and used[0].token == "old"
