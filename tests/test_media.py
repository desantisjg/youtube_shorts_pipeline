import io
import urllib.error

import pytest

from yt_shorts import ShortsError
from yt_shorts.media import check_text, check_video, fetch_clip


def test_good_text_passes():
    check_text("x" * 100, "y" * 5000)


@pytest.mark.parametrize("title,description", [
    ("", "ok"), ("   ", "ok"), ("x" * 101, "ok"), ("a < b", "ok"), ("ok", "y" * 5001), ("ok", "a > b")])
def test_bad_text_is_refused(title, description):
    with pytest.raises(ShortsError):
        check_text(title, description)


def test_vertical_short_video_passes(make_video):
    check_video(make_video(seconds=59))


@pytest.mark.parametrize("kw,word", [
    ({"w": 160, "h": 90}, "vertical"), ({"w": 90, "h": 90}, "vertical"), ({"seconds": 60}, "60 seconds")])
def test_bad_video_is_refused(make_video, kw, word):
    with pytest.raises(ShortsError, match=word):
        check_video(make_video(**kw))


def test_web_page_instead_of_video_is_refused(tmp_path):
    page = tmp_path / "clip.mp4"
    page.write_text("<html>expired</html>")
    with pytest.raises(ShortsError, match="not a readable video"):
        check_video(page)


def test_link_is_downloaded(tmp_path):
    out = fetch_clip("https://cdn.example/a.mp4", tmp_path / "clips/a.mp4",
                     opener=lambda *a, **k: io.BytesIO(b"data"))
    assert out == tmp_path / "clips/a.mp4"
    assert out.read_bytes() == b"data"


def test_local_file_is_copied_and_original_kept(make_video, tmp_path):
    src = make_video()
    out = fetch_clip(str(src), tmp_path / "clips/a.mp4")
    assert out.read_bytes() == src.read_bytes()
    assert src.exists()


@pytest.mark.parametrize("clip", ["http://cdn.example/a.mp4", "ftp://x/a.mp4", "/no/such/file.mp4", ""])
def test_unusable_clip_is_refused(clip, tmp_path):
    with pytest.raises(ShortsError):
        fetch_clip(clip, tmp_path / "a.mp4")


def test_failed_download_leaves_nothing_behind(tmp_path):
    def fail(*a, **k):
        raise urllib.error.URLError("gone")
    with pytest.raises(ShortsError):
        fetch_clip("https://cdn.example/a.mp4", tmp_path / "a.mp4", opener=fail)
    assert list(tmp_path.iterdir()) == []


def test_download_cut_off_midway_leaves_nothing_behind(tmp_path):
    class CutOff(io.BytesIO):
        def read(self, *a):
            raise ConnectionResetError("dropped")
    with pytest.raises(ShortsError):
        fetch_clip("https://cdn.example/a.mp4", tmp_path / "a.mp4", opener=lambda *a, **k: CutOff())
    assert list(tmp_path.iterdir()) == []


def test_download_shorter_than_promised_is_refused(tmp_path):
    class Short(io.BytesIO):
        headers = {"Content-Length": "10"}
    with pytest.raises(ShortsError, match="incomplete"):
        fetch_clip("https://cdn.example/a.mp4", tmp_path / "a.mp4", opener=lambda *a, **k: Short(b"data"))
    assert list(tmp_path.iterdir()) == []
