"""A made-up channel for the dashboard's tests, and a stand-in for YouTube that answers with it.

The channel's figures match the ones in the chosen mockup. The stand-in's answers
are shaped like the real ones, and it is as strict as YouTube was when asked.
"""
import json
import socket
from dataclasses import replace
from datetime import date, datetime, timedelta
from urllib.parse import parse_qsl, urlsplit

import httplib2
import pytest
import requests

from yt_shorts.dashboard.figures import Answers, Day, Video, Watched
from yt_shorts.dashboard.youtube import SCOPES

NOW = datetime.fromisoformat("2026-12-31T11:52:00-05:00")


def spread(first, last, views=0, engaged=0, gained=0, lost=0):
    """One row per day from first to last, adding up to the numbers given."""
    first, last = date.fromisoformat(first), date.fromisoformat(last)
    count = (last - first).days + 1

    def share(total, i):
        return total // count + (i < total % count)
    return [Day((first + timedelta(i)).isoformat(), *(share(n, i) for n in (views, engaged, gained, lost)))
            for i in range(count)]


DAYS = [day for span in [
    ("2025-11-20", "2025-11-30", 300, 200, 9, 1),
    ("2025-12-01", "2025-12-31", 877, 570, 14, 2),
    ("2026-01-01", "2026-01-31", 853, 578, 12, 1),
    ("2026-02-01", "2026-02-28", 890, 622, 13, 2),
    ("2026-03-01", "2026-03-31", 1212, 854, 15, 1),
    ("2026-04-01", "2026-04-30", 1181, 832, 14, 3),
    ("2026-05-01", "2026-05-31", 2274, 1546, 24, 2),
    ("2026-06-01", "2026-06-30", 1941, 1329, 19, 4),
    ("2026-07-01", "2026-07-31", 2250, 1491, 23, 3),
    ("2026-08-01", "2026-08-31", 2311, 1540, 22, 2),
    ("2026-09-01", "2026-09-30", 2822, 1962, 28, 3),
    ("2026-10-01", "2026-10-04", 380, 268, 5, 1),
    ("2026-10-05", "2026-10-11", 572, 410, 10, 2),
    ("2026-10-12", "2026-10-18", 1316, 907, 8, 1),
    ("2026-10-19", "2026-10-25", 1135, 782, 8, 2),
    ("2026-10-26", "2026-10-31", 731, 504, 6, 1),
    ("2026-11-01", "2026-11-01", 140, 97, 1, 0),
    ("2026-11-02", "2026-11-08", 1516, 998, 12, 1),
    ("2026-11-09", "2026-11-15", 1657, 1084, 14, 1),
    ("2026-11-16", "2026-11-22", 1229, 745, 8, 2),
    ("2026-11-23", "2026-11-29", 1367, 822, 8, 1),
    ("2026-11-30", "2026-11-30", 220, 132, 1, 0),
    ("2026-12-01", "2026-12-06", 1119, 673, 9, 1),
    ("2026-12-07", "2026-12-13", 1116, 670, 7, 0),
    ("2026-12-14", "2026-12-20", 1479, 927, 11, 1),
    ("2026-12-21", "2026-12-27", 1607, 1024, 8, 1),
    ("2026-12-28", "2026-12-28", 202, 130, 1, 0),
] for day in spread(*span)]

# Title, published, views, likes, comments, engaged views, minutes watched
SHORTS = [
    ("Why your pancakes stick", "2025-11-24T17:00:00Z", 2926, 164, 13, 1910, 672),
    ("Salt before or after?", "2026-01-12T17:00:00Z", 1457, 72, 5, 951, 336),
    ("The quietest kettle", "2026-02-20T17:00:00Z", 2162, 82, 7, 1411, 594),
    ("Butter, but faster", "2026-03-28T17:00:00Z", 1756, 103, None, 1146, 498),
    ("How hot is medium heat, really?", "2026-05-06T17:00:00Z", 3702, 210, 18, 2416, 966),
    ("Rescuing split mayonnaise", "2026-06-11T17:00:00Z", 2168, 79, 7, 1415, 618),
    ("The bread test nobody does", "2026-07-19T17:00:00Z", 3074, 153, 10, 2006, 894),
    ("Leftover rice, two minutes", "2026-08-22T17:00:00Z", 1544, 70, 5, 1007, 390),
    ("A long sample title, to show how the table copes when a short needs more than one line",
     "2026-09-17T17:00:00Z", 3080, 144, 12, 2010, 846),
    ("One pan, no washing up", "2026-10-14T17:00:00Z", 3869, 155, 16, 2525, 918),
    ("The knife trick that saves onions", "2026-11-05T17:00:00Z", 4241, 194, 9, 2768, 1194),
    ("Peeling garlic in a jar", "2026-11-27T17:00:00Z", 1710, 81, 6, 1116, 420),
    ("Crisp potatoes without the oven", "2026-12-18T17:00:00Z", 1718, 83, 6, 1126, 432),
    ("What happens if you skip the rest", "2026-12-30T17:00:00Z", 47, 2, 0, None, None),
]
VIDEOS = [Video(f"sample-{i:04}", title, published, "public", views, likes, comments)
          for i, (title, published, views, likes, comments, _, _) in enumerate(SHORTS)]
WATCHED = {f"sample-{i:04}": Watched(engaged, minutes)
           for i, (*_, engaged, minutes) in enumerate(SHORTS) if minutes is not None}

CHANNEL = Answers(
    fetched=NOW.isoformat(), channel_id="UCsample", channel_title="Sample channel",
    started="2025-11-20T18:30:00.123456Z", subscribers=263,
    videos=[*VIDEOS, Video("sample-test", "A private test", "2026-12-01T17:00:00Z", "private", 2, 1, 1)],
    days=DAYS, watched={**WATCHED, "sample-test": Watched(1, 60)})


def many(count):
    """A channel with this many shorts, every one with its own numbers."""
    videos = [Video(f"many-{i:04}", f"Short {i}", "2026-06-01T17:00:00Z", "public", i, 1, 1) for i in range(count)]
    return replace(CHANNEL, videos=videos, watched={v.id: Watched(v.views + 1, 6 * v.views + 6) for v in videos})


# What YouTube says when something is wrong

OFFLINE = httplib2.ServerNotFoundError("Unable to find the server at youtube.googleapis.com")


def refusal(status, reason, message="Something YouTube says"):
    return status, {"error": {"code": status, "message": message,
                              "errors": [{"message": message, "domain": "youtube", "reason": reason}]}}


API_OFF = refusal(403, "accessNotConfigured",
                  "YouTube Analytics API has not been used in project 1 before or it is disabled.")
OVER_LIMIT = refusal(403, "quotaExceeded", 'The request cannot be completed because you have exceeded your <a href="/quota">quota</a>.')
SERVER_ERROR = refusal(503, "backendError", "Service unavailable")
NO_PLAYLIST = refusal(404, "playlistNotFound")

TOKEN_SERVER = "https://oauth2.googleapis.com/token"
REQUESTS = ("channel", "playlist", "videos", "days", "by-video")


class FakeYouTube:
    """Answers the dashboard's requests from the made-up channel, in place of the network."""

    def __init__(self, answers=CHANNEL):
        self.answers = answers
        self.asked = []         # (request, its parameters), in order
        self.problems = {}      # request -> an error to raise, or a status and body to return
        self.sign_in_refused = False
        self.before_answering = lambda: None

    def names(self):
        return [name for name, _ in self.asked]

    def install(self, monkeypatch):
        monkeypatch.setattr(httplib2.Http, "request", lambda http, *a, **kw: self._http(*a, **kw))
        monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", lambda adapter, request, **kw: self._google(request))
        return self

    def _http(self, uri, method="GET", body=None, headers=None, **kw):
        if uri.startswith(TOKEN_SERVER):  # renewing a sign-in that YouTube turned down partway
            status, answer = self._sign_in(body if isinstance(body, str) else body.decode())
            return httplib2.Response({"status": status, "content-type": "application/json"}), json.dumps(answer).encode()
        parts = urlsplit(uri)
        # Google's client moves a long query into the body and says so in a header.
        overridden = method == "POST" and (headers or {}).get("x-http-method-override") == "GET"
        assert method == "GET" or overridden, f"the dashboard must only read, but sent a {method}"
        params = dict(parse_qsl(body if overridden else parts.query))
        name = {"/youtube/v3/channels": "channel", "/youtube/v3/playlistItems": "playlist",
                "/youtube/v3/videos": "videos"}.get(parts.path)
        if parts.path == "/v2/reports":
            name = {"day": "days", "video": "by-video"}[params["dimensions"]]
        assert name, f"unexpected request to {uri}"
        self.asked.append((name, params))
        self.before_answering()
        problem = self.problems.get(name)
        if isinstance(problem, Exception):
            raise problem
        status, answer = problem or getattr(self, "_" + name.replace("-", "_"))(params)
        return httplib2.Response({"status": status, "content-type": "application/json"}), \
            answer if isinstance(answer, bytes) else json.dumps(answer).encode()

    def _google(self, request):
        """A sign-in made or renewed before any request to YouTube."""
        assert request.url.startswith(TOKEN_SERVER), f"unexpected request to {request.url}"
        body = request.body if isinstance(request.body, str) else request.body.decode()
        response = requests.Response()
        response.status_code, answer = self._sign_in(body)
        response.request, response.url, response._content = request, request.url, json.dumps(answer).encode()
        return response

    def _sign_in(self, body):
        """Google's sign-in server, which swaps a code or an old sign-in for a new one."""
        self.asked.append(("sign-in", dict(parse_qsl(body))))
        if self.sign_in_refused:
            return 400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
        return 200, {"access_token": "new", "refresh_token": "r", "expires_in": 3600, "token_type": "Bearer",
                     "scope": " ".join(SCOPES)}

    def _channel(self, params):
        a = self.answers
        hidden = a.subscribers is None
        return 200, {"items": [{"id": a.channel_id, "snippet": {"title": a.channel_title, "publishedAt": a.started},
                                "contentDetails": {"relatedPlaylists": {"likes": "LL", "uploads": "UUsample"}},
                                "statistics": {"viewCount": "0", "videoCount": str(len(a.videos)), "hiddenSubscriberCount": hidden,
                                               **({} if hidden else {"subscriberCount": str(a.subscribers)})}}]}

    def _playlist(self, params):
        assert params["playlistId"] == "UUsample" and int(params["maxResults"]) <= 50
        start, size = int(params.get("pageToken", 0)), int(params["maxResults"])
        page = self.answers.videos[start:start + size]
        more = {"nextPageToken": str(start + size)} if start + size < len(self.answers.videos) else {}
        return 200, {"items": [{"contentDetails": {"videoId": v.id}} for v in page], **more}

    def _videos(self, params):
        ids = params["id"].split(",")
        assert len(ids) <= 50
        def counts(v):
            named = {"viewCount": v.views, "likeCount": v.likes, "commentCount": v.comments}
            return {k: str(n) for k, n in named.items() if n is not None}
        return 200, {"items": [{"id": v.id, "snippet": {"title": v.title, "publishedAt": v.published},
                                "status": {"privacyStatus": v.privacy, "uploadStatus": "processed"}, "statistics": counts(v)}
                               for v in self.answers.videos if v.id in ids]}

    def _days(self, params):
        a, start, end = self.answers, params["startDate"], params["endDate"]
        columns = {"views": "views", "engagedViews": "engaged", "subscribersGained": "gained", "subscribersLost": "lost"}
        rows = [[d.day, *(getattr(d, columns[m]) if m in columns else 0 for m in params["metrics"].split(","))]
                for d in a.days if start <= d.day <= end]
        # YouTube fills the days before the channel existed with zeros.
        early, first = date.fromisoformat(start), rows[0][0] if rows else start
        before = [[(early + timedelta(i)).isoformat(), *[0] * len(params["metrics"].split(","))]
                  for i in range((date.fromisoformat(first) - early).days)]
        return self._report(params, before + rows)

    def _by_video(self, params):
        ids = params["filters"].removeprefix("video==").split(",")
        assert len(ids) <= 200 and int(params["maxResults"]) == 200 and params["sort"]
        if params["startDate"] > params["endDate"]:
            return refusal(412, "invalidParameter", "'start-date' must be before or the same as the 'end-date'.")
        columns = {"engagedViews": "engaged", "estimatedMinutesWatched": "minutes"}
        return self._report(params, [[i, *(getattr(self.answers.watched[i], columns[m]) for m in params["metrics"].split(","))]
                                     for i in ids if i in self.answers.watched])

    def _report(self, params, rows):
        assert params["ids"] == f"channel=={self.answers.channel_id}"
        names = [params["dimensions"], *params["metrics"].split(",")]
        return 200, {"kind": "youtubeAnalytics#resultTable", "columnHeaders": [{"name": n} for n in names], "rows": rows}


@pytest.fixture(autouse=True)
def only_this_computer(monkeypatch):
    """Fails the test if anything tries to connect beyond this computer, even if the program copes with it."""
    tried, connect, look_up = [], socket.socket.connect, socket.getaddrinfo
    local = ("127.0.0.1", "localhost", "::1", "", None)

    def guarded_connect(self, address):
        if isinstance(address, tuple) and address[0] not in local:
            tried.append(address)
            raise ConnectionRefusedError("tests may not leave this computer")
        return connect(self, address)

    def guarded_look_up(host, *a, **kw):
        if host not in local:
            tried.append(host)
            raise socket.gaierror("tests may not leave this computer")
        return look_up(host, *a, **kw)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_look_up)
    yield
    assert not tried, f"tried to connect to {tried}"


@pytest.fixture
def root(tmp_path):
    """A project that can upload to the made-up channel, and is signed in to the dashboard."""
    local = tmp_path / ".local"
    local.mkdir()
    (local / "token.json").write_text("upload sign-in")
    (local / "channel.json").write_text(json.dumps({"id": "UCsample", "title": "Sample channel"}))
    (tmp_path / "client_secrets.json").write_text(json.dumps({"installed": {
        "client_id": "c", "client_secret": "s", "redirect_uris": ["http://localhost"],
        "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": TOKEN_SERVER}}))
    write_token(local)
    return tmp_path


def write_token(local, expiry="2999-01-01T00:00:00Z"):
    (local / "dashboard-token.json").write_text(json.dumps({
        "token": "good", "refresh_token": "r", "client_id": "c", "client_secret": "s",
        "token_uri": TOKEN_SERVER, "expiry": expiry}))


@pytest.fixture
def fake(monkeypatch):
    return FakeYouTube().install(monkeypatch)
