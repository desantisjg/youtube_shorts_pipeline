"""Turning YouTube's answers into the dashboard's records, and its refusals into reasons."""
from dataclasses import replace

import pytest
from dashboard_fakes import (API_OFF, CHANNEL, DAYS, NO_PLAYLIST, NOW, OFFLINE, OVER_LIMIT, REQUESTS, SERVER_ERROR,
                             FakeYouTube, fake, many, only_this_computer, refusal, root, spread, write_token)

from yt_shorts import ShortsError
from yt_shorts.account import SignInNeeded
from yt_shorts.dashboard.figures import present
from yt_shorts.dashboard.youtube import NotEnabled, Unreachable, WrongChannel, fetch


@pytest.fixture
def ask(root, fake):
    return lambda now=NOW: fetch(root / ".local", now)


def test_answers_become_the_records_behind_the_mockup(ask):
    got = ask()
    assert replace(got, days=DAYS) == CHANNEL
    # The days before the channel existed come back as zeros, and the page ignores them.
    assert [d for d in got.days if d.day >= "2025-11-20"] == DAYS
    assert present(got, NOW) == present(CHANNEL, NOW)


def test_sends_the_five_requests_in_order_with_the_right_dates_and_channel(ask, fake):
    ask()
    assert fake.names() == list(REQUESTS)
    asked = dict(fake.asked)
    assert asked["channel"]["mine"] == "true"
    assert asked["playlist"]["playlistId"] == "UUsample"
    assert set(asked["videos"]["part"].split(",")) == {"snippet", "status", "statistics"}
    days, by_video = asked["days"], asked["by-video"]
    assert days["ids"] == by_video["ids"] == "channel==UCsample"
    assert (days["startDate"], days["endDate"]) == ("2025-11-01", "2026-12-31")
    # Watch time isn't used from here, but YouTube stops at the last day everything asked for is ready.
    assert set(days["metrics"].split(",")) == {"views", "engagedViews", "subscribersGained", "subscribersLost",
                                               "estimatedMinutesWatched"}
    # From the channel's first day, 20 Nov 2025 in California, to the last day the request before returned.
    assert (by_video["startDate"], by_video["endDate"]) == ("2025-11-20", "2026-12-28")
    assert by_video["metrics"] == "engagedViews,estimatedMinutesWatched"


def test_today_is_the_day_in_california(ask, fake):
    ask(NOW.replace(year=2027, month=1, day=1, hour=1))  # 1 am in New York, still December in California
    assert dict(fake.asked)["days"]["endDate"] == "2026-12-31"


@pytest.mark.parametrize("count,pages,reports", [(50, 1, 1), (51, 2, 1), (200, 4, 1), (201, 5, 2)])
def test_every_video_is_asked_for_once_and_none_is_lost(ask, fake, count, pages, reports):
    fake.answers = many(count)
    got = ask()
    assert (got.videos, got.watched) == (fake.answers.videos, fake.answers.watched)
    assert [fake.names().count(n) for n in ("playlist", "videos", "by-video")] == [pages, pages, reports]
    for name, key in (("videos", "id"), ("by-video", "filters")):
        asked = [i for n, p in fake.asked if n == name for i in p[key].removeprefix("video==").split(",")]
        assert sorted(asked) == sorted(v.id for v in fake.answers.videos)


@pytest.mark.parametrize("problem", [None, NO_PLAYLIST])
def test_no_videos(ask, fake, problem):
    fake.answers = replace(CHANNEL, videos=[], watched={})
    fake.problems["playlist"] = problem
    got = ask()
    assert got.videos == [] and got.watched == {}
    assert fake.names() == ["channel", "playlist", "days"]


def test_the_last_day_returned_is_the_day_figures_run_to(ask, fake):
    fake.answers = replace(CHANNEL, days=[d for d in DAYS if d.day <= "2026-12-20"])
    assert present(ask(), NOW)["leftOut"].startswith("Watch time runs to 20 Dec.")
    assert dict(fake.asked)["by-video"]["endDate"] == "2026-12-20"


@pytest.mark.parametrize("days", [spread("2026-12-01", "2026-12-28"), []])
def test_a_channel_newer_than_the_figures_skips_the_request_youtube_would_refuse(ask, fake, days):
    fake.answers = replace(CHANNEL, started="2026-12-29T20:00:00.75Z", watched={}, days=days)
    assert ask().watched == {}
    assert "by-video" not in fake.names()


def test_hidden_counts_are_not_mistaken_for_zero(ask, fake):
    video = replace(CHANNEL.videos[0], likes=None, comments=None)
    fake.answers = replace(CHANNEL, videos=[video], subscribers=None)
    got = ask()
    assert got.videos == [video] and got.subscribers is None


# When something is wrong

@pytest.mark.parametrize("channel_id", ["UCother", None])
def test_wrong_channel_stops_after_the_first_request(ask, fake, channel_id):
    fake.answers = replace(CHANNEL, channel_id="UCother", channel_title="Somebody else")
    if channel_id is None:  # a Google account without a channel
        fake.problems["channel"] = (200, {"pageInfo": {"totalResults": 0}})
    with pytest.raises(WrongChannel, match="(?s)Sample channel.*dashboard --sign-in") as e:
        ask()
    assert "Somebody else" not in str(e.value)
    assert fake.names() == ["channel"]


@pytest.mark.parametrize("request_name", REQUESTS)
@pytest.mark.parametrize("problem,kind,words", [
    (OFFLINE, Unreachable, "YouTube couldn't be reached"),
    (ConnectionResetError("dropped"), Unreachable, "YouTube couldn't be reached"),
    (API_OFF, NotEnabled, "isn't enabled.*Google Cloud"),
    (OVER_LIMIT, ShortsError, "limit"),
    (SERVER_ERROR, ShortsError, "problem at its end"),
    (refusal(400, "badRequest", "The <code>thing</code> is wrong"), ShortsError, "The thing is wrong"),
    (refusal(401, "authError"), SignInNeeded, "dashboard --sign-in"),
    (refusal(403, "insufficientPermissions"), SignInNeeded, "dashboard --sign-in"),
])
def test_each_problem_gives_its_own_reason(ask, fake, request_name, problem, kind, words):
    fake.problems[request_name] = problem
    with pytest.raises(kind, match=words) as e:
        ask()
    assert type(e.value) is kind or kind is ShortsError
    later = REQUESTS[REQUESTS.index(request_name) + 1:]
    assert not set(later) & set(fake.names())


def test_says_which_api_is_off(ask, fake):
    fake.problems["days"] = API_OFF
    with pytest.raises(NotEnabled, match="YouTube Analytics API"):
        ask()
    fake.problems["channel"] = API_OFF
    with pytest.raises(NotEnabled, match="YouTube Data API v3"):
        ask()


def test_expired_sign_in_is_not_mistaken_for_a_lost_connection(ask, fake, root):
    write_token(root / ".local", expiry="2020-01-01T00:00:00Z")
    fake.sign_in_refused = True
    with pytest.raises(SignInNeeded, match="dashboard --sign-in"):
        ask()
    assert fake.names() == ["sign-in"]


def test_a_sign_in_cancelled_while_it_was_still_fresh(ask, fake):
    fake.problems["channel"] = refusal(401, "authError")
    fake.sign_in_refused = True
    with pytest.raises(SignInNeeded, match="dashboard --sign-in"):
        ask()


def test_an_unreadable_answer_is_explained(ask, fake):
    fake.problems["channel"] = (200, b"<html>Sign in to the airport wifi</html>")
    with pytest.raises(ShortsError, match="couldn't be read"):
        ask()
