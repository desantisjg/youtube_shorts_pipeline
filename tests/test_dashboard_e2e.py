"""The real command, server and page in a real browser. Only YouTube is replaced, at the network level."""
import json
import queue
import threading
import urllib.request
import webbrowser
from dataclasses import replace
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from dashboard_fakes import (API_OFF, CHANNEL, NOW, OFFLINE, FakeYouTube, fake, only_this_computer, refusal, root,
                             spread, write_token)
from playwright.sync_api import expect

from yt_shorts import cli
from yt_shorts.dashboard import server
from yt_shorts.dashboard.figures import Video, Watched, present
from yt_shorts.dashboard.server import save


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return browser_context_args | {"viewport": {"width": 1280, "height": 680}}


@pytest.fixture
def clock(monkeypatch):
    times = {"now": NOW}
    monkeypatch.setattr(server, "now", lambda: times["now"])
    return times


@pytest.fixture
def command(root, fake, clock, monkeypatch):
    """Runs `yt-shorts dashboard` and gives the address it opened. The test plays the part of Ctrl+C."""
    opened, running, threads = queue.Queue(), [], []

    class Server(server.Server):
        def __init__(self, *a):
            super().__init__(*a)
            running.append(self)

        def serve_forever(self):
            super().serve_forever(.01)
    monkeypatch.setattr(server, "Server", Server)
    monkeypatch.setattr(webbrowser, "open", opened.put)

    def start(*options):
        codes = []
        threads.append(threading.Thread(target=lambda: codes.append(cli.main(["dashboard", *options], root=root))))
        threads[-1].start()
        return opened.get(timeout=10)
    yield start
    for s in running:
        s.shutdown()
    for t in threads:
        t.join(5)
        assert not t.is_alive()


@pytest.fixture
def visit(command, page):
    """Opens the dashboard and waits for its first refresh. Fails on a page error, or if the page leaves this computer."""
    errors, elsewhere = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: elsewhere.append(r.url)
            if urlsplit(r.url).hostname != "127.0.0.1" and not r.url.startswith("data:") else None)

    def go(*options):
        url = command(*options)
        with page.expect_response("**/refresh"):
            page.goto(url)
        expect(page.locator(".refresh")).to_have_text("Refresh")
        return page
    yield go
    assert errors == []
    assert elsewhere == []


def column(page, name):
    return page.locator(f"#shorts tbody .{name}").all_inner_texts()


def refresh(page):
    with page.expect_response("**/refresh"):
        page.locator(".refresh").click()


# Opening it

def test_the_command_opens_the_page_with_the_channels_figures(visit):
    page = visit()
    expect(page).to_have_title("Sample channel: dashboard")
    expect(page.locator("h1")).to_have_text("Sample channel")
    expect(page.locator("#headline")).to_have_text("Views rose 9% in the week to 27 Dec")
    assert page.locator("#facts p").all_inner_texts() == [
        "1,607 views, compared with 1,479 the week before", "Engaged views rose 10%, from 927 to 1,024",
        "8 subscribers gained, 1 lost, compared with 11 and 1"]
    totals = dict(zip(page.locator("#totals dt").all_text_contents(), page.locator("#totals dd").all_text_contents()))
    assert totals == {"Views": "33,454", "Likes": "1,592", "Comments": "114", "Subscribers": "263",
                      "Average views per short": "2,390", "Engaged views to 28 Dec": "21,807", "Watch time to 28 Dec": "146 h"}
    assert len(column(page, "title")) == 14
    link = page.get_by_role("link", name="The knife trick that saves onions")
    assert link.get_attribute("href") == "https://www.youtube.com/shorts/sample-0010"
    expect(page.locator("#message")).to_be_hidden()


def test_without_a_sign_in_it_prints_the_command_to_run_and_opens_nothing(root, fake, monkeypatch, capsys):
    (root / ".local/dashboard-token.json").unlink()
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    assert cli.main(["dashboard"], root=root) == 1
    assert "run `uv run yt-shorts dashboard --sign-in`" in capsys.readouterr().err
    assert opened == [] and fake.asked == []


def test_signing_in_then_opens_the_dashboard(visit, root, fake, monkeypatch):
    (root / ".local/dashboard-token.json").unlink()

    class Consent:
        """The user agreeing on Google's page, which then sends the browser back to this computer."""
        def open(self, url, **kw):
            asked = parse_qs(urlsplit(url).query)
            assert "upload" not in asked["scope"][0]
            address = asked["redirect_uri"][0].replace("localhost", "127.0.0.1")  # skips a slow try over IPv6
            back = f"{address}?code=agreed&state={asked['state'][0]}"
            threading.Thread(target=lambda: urllib.request.urlopen(back).read()).start()
    monkeypatch.setattr(webbrowser, "get", lambda browser=None: Consent())
    page = visit("--sign-in")
    expect(page.locator("#headline")).to_have_text("Views rose 9% in the week to 27 Dec")
    assert json.loads((root / ".local/dashboard-token.json").read_text())["token"] == "new"
    assert (root / ".local/token.json").read_text() == "upload sign-in"


def test_both_answers_show_without_scrolling_at_1280_by_680(visit):
    page = visit()
    parts = [page.locator("#headline"), page.locator("#chart svg"), page.locator("#sofar"),
             *page.locator("#shorts tbody tr").all()[:5]]
    for part in parts:
        box = part.bounding_box()
        assert box["y"] >= 0 and box["y"] + box["height"] <= 680 and box["x"] + box["width"] <= 1280
    assert page.evaluate("scrollY") == 0


# Growth

def test_monthly_and_back_to_weekly(visit):
    page = visit()
    weekly = page.locator("#chart polyline").first.get_attribute("points")
    page.get_by_role("button", name="Monthly").click()
    expect(page.locator("#headline")).to_have_text("Views rose 48% in November")
    expect(page.locator("#facts")).to_contain_text("44 subscribers gained, 5 lost, compared with 37 and 7")
    expect(page.locator("#note")).to_contain_text("16 Nov")
    expect(page.locator("#sofar")).to_contain_text("December so far: 5,523 views, 3,424 engaged views.")
    expect(page.locator("#chart .value")).to_have_text(["6,129", "3,878"])
    expect(page.get_by_role("button", name="Monthly")).to_have_attribute("aria-pressed", "true")
    assert page.locator("#chart polyline").first.get_attribute("points") != weekly
    page.get_by_role("button", name="Weekly").click()
    expect(page.locator("#headline")).to_have_text("Views rose 9% in the week to 27 Dec")
    expect(page.locator("#note")).to_be_hidden()
    assert page.locator("#chart polyline").first.get_attribute("points") == weekly


def test_pointing_at_a_week_shows_its_dates_and_numbers(visit):
    page = visit()
    page.get_by_role("button", name="9 to 15 Nov").hover()
    assert page.locator(".tip").inner_text().split() == "9 to 15 Nov 1,657 views 1,084 engaged views".split()
    page.locator("h1").hover()
    expect(page.locator(".tip")).to_be_hidden()
    table = page.get_by_role("table", name="Views and engaged views by week")
    expect(table.locator("tr")).to_have_count(13)
    expect(table.locator("tr").last).to_have_text("21 to 27 Dec1,6071,024")


# The table

def test_the_table_opens_by_views_and_sorts_by_each_column_both_ways(visit):
    page = visit()
    shorts = present(CHANNEL, NOW)["shorts"]
    expect(page.locator("#shorts th.views")).to_have_attribute("aria-sort", "descending")

    def titles(key, down):
        there = sorted((s for s in shorts if s[key] is not None), key=lambda s: s[key], reverse=down)
        return [s["title"] for s in there + [s for s in shorts if s[key] is None]]
    assert column(page, "title") == titles("views", True)
    for name, key, first_down in [("Published", "date", True), ("Likes", "likes", True), ("Comments", None, True),
                                  ("Watch time", "watch", True), ("Views", "views", True), ("Short", "title", False)]:
        for down in (first_down, not first_down):
            page.locator("#shorts thead").get_by_role("button", name=name, exact=True).click()
            expect(page.locator("#shorts th[aria-sort]")).to_have_text(name)
            expect(page.locator("#shorts th[aria-sort]")).to_have_attribute("aria-sort", "descending" if down else "ascending")
            if key:
                assert column(page, "title") == titles(key, down)
            else:  # several shorts have the same number of comments, so only the numbers have one right order
                numbers = [int(c) for c in column(page, "comments")[:-1]]
                assert numbers == sorted(numbers, reverse=down) and len(numbers) == 13
                assert column(page, "comments")[-1].startswith("–")
            if key == "watch":
                assert column(page, "watch")[-1] == "Not yet"


def test_missing_counts_say_what_is_missing(visit, fake):
    fake.answers = replace(CHANNEL, videos=[Video("a", "Hidden", "2026-06-01T17:00:00Z", "public", 5, None, None)], subscribers=None)
    page = visit()
    expect(page.locator("#shorts td.likes [aria-hidden]")).to_have_attribute("title", "Likes are hidden")
    expect(page.locator("#shorts td.comments .sr")).to_have_text("Comments are off")
    expect(page.locator("#totals div").nth(3)).to_have_text("Subscribers–")


def test_dates_and_explanations(visit):
    page = visit()
    expect(page.locator("#updated")).to_have_text("Updated today at 11:52")
    expect(page.locator("#sofar")).to_have_text("28 Dec so far: 202 views, 130 engaged views. YouTube is two to three days behind.")
    expect(page.locator("#left-out")).to_have_text("Watch time runs to 28 Dec. 1 private video is left out.")
    about = page.locator("details")
    expect(about.locator("dl")).to_be_hidden()
    about.locator("summary").click()
    expect(about.locator("dl")).to_be_visible()
    assert about.locator("dt").all_inner_texts() == ["Views", "Engaged views", "How current they are", "Subscribers",
                                                    "Why the weeks don’t add up to the total"]


# Refreshing, and when something is wrong

def test_refresh_shows_new_figures_and_cannot_be_pressed_twice(visit, fake, clock):
    page = visit()
    asked, answer = len(fake.asked), threading.Event()
    fake.before_answering = lambda: answer.wait(5)
    fake.answers = replace(CHANNEL, subscribers=264)
    clock["now"] = NOW + timedelta(minutes=5)
    sent = []
    page.on("request", lambda request: sent.append(request.url))
    button = page.locator(".refresh")
    button.click()
    expect(button).to_have_text("Refreshing")
    expect(button).to_have_attribute("aria-disabled", "true")
    expect(page.locator("#headline")).to_be_visible()  # the saved figures stay on screen
    button.click(force=True)
    button.press("Enter")
    answer.set()
    expect(button).to_have_text("Refresh")
    expect(page.locator("#updated")).to_have_text("Updated today at 11:57")
    expect(page.locator("#totals div").nth(3)).to_have_text("Subscribers264")
    assert len(sent) == 1  # the page asked once, though the server would have merged a second
    assert len(fake.asked) == asked + 5


def test_a_failed_refresh_keeps_the_old_figures_with_their_date_and_the_reason(visit, fake, clock):
    page = visit()
    fake.problems["days"] = OFFLINE
    clock["now"] = NOW + timedelta(days=1)
    refresh(page)
    expect(page.locator("#message")).to_have_text(
        "YouTube couldn’t be reached. Check the internet connection, then refresh. "
        "Still showing the figures updated yesterday at 11:52.")
    expect(page.locator("#message svg")).to_be_visible()
    expect(page.locator("#updated")).to_have_text("Updated yesterday at 11:52")
    expect(page.locator("#headline")).to_have_text("Views rose 9% in the week to 27 Dec")
    fake.problems.clear()
    refresh(page)
    expect(page.locator("#message")).to_be_hidden()
    expect(page.locator("#updated")).to_have_text("Updated today at 11:52")


def test_first_opening_says_it_is_waiting(command, page, fake):
    answer = threading.Event()
    fake.before_answering = lambda: answer.wait(5)
    page.goto(command())
    expect(page.locator("#message")).to_have_text("Getting your figures from YouTube")
    expect(page.locator(".refresh")).to_have_text("Refreshing")
    answer.set()
    expect(page.locator("#headline")).to_be_visible()
    expect(page.locator("#message")).to_be_hidden()


def test_saved_figures_show_before_youtube_answers(command, page, fake, root, clock):
    save(root / ".local", CHANNEL)
    clock["now"] = NOW + timedelta(days=1)
    answer = threading.Event()
    fake.before_answering = lambda: answer.wait(5)
    page.goto(command())
    expect(page.locator("#updated")).to_have_text("Updated yesterday at 11:52")
    expect(page.locator(".refresh")).to_have_text("Refreshing")
    answer.set()
    expect(page.locator("#updated")).to_have_text("Updated today at 11:52")


def test_first_opening_while_offline_says_why_there_is_nothing_to_show(visit, fake):
    fake.problems["channel"] = OFFLINE
    page = visit()
    expect(page.locator("#message")).to_have_text("YouTube couldn’t be reached. Check the internet connection, then refresh.")
    expect(page.locator("section:visible")).to_have_count(0)


def test_expired_sign_in_gives_the_command(visit, fake, root):
    page = visit()
    write_token(root / ".local", expiry="2020-01-01T00:00:00Z")
    fake.sign_in_refused = True
    refresh(page)
    expect(page.locator("#message")).to_contain_text("sign-in has expired")
    expect(page.locator("#message code")).to_have_text("uv run yt-shorts dashboard --sign-in")
    expect(page.locator("#headline")).to_be_visible()


def test_api_not_enabled_says_where_to_enable_it(visit, fake):
    fake.problems["days"] = API_OFF
    page = visit()
    expect(page.locator("#message")).to_contain_text("The YouTube Analytics API isn’t enabled. Enable it in Google Cloud")


def test_wrong_channel_shows_nothing_from_it(visit, fake):
    fake.answers = replace(CHANNEL, channel_id="UCother", channel_title="Somebody else")
    page = visit()
    expect(page.locator("#message")).to_contain_text("The dashboard only shows Sample channel")
    expect(page.locator("#message code")).to_have_text("uv run yt-shorts dashboard --sign-in")
    expect(page.locator("section:visible")).to_have_count(0)
    assert "Somebody else" not in page.content()


def test_a_stopped_dashboard_says_how_to_start_it_again(command, page):
    with page.expect_response("**/refresh"):
        page.goto(command())
    expect(page.locator(".refresh")).to_have_text("Refresh")
    page.route("**/refresh", lambda route: route.abort())
    page.locator(".refresh").click()
    expect(page.locator("#message code")).to_have_text("uv run yt-shorts dashboard")
    expect(page.locator("#headline")).to_be_visible()


# Very little to show

WEEK = ("2026-12-21", "2026-12-27")


@pytest.mark.parametrize("days,began,headline,values,scale", [
    (spread(*WEEK, 1607, 1024), "2026-12-21", "1,607 views in the week to 27 Dec", ["1,607", "1,024"], "2,000"),
    (spread("2026-10-05", "2026-12-27", 0, 0), "2025-11-20", "No views in the week to 27 Dec", ["0", "0"], "1"),
    (spread("2026-12-14", "2026-12-27", 1, 0) , "2025-11-20", "Views fell 100% in the week to 27 Dec", ["0", "0"], "1"),
    (spread("2026-12-14", "2026-12-20") + spread(*WEEK, 2, 1), "2025-11-20", "Views rose from zero in the week to 27 Dec", ["2", "1"], "2"),
    (spread(*WEEK, 1, 1), "2026-12-21", "1 view in the week to 27 Dec", ["1", "1"], "1"),
])
def test_very_little_data_still_draws_a_sound_chart(visit, fake, days, began, headline, values, scale):
    fake.answers = replace(CHANNEL, days=days, started=f"{began}T18:00:00Z")
    page = visit()
    expect(page.locator("#headline")).to_have_text(headline)
    expect(page.locator("#chart .value")).to_have_text(values)
    drawing = page.locator("#chart svg").evaluate("el => el.outerHTML")
    assert "NaN" not in drawing and "Infinity" not in drawing and "undefined" not in drawing
    assert f">{scale}</text>" in drawing and ".5</text>" not in drawing  # the scale counts whole views
    frame = page.locator("#chart").bounding_box()
    for mark in page.locator("#chart circle, #chart button, #chart .value").all():
        box = mark.bounding_box()
        assert frame["x"] <= box["x"] and box["x"] + box["width"] <= frame["x"] + frame["width"]
        assert frame["y"] <= box["y"] and box["y"] + box["height"] <= frame["y"] + frame["height"]
    # The line for 16 November needs a week before it to stand beside.
    assert page.locator("#chart .mark").count() == (0 if began == WEEK[0] else 1)


def test_a_channel_too_new_to_have_any_history(visit, fake):
    fake.answers = replace(CHANNEL, started="2026-12-29T20:00:00.75Z", days=spread("2025-11-01", "2026-12-28"), watched={},
                           videos=[Video("a", "Just out", "2026-12-30T15:00:00Z", "public", 4, 0, 0)])
    page = visit()
    expect(page.locator("#headline")).to_have_text("No complete week to show yet")
    expect(page.locator("#note")).to_contain_text("The first one ends on 3 Jan.")
    expect(page.locator("#chart")).to_be_hidden()
    expect(page.locator("#totals div").last).to_have_text("Watch timeNot yet")
    assert column(page, "watch") == ["Not yet"]
    page.get_by_role("button", name="Monthly").click()
    expect(page.locator("#headline")).to_have_text("No complete month to show yet")


def test_no_videos(visit, fake):
    fake.answers = replace(CHANNEL, videos=[], watched={}, days=[], started="2026-12-29T20:00:00Z")
    page = visit()
    expect(page.locator("#none")).to_have_text("There are no shorts to show yet.")
    expect(page.locator("#shorts")).to_be_hidden()
    expect(page.locator("#left-out")).to_be_hidden()
    expect(page.locator("#totals dd").first).to_have_text("0")


# Safety, keyboard and small windows

def test_a_title_containing_code_is_shown_as_text(visit, fake):
    title = "<img src=x onerror=\"document.title='run'\"><script>document.title='run'</script> `code` & more"
    fake.answers = replace(CHANNEL, channel_title=title, videos=[Video("a", title, "2026-06-01T17:00:00Z", "public", 5, 1, 1)])
    page = visit()
    expect(page.locator("#shorts a")).to_have_text(title)
    expect(page.locator("h1")).to_have_text(title)
    expect(page).to_have_title(f"{title}: dashboard")
    assert page.locator("main img, main script").count() == 0


def test_the_font_comes_from_this_computer(visit):
    page = visit()  # every test that uses `visit` also checks that nothing else was asked for elsewhere
    assert page.evaluate("document.fonts.ready.then(() => [...document.fonts].map(f => `${f.family} ${f.status}`))") \
        in (["Figtree loaded"], ['"Figtree" loaded'])


def test_everything_works_with_only_the_keyboard(visit, fake):
    page = visit()
    keys = page.keyboard

    def focused():
        return page.evaluate("document.activeElement.getAttribute('aria-label') || document.activeElement.textContent")
    keys.press("Tab")
    assert focused() == "Refresh"
    with page.expect_response("**/refresh"):
        keys.press("Enter")
    expect(page.locator(".refresh")).to_have_text("Refresh")
    assert focused() == "Refresh"
    keys.press("Tab"), keys.press("Tab")
    assert focused() == "Monthly"
    keys.press("Space")
    expect(page.locator("#headline")).to_have_text("Views rose 48% in November")
    keys.press("Tab")
    assert focused() == "November 2026: 6,129 views, 3,878 engaged views"
    expect(page.locator(".tip")).to_contain_text("November 2026")
    keys.press("ArrowLeft")
    expect(page.locator(".tip")).to_contain_text("October 2026")
    keys.press("Home")
    expect(page.locator(".tip")).to_contain_text("December 2025")
    keys.press("Tab")
    assert focused() == "Short"  # one stop for the whole chart
    for _ in range(3):
        keys.press("Tab")
    assert focused() == "Likes"
    keys.press("Enter")
    expect(page.locator("#shorts th.likes")).to_have_attribute("aria-sort", "descending")
    assert focused() == "Likes"
    keys.press("Enter")
    expect(page.locator("#shorts th.likes")).to_have_attribute("aria-sort", "ascending")
    for _ in range(3):
        keys.press("Tab")
    assert focused() == "What happens if you skip the rest"
    for _ in range(14):
        keys.press("Tab")
    assert focused() == "About these figures"
    keys.press("Enter")
    expect(page.locator("details dl")).to_be_visible()


def test_a_refresh_leaves_the_keyboard_where_it_was(visit):
    page = visit()
    for place in (page.locator("#shorts th.likes button"), page.get_by_role("button", name="21 to 27 Dec"),
                  page.get_by_role("link", name="One pan, no washing up")):
        place.focus()
        with page.expect_response("**/refresh"):
            page.evaluate("document.querySelector('.refresh').onclick()")
        expect(page.locator(".refresh")).to_have_text("Refresh")
        expect(place).to_be_focused()


@pytest.mark.parametrize("width", [600, 360])
def test_a_narrow_window_has_one_column(visit, width):
    page = visit()
    page.set_viewport_size({"width": width, "height": 800})
    tops = [page.locator(s).bounding_box() for s in (".growth", ".all-time", ".list")]
    assert len({box["x"] for box in tops}) == 1
    assert all(a["y"] + a["height"] <= b["y"] for a, b in zip(tops, tops[1:]))
    expect(page.locator("#shorts thead th:visible")).to_have_text(["Short", "Views", "Watch time"])
    # The page redraws the chart to fit in the frame after the window changes size, so let that frame finish
    page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
