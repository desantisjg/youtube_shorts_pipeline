"""Saving the last figures, refreshing them safely, and serving them to this computer only."""
import http.client
import json
import os
import signal
import subprocess
import sys
import threading
import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest
from dashboard_fakes import (CHANNEL, NOW, OFFLINE, REQUESTS, FakeYouTube, fake, only_this_computer, root, write_token)

from yt_shorts import cli
from yt_shorts.dashboard import server
from yt_shorts.dashboard.figures import present
from yt_shorts.dashboard.server import Dashboard, load, save

PROJECT = Path(__file__).parents[1]


@pytest.fixture
def local(root):
    return root / ".local"


@pytest.fixture
def dashboard(local, fake):
    return Dashboard(local, clock=lambda: NOW)


# Saved figures

def test_figures_are_saved_privately_and_load_back_the_same(local):
    save(local, CHANNEL)
    assert (local / "dashboard.json").stat().st_mode & 0o777 == 0o600
    assert load(local) == CHANNEL
    assert present(load(local), NOW) == present(CHANNEL, NOW)


@pytest.mark.parametrize("damage", [
    lambda saved: "", lambda saved: "{", lambda saved: "[]", lambda saved: "null", lambda saved: "{}",
    lambda saved: json.dumps(saved | {"videos": [{"id": "only"}]}),
    lambda saved: json.dumps(saved | {"extra": 1}),
    lambda saved: json.dumps(saved | {"started": "once upon a time"}),
    lambda saved: json.dumps(saved | {"days": [saved["days"][0] | {"views": "many"}]}),
])
def test_damaged_figures_are_ignored(local, dashboard, damage):
    save(local, CHANNEL)
    path = local / "dashboard.json"
    path.write_text(damage(json.loads(path.read_text())))
    assert load(local) is None
    assert dashboard.state() == {"figures": None, "problem": None}


def test_figures_of_another_channel_are_ignored(local, dashboard):
    save(local, replace(CHANNEL, channel_id="UCother"))
    assert load(local) is None
    assert dashboard.state()["figures"] is None


# Refreshing

def test_a_refresh_saves_and_shows_the_new_figures(local, dashboard, fake):
    save(local, replace(CHANNEL, subscribers=1))
    assert dashboard.refresh() == {"figures": present(CHANNEL, NOW), "problem": None}
    assert load(local).subscribers == 263


@pytest.mark.parametrize("request_name", REQUESTS)
def test_a_failure_at_any_request_keeps_the_saved_figures(local, dashboard, fake, request_name):
    save(local, CHANNEL)
    before = (local / "dashboard.json").read_bytes()
    fake.answers = replace(CHANNEL, subscribers=999)
    fake.problems[request_name] = OFFLINE
    state = dashboard.refresh()
    assert (local / "dashboard.json").read_bytes() == before
    assert state["figures"] == present(CHANNEL, NOW)
    assert state["problem"] == ("YouTube couldn’t be reached. Check the internet connection, then refresh. "
                                "Still showing the figures updated today at 11:52.")


def test_a_failure_with_nothing_saved_only_gives_the_reason(dashboard, fake):
    fake.problems["channel"] = OFFLINE
    assert dashboard.refresh() == {"figures": None, "problem": "YouTube couldn’t be reached. Check the internet "
                                                               "connection, then refresh."}


def test_two_refreshes_at_once_lead_to_one_set_of_requests(dashboard, fake):
    asking, answer = threading.Event(), threading.Event()

    def wait():
        asking.set()
        assert answer.wait(5)
    fake.before_answering = wait
    results = []
    first = threading.Thread(target=lambda: results.append(dashboard.refresh()))
    second = threading.Thread(target=lambda: results.append(dashboard.refresh()))
    first.start()
    assert asking.wait(5)
    second.start()
    second.join(.2)
    assert second.is_alive()  # waiting for the first one's answer
    answer.set()
    first.join(5), second.join(5)
    assert fake.names() == list(REQUESTS)
    assert results == [{"figures": present(CHANNEL, NOW), "problem": None}] * 2
    dashboard.refresh()
    assert len(fake.names()) == 10  # a later one asks again


def test_a_crash_during_a_refresh_does_not_block_the_next_one(dashboard, fake, monkeypatch):
    monkeypatch.setattr(server.youtube, "fetch", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        dashboard.refresh()
    monkeypatch.undo()
    fake.install(monkeypatch)
    assert dashboard.refresh()["problem"] is None


# Serving

@pytest.fixture
def ask(dashboard, local):
    save(local, CHANNEL)
    running = server.Server(dashboard)
    thread = threading.Thread(target=running.serve_forever, args=(.01,), daemon=True)  # stops quickly
    thread.start()

    def do(method, path, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", running.server_port, timeout=5)
        connection.request(method, path, headers={k.replace("_", "-"): v.format(port=running.server_port)
                                                  for k, v in headers.items()})
        response = connection.getresponse()
        response.text = response.read()
        connection.close()
        return response
    do.server = running
    yield do
    running.shutdown()
    running.server_close()


def test_listens_only_on_this_computer(ask):
    assert ask.server.server_address[0] == "127.0.0.1"


def test_serves_the_page_and_the_figures(ask, fake):
    assert ask("GET", "/").getheader("Content-Type") == "text/html; charset=utf-8"
    assert ask("GET", "/figtree.woff2").status == 200
    figures = ask("GET", "/figures")
    assert json.loads(figures.text) == {"figures": json.loads(json.dumps(present(CHANNEL, NOW))), "problem": None}
    assert figures.getheader("Cache-Control") == "no-store"
    assert fake.asked == []  # only a refresh asks YouTube
    assert json.loads(ask("POST", "/refresh", Origin="http://127.0.0.1:{port}").text)["problem"] is None
    assert fake.names() == list(REQUESTS)


@pytest.mark.parametrize("headers", [
    {"Host": "evil.example"},                      # another name made to point at this computer
    {"Host": "evil.example:{port}"},
    {"Host": "127.0.0.1:1"},
    {"Origin": "https://evil.example"},
    {"Origin": "http://127.0.0.1:1"},              # another program on this computer
    {"Origin": "null"},
    {"Sec_Fetch_Site": "cross-site"},
    {"Sec_Fetch_Site": "same-site"},
])
@pytest.mark.parametrize("method,path", [("GET", "/figures"), ("POST", "/refresh"), ("GET", "/")])
def test_refuses_requests_from_other_websites_or_for_another_name(ask, fake, method, path, headers):
    refused = ask(method, path, **headers)
    assert refused.status == 403
    assert b"Sample" not in refused.text
    assert fake.asked == []


@pytest.mark.parametrize("headers", [{}, {"Host": "localhost:{port}"}, {"Sec_Fetch_Site": "none"},
                                     {"Sec_Fetch_Site": "same-origin"}])
def test_accepts_its_own_page(ask, headers):
    assert ask("GET", "/figures", **headers).status == 200


@pytest.mark.parametrize("path", [
    "/.local/dashboard.json", "/dashboard.json", "/../.local/dashboard-token.json", "/%2e%2e/.local/dashboard-token.json",
    "/page/index.html", "/index.html/..", "/../server.py", "/client_secrets.json", "//etc/passwd", "/refresh"])
def test_serves_nothing_but_its_listed_files(ask, path):
    assert ask("GET", path).status == 404


def test_only_a_deliberate_request_refreshes(ask, fake):
    assert ask("POST", "/figures").status == 404
    assert ask("GET", "/refresh").status == 404
    assert fake.asked == []


def test_the_page_may_not_load_anything_from_elsewhere(ask):
    policy = ask("GET", "/").getheader("Content-Security-Policy")
    assert "default-src 'none'" in policy and "http" not in policy and "unsafe" not in policy


@pytest.mark.parametrize("name", ["dashboard.json", "dashboard-token.json", "dashboard.json.part", "real-read/4-days.json"])
def test_git_ignores_the_saved_figures_and_the_sign_in(name):
    assert subprocess.run(["git", "check-ignore", "-q", f".local/{name}"], cwd=PROJECT).returncode == 0


# The command, up to the point where it would open a browser

@pytest.fixture
def opened(monkeypatch):
    seen = []
    monkeypatch.setattr(server.webbrowser, "open", seen.append)
    return seen


def test_without_an_upload_channel_the_command_says_what_to_do_first(root, opened, capsys):
    (root / ".local/channel.json").unlink()
    assert cli.main(["dashboard"], root=root) == 1
    assert "run `uv run yt-shorts sign-in` first" in capsys.readouterr().err
    assert opened == []


def test_the_command_opens_the_dashboard_and_ctrl_c_stops_it(root, tmp_path):
    """A separate process, as the user runs it. No page is loaded, so nothing asks YouTube for anything."""
    browser = tmp_path / "browser"
    browser.write_text(f'#!/bin/sh\necho "$1" > "{tmp_path}/opened"\n')
    browser.chmod(0o755)
    command = "import sys, pathlib; from yt_shorts.cli import main; sys.exit(main(['dashboard'], root=pathlib.Path(sys.argv[1])))"
    process = subprocess.Popen([sys.executable, "-c", command, str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, env=os.environ | {"BROWSER": str(browser)},
                               # Tests started in the background are deaf to Ctrl+C, and would pass that on.
                               preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    try:
        url = process.stdout.readline().split()[-1]
        assert url.startswith("http://127.0.0.1:")
        assert json.loads(urllib.request.urlopen(f"{url}figures", timeout=10).read()) == {"figures": None, "problem": None}
        assert (tmp_path / "opened").read_text().strip() == url
        process.send_signal(signal.SIGINT)
        out, err = process.communicate(timeout=10)
    finally:
        process.kill()
    assert (process.returncode, err) == (0, "")
    assert "stopped" in out


def test_closing_the_page_during_a_refresh_leaves_the_terminal_alone(ask, capsys):
    try:
        raise BrokenPipeError
    except BrokenPipeError:
        ask.server.handle_error(None, ("127.0.0.1", 1))
    assert capsys.readouterr().err == ""
    try:
        raise ZeroDivisionError
    except ZeroDivisionError:  # anything else is a fault worth seeing
        ask.server.handle_error(None, ("127.0.0.1", 1))
    assert "ZeroDivisionError" in capsys.readouterr().err
