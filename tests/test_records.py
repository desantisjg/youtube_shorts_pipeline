import pytest

from yt_shorts import ShortsError
from yt_shorts.records import Clip, Run, load_run, overlapping, save_run, source_key

URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def a_clip(state="posted"):
    return Clip(number=1, start=10.0, end=40.0, title="T", description="D", file="clips/a.mp4", state=state)


def a_run(state="posted"):
    return Run(source_url=URL, source_key="youtube-dQw4w9WgXcQ", clips=[a_clip(state)])


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://youtu.be/dQw4w9WgXcQ?si=abc&t=42",
    "https://m.youtube.com/watch?app=desktop&v=dQw4w9WgXcQ&list=PL1",
    "https://www.youtube.com/live/dQw4w9WgXcQ",
    "https://www.youtube.com/shorts/dQw4w9WgXcQ",
    "https://gaming.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
])
def test_all_youtube_link_forms_share_a_key(url):
    assert source_key(url) == "youtube-dQw4w9WgXcQ"


def test_other_sites_ignore_time_but_keep_identity():
    a = source_key("https://www.twitch.tv/videos/123?t=1h")
    assert a == source_key("https://www.twitch.tv/videos/123")
    assert a != source_key("https://www.twitch.tv/videos/124")
    assert source_key("https://www.facebook.com/watch?v=1") != source_key("https://www.facebook.com/watch?v=2")


@pytest.mark.parametrize("url", ["my video", "", "https://", "https://www.youtube.com/@somechannel"])
def test_not_a_video_link_is_refused(url):
    with pytest.raises(ShortsError):
        source_key(url)


def test_missing_record_is_empty(tmp_path):
    run = load_run(tmp_path, URL)
    assert run.clips == []
    assert run.next_number() == 1


def test_saved_record_round_trips(tmp_path):
    run = load_run(tmp_path / "runs", URL)
    run.clips.append(a_clip("ready"))
    save_run(tmp_path / "runs", run)
    assert load_run(tmp_path / "runs", "https://youtu.be/dQw4w9WgXcQ") == run
    assert run.next_number() == 2
    assert [p.name for p in (tmp_path / "runs").iterdir()] == ["youtube-dQw4w9WgXcQ.json"]


@pytest.mark.parametrize("text", ['{"clips": [', '{"clips": []}', '[]', ''])
def test_damaged_record_stops_and_is_left_alone(tmp_path, text):
    path = tmp_path / "youtube-dQw4w9WgXcQ.json"
    path.write_text(text)
    with pytest.raises(ShortsError, match="youtube-dQw4w9WgXcQ.json"):
        load_run(tmp_path, URL)
    assert path.read_text() == text


def test_get_finds_a_clip_or_says_it_is_missing():
    assert a_run().get(1).title == "T"
    with pytest.raises(ShortsError, match="2"):
        a_run().get(2)


@pytest.mark.parametrize("start,end,hit", [
    (39, 60, True), (0, 11, True), (20, 25, True), (40, 60, False), (0, 10, False)])
def test_overlap(start, end, hit):
    assert bool(overlapping(a_run(), start, end, {"posted"})) is hit


def test_overlap_respects_states_and_ignore():
    assert overlapping(a_run(), 10, 40, {"ready"}) == []
    assert overlapping(a_run(), 10, 40, {"posted"}, ignore=1) == []


@pytest.mark.parametrize("url", ["https://twitch.tv/videos/123", "https://m.twitch.tv/videos/123"])
def test_other_sites_ignore_www_and_mobile_prefixes(url):
    assert source_key(url) == source_key("https://www.twitch.tv/videos/123")
