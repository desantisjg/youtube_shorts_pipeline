import json

import pytest
from conftest import reply

from yt_shorts import cli
from yt_shorts.account import Channel
from yt_shorts.records import Clip, load_run, save_run
from yt_shorts.upload import Outcome, UploadRefused, UploadUncertain

URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
SHORT = "https://www.youtube.com/shorts/abc"
MINE = reply({"items": [{"id": "UC1", "snippet": {"title": "My Channel"}}]})
OTHER = reply({"items": [{"id": "UC2", "snippet": {"title": "Other Channel"}}]})
START = reply(location="http://up.example/1")
DONE = reply({"id": "abc"})


def status(privacy="public", state="processed", **extra):
    return reply({"items": [{"status": {"uploadStatus": state, "privacyStatus": privacy, **extra}}]})


class App:
    """Runs commands in a throwaway project that is signed in to channel UC1."""

    def __init__(self, root, youtube, make_video):
        self.root, self.youtube, self.make_video, self.http = root, youtube, make_video, None
        (root / ".local").mkdir(parents=True)
        (root / ".local/channel.json").write_text(json.dumps({"id": "UC1", "title": "My Channel"}))

    def __call__(self, *args, replies=()):
        service, self.http = self.youtube(*replies)
        return cli.main([str(a) for a in args], root=self.root, connect=lambda local: service, sleep=lambda s: None)

    def upload(self, *extra, replies=(MINE, START, DONE, status())):
        return self("upload", "--source", URL, "--clip", 1, *extra, replies=replies)

    def write(self, **changes):
        fields = {"source": URL, "start": 10, "end": 40, "title": "T", "description": "D"} | changes
        if "clip" not in fields:
            fields["clip"] = str(self.make_video())
        path = self.root / "request.json"
        path.write_text(json.dumps({k: v for k, v in fields.items() if v is not None}))
        return path

    def seed(self, state, start=10.0, end=40.0):
        video = self.make_video("seed.mp4")
        run = load_run(self.root / "runs", URL)
        run.clips.append(Clip(run.next_number(), start, end, "T", "D", str(video), state))
        save_run(self.root / "runs", run)

    @property
    def clips(self):
        return load_run(self.root / "runs", URL).clips

    @property
    def sent(self):
        return json.loads(next(r[2] for r in self.http.request_sequence if r[1] == "POST"))


@pytest.fixture
def app(tmp_path, youtube, make_video):
    return App(tmp_path / "project", youtube, make_video)


def test_add_then_upload_posts_publicly(app, capsys):
    assert app("add", app.write()) == 0
    assert app.clips[0].state == "ready"
    assert app.upload() == 0
    clip = app.clips[0]
    assert (clip.state, clip.video_id, clip.url) == ("posted", "abc", SHORT)
    assert app.sent["status"]["privacyStatus"] == "public"
    assert f"live: {SHORT}" in capsys.readouterr().out


def test_private_flag(app, capsys):
    app("add", app.write())
    assert app.upload("--private", replies=(MINE, START, DONE, status("private"))) == 0
    assert app.sent["status"]["privacyStatus"] == "private"
    out = capsys.readouterr().out
    assert f"posted: {SHORT} (private)" in out
    assert "live" not in out and "warning" not in out


def test_title_survives_untouched(app):
    title = "It's $500 \"off\" `now` \u2014 caf\u00e9 \U0001f480"
    app("add", app.write(title=title))
    app.upload()
    assert app.sent["snippet"]["title"] == title


def test_added_clip_no_longer_depends_on_the_original_file(app):
    video = app.make_video("original.mp4")
    app("add", app.write(clip=str(video)))
    video.unlink()
    assert app.upload() == 0


def test_add_refuses_page_instead_of_video_and_records_nothing(app, tmp_path):
    page = tmp_path / "page.mp4"
    page.write_text("<html>expired</html>")
    assert app("add", app.write(clip=str(page))) == 1
    assert app.clips == []
    assert list((app.root / "clips").glob("*")) == []


@pytest.mark.parametrize("change,word", [
    ({"title": None}, "title"), ({"clip": None}, "clip"), ({"start": "10"}, "start"), ({"end": 10}, "end"),
    ({"start": -1}, "start"), ({"title": "x" * 101}, "title"), ({"source": "nope"}, "link")])
def test_add_refuses_bad_details_and_names_them(app, capsys, change, word):
    assert app("add", app.write(**change)) == 1
    assert word in capsys.readouterr().err
    assert app.clips == []


def test_add_refuses_unreadable_request(app, tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    assert app("add", bad) == 1
    assert app("add", tmp_path / "missing.json") == 1
    assert capsys.readouterr().err.count("error:") == 2


@pytest.mark.parametrize("state", ["ready", "uploading", "posted"])
def test_add_refuses_overlap(app, state):
    app.seed(state)
    assert app("add", app.write(start=39, end=60)) == 1
    assert len(app.clips) == 1


def test_add_allows_overlap_with_held(app):
    app.seed("held")
    assert app("add", app.write()) == 0
    assert [c.state for c in app.clips] == ["held", "ready"]


@pytest.mark.parametrize("state", ["uploading", "posted", "held"])
def test_only_ready_clips_upload(app, state):
    app.seed(state)
    assert app.upload() == 1
    assert app.http.request_sequence == []
    assert app.clips[0].state == state


def test_upload_refuses_overlap_with_a_posted_clip(app):
    app.seed("ready")
    app.seed("posted", start=30.0, end=50.0)
    assert app.upload() == 1
    assert app.http.request_sequence == []


def test_wrong_channel_sends_nothing(app):
    app.seed("ready")
    assert app.upload(replies=(OTHER,)) == 1
    assert len(app.http.request_sequence) == 1
    assert app.clips[0].state == "ready"


def test_state_is_uploading_before_the_first_byte(app, monkeypatch):
    app.seed("ready")
    seen = []
    monkeypatch.setattr(cli, "upload_video", lambda *a, **k: seen.append(app.clips[0].state) or "abc")
    app.upload(replies=(MINE, status()))
    assert seen == ["uploading"]


def test_refused_upload_goes_back_to_ready(app, monkeypatch, capsys):
    app.seed("ready")

    def refuse(*a, **k):
        raise UploadRefused("quota used up")
    monkeypatch.setattr(cli, "upload_video", refuse)
    assert app.upload(replies=(MINE,)) == 1
    assert app.clips[0].state == "ready"
    assert "quota used up" in capsys.readouterr().err


def test_uncertain_upload_stays_uploading(app, monkeypatch, capsys):
    app.seed("ready")

    def lose(*a, **k):
        raise UploadUncertain("connection lost")
    monkeypatch.setattr(cli, "upload_video", lose)
    assert app.upload(replies=(MINE,)) == 1
    assert app.clips[0].state == "uploading"
    err = capsys.readouterr().err
    assert "YouTube Studio" in err and "resolve" in err


def test_interrupted_upload_stays_uploading(app, monkeypatch):
    app.seed("ready")

    def interrupt(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(cli, "upload_video", interrupt)
    with pytest.raises(KeyboardInterrupt):
        app.upload(replies=(MINE,))
    assert app.clips[0].state == "uploading"


def test_posted_is_saved_before_checking_outcome(app, monkeypatch):
    app.seed("ready")
    seen = []

    def check(*a, **k):
        seen.append((app.clips[0].state, app.clips[0].url))
        return Outcome("accepted", "public", None)
    monkeypatch.setattr(cli, "check_outcome", check)
    app.upload(replies=(MINE, START, DONE))
    assert seen == [("posted", SHORT)]


def test_rejected_video_becomes_held(app, capsys):
    app.seed("ready")
    rejected = status(state="rejected", rejectionReason="duplicate")
    assert app.upload(replies=(MINE, START, DONE, rejected)) == 1
    assert (app.clips[0].state, app.clips[0].reason) == ("held", "YouTube rejected it: duplicate")
    assert "live" not in capsys.readouterr().out


def test_unexpected_private_is_reported(app, capsys):
    app.seed("ready")
    assert app.upload(replies=(MINE, START, DONE, status("private"))) == 0
    out = capsys.readouterr().out
    assert "warning" in out and "private" in out
    assert "live" not in out


@pytest.mark.parametrize("outcome,words", [
    (Outcome("processing", "public", None), "still processing"),
    (Outcome("unknown", None, None), "could not confirm")])
def test_unfinished_outcomes_are_not_called_live(app, monkeypatch, capsys, outcome, words):
    app.seed("ready")
    monkeypatch.setattr(cli, "check_outcome", lambda *a, **k: outcome)
    assert app.upload(replies=(MINE, START, DONE)) == 0
    out = capsys.readouterr().out
    assert words in out and SHORT in out
    assert "live" not in out


def test_resolve_live(app):
    app.seed("uploading")
    assert app("resolve", "--source", URL, "--clip", 1, "--live", "https://youtu.be/aaaaaaaaaaa") == 0
    clip = app.clips[0]
    assert (clip.state, clip.video_id, clip.url) == ("posted", "aaaaaaaaaaa", "https://www.youtube.com/shorts/aaaaaaaaaaa")


def test_resolve_not_live(app):
    app.seed("uploading")
    assert app("resolve", "--source", URL, "--clip", 1, "--not-live") == 0
    assert app.clips[0].state == "ready"


@pytest.mark.parametrize("state", ["ready", "posted", "held"])
def test_resolve_only_settles_uploading_clips(app, state):
    app.seed(state)
    assert app("resolve", "--source", URL, "--clip", 1, "--not-live") == 1
    assert app.clips[0].state == state


def test_resolve_live_needs_a_youtube_link(app):
    app.seed("uploading")
    assert app("resolve", "--source", URL, "--clip", 1, "--live", "https://example.com/x") == 1
    assert app.clips[0].state == "uploading"


def test_hold_records_reason_and_show_prints_it(app, capsys):
    assert app("hold", app.write(clip=None, description=None, reason="could not verify a name")) == 0
    assert app.clips[0].state == "held"
    capsys.readouterr()
    assert app("show", "--source", URL) == 0
    out = capsys.readouterr().out
    assert "held" in out and "could not verify a name" in out


def test_show_without_a_record(app, capsys):
    assert app("show", "--source", URL) == 0
    assert "no record yet" in capsys.readouterr().out


def test_sign_in_prints_the_channel_and_passes_the_switch(app, monkeypatch, capsys):
    seen = []

    def fake(secrets, local, *, change_channel):
        seen.append((secrets, local, change_channel))
        return Channel("UC1", "My Channel")
    monkeypatch.setattr(cli, "sign_in", fake)
    assert app("sign-in") == 0
    assert app("sign-in", "--change-channel") == 0
    assert seen == [(app.root / "client_secrets.json", app.root / ".local", c) for c in (False, True)]
    assert "My Channel" in capsys.readouterr().out


def test_ready_clip_whose_file_is_gone_is_held_so_it_can_be_replaced(app):
    app("add", app.write())
    (app.root / app.clips[0].file).unlink()
    assert app.upload() == 1
    assert app.http.request_sequence == []
    assert app.clips[0].state == "held"
    assert app("add", app.write()) == 0


def test_no_other_command_can_touch_a_video_while_it_uploads(app, monkeypatch, capsys):
    app.seed("ready")
    app.seed("ready", start=50.0, end=60.0)
    request = app.write(start=70, end=80)
    held = app.root / "held.json"
    held.write_text(json.dumps({"source": URL, "start": 90, "end": 95, "title": "T", "reason": "R"}))
    results = []

    def busy(*a, **k):
        same_video = "https://youtu.be/dQw4w9WgXcQ"
        for command in (["upload", "--source", same_video, "--clip", 1], ["upload", "--source", URL, "--clip", 2],
                        ["resolve", "--source", URL, "--clip", 1, "--not-live"], ["add", request], ["hold", held],
                        ["hold", "--source", URL, "--clip", 2, "--reason", "R"]):
            results.append(cli.main([str(c) for c in command], root=app.root, connect=None))
        return "abc"
    monkeypatch.setattr(cli, "upload_video", busy)
    assert app.upload(replies=(MINE, status())) == 0
    assert results == [1] * 6
    assert capsys.readouterr().err.count("another yt-shorts command") == 6
    assert [c.state for c in app.clips] == ["posted", "ready"]


def test_the_video_is_free_again_after_a_failed_command(app, monkeypatch):
    app.seed("ready")
    assert app.upload(replies=(OTHER,)) == 1
    assert app.upload() == 0


def test_a_ready_clip_can_be_held_and_then_replaced(app):
    app("add", app.write())
    assert app("hold", "--source", URL, "--clip", 1, "--reason", "wrong name in caption") == 0
    assert (app.clips[0].state, app.clips[0].reason) == ("held", "wrong name in caption")
    assert app.upload() == 1
    assert app("add", app.write(title="Better")) == 0


@pytest.mark.parametrize("state", ["uploading", "posted", "held"])
def test_only_ready_clips_can_be_held(app, state):
    app.seed(state)
    assert app("hold", "--source", URL, "--clip", 1, "--reason", "R") == 1
    assert app.clips[0].state == state


def test_holding_a_moment_that_is_already_ready_points_to_that_clip(app, capsys):
    app.seed("ready")
    assert app("hold", app.write(clip=None, reason="bad caption")) == 1
    assert "--clip 1" in capsys.readouterr().err
    assert [c.state for c in app.clips] == ["ready"]


@pytest.mark.parametrize("args", [
    [], ["--source", URL], ["--source", URL, "--clip", "1"], ["x.json", "--source", URL, "--clip", "1", "--reason", "R"]])
def test_hold_needs_a_file_or_a_full_clip_reference(app, args, capsys):
    assert app("hold", *args) == 1
    assert "hold FILE" in capsys.readouterr().err


@pytest.mark.parametrize("extra,outcome,shown", [
    ([], Outcome("accepted", "public", None), "posted, public "),
    (["--private"], Outcome("accepted", "private", None), "posted, private "),
    ([], Outcome("accepted", "private", None), "posted, private "),
    ([], Outcome("processing", "public", None), "posted, public, still processing when last checked"),
    ([], Outcome("unknown", None, None), "posted, not confirmed")])
def test_show_remembers_what_youtube_said(app, monkeypatch, capsys, extra, outcome, shown):
    app.seed("ready")
    monkeypatch.setattr(cli, "check_outcome", lambda *a, **k: outcome)
    app.upload(*extra, replies=(MINE, START, DONE))
    capsys.readouterr()
    app("show", "--source", URL)
    assert shown in capsys.readouterr().out
