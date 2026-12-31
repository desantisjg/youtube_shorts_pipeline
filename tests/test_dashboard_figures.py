"""Every calculation and sentence on the dashboard, with a fixed clock and made-up answers."""
import json
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import pytest
from dashboard_fakes import CHANNEL, NOW, spread

from yt_shorts.dashboard.figures import Video, Watched, history_start, present

MOCKUP = Path(__file__).parents[1] / "docs/mockups/1-side-by-side-v2.html"


def show(now=NOW, **changes):
    return present(replace(CHANNEL, **changes), now)


def growth(period, *spans, started="2020-01-01T12:00:00Z"):
    """The growth figures for a channel whose days are the given spans."""
    return show(days=[day for span in spans for day in spread(*span)], started=started)[period]


def video(id="v", published="2026-06-01T17:00:00Z", privacy="public", views=10, likes=1, comments=1):
    return Video(id, f"Title of {id}", published, privacy, views, likes, comments)


def total(shown, name):
    return next(value for label, value in shown["totals"] if label.startswith(name))


# The mockup

def test_the_made_up_channel_gives_the_mockups_numbers_and_sentences():
    source = MOCKUP.read_text(encoding="utf-8")
    mockup, _ = json.JSONDecoder().raw_decode(source, source.index("const DATA = ") + len("const DATA = "))
    shown = show()
    behind = " YouTube is two to three days behind."  # the mockup's script adds these last two sentences itself
    for period in ("weekly", "monthly"):
        assert shown[period] == mockup[period] | {"sofar": mockup[period]["sofar"] + behind}
    assert shown["leftOut"] == f"Watch time runs to {mockup['runsTo']}. 1 private video is left out."
    assert shown["updated"] == mockup["updated"]
    assert shown["totals"] == mockup["totals"]
    assert shown["channel"] == "Sample channel"
    assert [{k: r[k] for k in r if k not in ("url", "date")} for r in shown["shorts"]] \
        == [{k: r[k] for k in r if k != "date"} for r in mockup["shorts"]]
    assert [r["date"][:10] for r in shown["shorts"]] == [r["date"] for r in mockup["shorts"]]
    assert shown["shorts"][0]["url"] == "https://www.youtube.com/shorts/sample-0000"


# Weeks and months

def test_weeks_run_monday_to_sunday_across_a_new_year():
    d = growth("weekly", ("2025-12-22", "2025-12-28", 7), ("2025-12-29", "2026-01-04", 14), ("2026-01-05", "2026-01-11", 21))
    assert d["names"] == ["22 to 28 Dec", "29 Dec to 4 Jan", "5 to 11 Jan"]
    assert d["axis"] == ["28 Dec", "4 Jan", "11 Jan"]
    assert d["views"] == [7, 14, 21]


def test_months_of_every_length():
    d = growth("monthly", ("2024-01-01", "2024-01-31", 31), ("2024-02-01", "2024-02-29", 29), ("2024-03-01", "2024-03-31", 1),
               ("2024-04-01", "2024-04-30", 30))
    assert d["names"] == ["January 2024", "February 2024", "March 2024", "April 2024"]
    assert d["views"] == [31, 29, 1, 30]
    assert growth("monthly", ("2026-02-01", "2026-02-28", 28))["views"] == [28]


def test_only_the_last_twelve_complete_periods_are_shown():
    d = growth("weekly", ("2026-01-05", "2026-04-12", 98))
    assert len(d["views"]) == len(d["engaged"]) == len(d["names"]) == len(d["axis"]) == 12
    assert d["axis"][-1] == "12 Apr"


def test_history_reaches_back_to_the_first_of_the_month_13_months_ago():
    assert history_start(date(2026, 12, 31)) == date(2025, 11, 1)
    assert history_start(date(2027, 1, 1)) == date(2025, 12, 1)
    assert history_start(date(2027, 2, 28)) == date(2026, 1, 1)


@pytest.mark.parametrize("last,shown", [("2026-05-16", 1), ("2026-05-17", 2)])
def test_a_week_is_complete_on_its_last_day_and_not_before(last, shown):
    assert len(growth("weekly", ("2026-05-04", last, 14))["views"]) == shown


@pytest.mark.parametrize("last,shown", [("2026-05-30", 1), ("2026-05-31", 2)])
def test_a_month_is_complete_on_its_last_day_and_not_before(last, shown):
    assert len(growth("monthly", ("2026-04-01", last, 60))["views"]) == shown


def test_a_missing_day_counts_as_zero():
    d = growth("weekly", ("2026-05-04", "2026-05-05", 10), ("2026-05-09", "2026-05-10", 4), ("2026-05-25", "2026-05-31", 7))
    assert d["views"] == [14, 0, 0, 7]


def test_days_before_the_channel_existed_are_not_history():
    # YouTube returns zeros for them. 6:00 UTC on 11 May is still 10 May in California.
    days = [("2026-04-01", "2026-05-09", 0), ("2026-05-10", "2026-05-17", 16)]
    assert growth("weekly", *days, started="2026-05-11T06:00:00Z")["names"] == ["4 to 10 May", "11 to 17 May"]
    assert growth("weekly", *days, started="2026-05-11T08:00:00Z")["names"] == ["11 to 17 May"]


# Comparisons

def compare(before, after):
    return growth("weekly", ("2026-05-04", "2026-05-10", *before), ("2026-05-11", "2026-05-17", *after))


@pytest.mark.parametrize("before,after,headline", [
    (100, 150, "Views rose 50% in the week to 17 May"),
    (100, 40, "Views fell 60% in the week to 17 May"),
    (100, 0, "Views fell 100% in the week to 17 May"),
    (100, 350, "Views rose 250% in the week to 17 May"),
    (100, 100, "Views held steady in the week to 17 May"),
    (1000, 1004, "Views held steady in the week to 17 May"),
    (1000, 996, "Views held steady in the week to 17 May"),
    (1000, 1005, "Views rose 1% in the week to 17 May"),
    (1000, 995, "Views fell 1% in the week to 17 May"),
    (0, 12, "Views rose from zero in the week to 17 May"),
    (0, 0, "No views in the week to 17 May"),
])
def test_headline(before, after, headline):
    d = compare((before,), (after,))
    assert d["headline"] == headline
    assert d["facts"][0] == [f"{after:,} views", f"compared with {before:,} the week before"]


@pytest.mark.parametrize("before,after,fact", [
    (100, 150, ["Engaged views rose 50%", "from 100 to 150"]),
    (100, 40, ["Engaged views fell 60%", "from 100 to 40"]),
    (1000, 1001, ["Engaged views held steady", "1,001 compared with 1,000"]),
    (0, 12, ["Engaged views rose", "from 0 to 12"]),
    (0, 0, ["Engaged views held steady", "0 compared with 0"]),
])
def test_engaged_views_are_compared(before, after, fact):
    assert compare((5, before), (5, after))["facts"][1] == fact


def test_subscribers_gained_and_lost_are_both_compared():
    assert compare((0, 0, 9, 2), (0, 0, 4, 7))["facts"][2] == ["4 subscribers gained, 7 lost", "compared with 9 and 2"]
    assert compare((0, 0, 0, 0), (0, 0, 1, 0))["facts"][2] == ["1 subscriber gained, 0 lost", "compared with 0 and 0"]


def test_one_complete_period_is_shown_without_a_comparison():
    d = growth("weekly", ("2026-05-04", "2026-05-10", 1, 1, 1, 0))
    assert d["headline"] == "1 view in the week to 10 May"
    assert d["facts"] == [["1 engaged view", ""], ["1 subscriber gained, 0 lost", ""]]
    assert d["note"] == "There is no earlier complete week to compare with yet."
    m = growth("monthly", ("2026-05-01", "2026-05-31", 1200))
    assert m["headline"] == "1,200 views in May"
    assert m["note"] == "There is no earlier complete month to compare with yet."


@pytest.mark.parametrize("started,compared", [("2026-05-04", True), ("2026-05-05", False), ("2026-05-10", False)])
def test_a_week_the_channel_began_partway_through_is_not_compared_with(started, compared):
    # 100 views on every day there was a channel, so any rise would come only from counting fewer days.
    days = spread(started, "2026-05-10", 100 * (11 - int(started[-2:]))) + spread("2026-05-11", "2026-05-17", 700, 350, 4, 1)
    d = show(days=days, started=f"{started}T18:00:00Z")["weekly"]
    assert d["names"] == ["4 to 10 May", "11 to 17 May"]  # still shown
    if compared:
        assert d["headline"] == "Views held steady in the week to 17 May"
    else:
        assert d["headline"] == "700 views in the week to 17 May"
        assert d["facts"] == [["350 engaged views", ""], ["4 subscribers gained, 1 lost", ""]]
        assert d["note"] == "There is no earlier complete week to compare with yet."


def test_a_month_the_channel_began_partway_through_is_not_compared_with():
    days = spread("2026-04-29", "2026-04-30", 200) + spread("2026-05-01", "2026-05-31", 3100)
    d = show(days=days, started="2026-04-29T18:00:00Z")["monthly"]
    assert d["headline"] == "3,100 views in May"
    assert d["note"] == "There is no earlier complete month to compare with yet."
    later = show(days=days + spread("2026-06-01", "2026-06-30", 6200), started="2026-04-29T18:00:00Z")["monthly"]
    assert later["headline"] == "Views rose 100% in June"  # May was a whole month


def test_no_complete_period_says_when_the_first_one_ends():
    # Processed days exist, but none since the channel began: how a brand new channel starts out.
    d = show(days=spread("2026-12-01", "2026-12-28"), started="2026-12-29T20:00:00.75Z")
    assert d["weekly"]["headline"] == "No complete week to show yet"
    assert d["weekly"]["facts"] == d["weekly"]["views"] == d["weekly"]["names"] == []
    assert d["weekly"]["note"] == "The first one ends on 3 Jan. YouTube’s figures arrive two to three days later."
    assert d["monthly"]["note"] == "The first one ends on 31 Dec. YouTube’s figures arrive two to three days later."
    assert d["weekly"]["sofar"] == ""
    assert show(days=[], watched={}, started="2026-12-29T20:00:00Z")["weekly"] == d["weekly"]


# The change on 16 November 2026

@pytest.mark.parametrize("period,last,note,mark", [
    ("weekly", "2026-11-15", False, None),  # both before
    ("weekly", "2026-11-22", True, 11),     # across
    ("weekly", "2026-11-29", False, 10),    # both after
    ("weekly", "2027-02-07", False, None),  # the change has left the chart
    ("monthly", "2026-10-31", False, None),
    ("monthly", "2026-11-30", True, 11),    # November is partly after
    ("monthly", "2026-12-31", True, 10),    # and partly before
    ("monthly", "2027-01-31", False, 9),
])
def test_the_counting_change_is_marked_and_noted(period, last, note, mark):
    d = growth(period, ("2025-06-01", last, 5000, 3000))
    assert ("16 Nov" in d["note"]) == note
    assert d["mark"] == mark


# The period in progress

@pytest.mark.parametrize("last,week,month", [
    ("2026-05-18", "18 May so far: 10 views, 5 engaged views.", "May so far: 180 views, 90 engaged views."),
    ("2026-05-20", "18 to 20 May so far: 30 views, 15 engaged views.", "May so far: 200 views, 100 engaged views."),
    ("2026-05-31", "These figures run to 31 May.", "These figures run to 31 May."),
    ("2026-06-02", "1 to 2 Jun so far: 20 views, 10 engaged views.", "June so far: 20 views, 10 engaged views."),
    ("2026-07-01", "29 Jun to 1 Jul so far: 30 views, 15 engaged views.", "July so far: 10 views, 5 engaged views."),
])
def test_period_in_progress(last, week, month):
    count = (date.fromisoformat(last) - date(2026, 5, 1)).days + 1
    days = ("2026-05-01", last, 10 * count, 5 * count)
    assert growth("weekly", days)["sofar"] == week + " YouTube is two to three days behind."
    assert growth("monthly", days)["sofar"] == month + " YouTube is two to three days behind."


def test_period_in_progress_with_a_single_view():
    assert growth("weekly", ("2026-05-18", "2026-05-18", 1, 1))["sofar"].startswith("18 May so far: 1 view, 1 engaged view.")


# Totals and the table

def test_totals_are_the_table_added_up_and_subscribers_come_from_the_channel():
    shown = show()
    for name in ("Views", "Likes", "Comments"):
        assert total(shown, name) == f"{sum(r[name.lower()] or 0 for r in shown['shorts']):,}"
    assert total(shown, "Watch time") == f"{sum(r['watch'] or 0 for r in shown['shorts']):.0f} h"
    assert total(show(subscribers=1230), "Subscribers") == "1,230"
    assert total(show(subscribers=None), "Subscribers") == "–"


def test_average_with_several_videos_and_with_none():
    assert total(show(videos=[video("a", views=1), video("b", views=2)]), "Average") == "2"  # 1.5
    assert total(show(videos=[video("a", views=1000), video("b", views=2001), video("c", views=0)]), "Average") == "1,000"
    empty = show(videos=[])
    assert total(empty, "Average") == "–"
    assert total(empty, "Views") == "0" and empty["shorts"] == []


@pytest.mark.parametrize("minutes,hours", [(0, "0 h"), (3, "0.1 h"), (90, "1.5 h"), (599, "10 h"), (600, "10 h"),
                                           (630, "11 h"), (60 * 1234, "1,234 h")])
def test_minutes_become_hours(minutes, hours):
    shown = show(videos=[video("a")], watched={"a": Watched(1, minutes)})
    assert total(shown, "Watch time") == hours
    assert shown["shorts"][0]["watch"] == minutes / 60


def test_missing_numbers():
    shown = show(videos=[
        video("new", published="2026-12-29T17:00:00Z"),  # after 28 Dec, the day figures run to
        video("old"),                                    # YouTube returned no row for it
        video("hidden", likes=None, comments=None)], watched={"hidden": Watched(3, 60)})
    new, old, hidden = shown["shorts"]
    assert new["watch"] is None and old["watch"] == 0
    assert hidden["likes"] is hidden["comments"] is None
    assert total(shown, "Likes") == total(shown, "Comments") == "2"


def test_a_short_from_the_day_figures_run_to_is_not_marked_not_yet():
    # 05:00 UTC on 29 Dec is still 28 Dec in California; 09:00 UTC isn't.
    shown = show(videos=[video("a", published="2026-12-29T05:00:00Z"), video("b", published="2026-12-29T09:00:00Z")], watched={})
    assert [r["watch"] for r in shown["shorts"]] == [0, None]


@pytest.mark.parametrize("days", [spread("2026-12-01", "2026-12-28"), []])
def test_when_every_short_is_too_new_the_delayed_totals_say_not_yet(days):
    shown = show(videos=[video("a", published="2026-12-30T17:00:00Z")], watched={}, days=days)
    assert ["Engaged views", "Not yet"] in shown["totals"] and ["Watch time", "Not yet"] in shown["totals"]
    assert shown["leftOut"] == "Watch time takes two to three days to arrive."


def test_private_videos_are_left_out_and_counted_but_unlisted_ones_stay():
    shown = show(videos=[video("a", views=5), video("b", privacy="unlisted", views=7),
                         video("c", privacy="private", views=100), video("d", privacy="private", views=100)],
                 watched={"a": Watched(1, 60), "c": Watched(50, 6000)})
    assert [r["title"] for r in shown["shorts"]] == ["Title of a", "Title of b"]
    assert total(shown, "Views") == "12" and total(shown, "Average") == "6"
    assert total(shown, "Engaged views") == "1" and total(shown, "Watch time") == "1.0 h"
    assert shown["leftOut"].endswith(" 2 private videos are left out.")
    assert "private" not in show(videos=[video("a")])["leftOut"]


# Dates

@pytest.mark.parametrize("published,shown", [
    ("2026-01-15T07:59:59Z", "14 Jan"), ("2026-01-15T08:00:00Z", "15 Jan"),  # winter: 8 hours behind UTC
    ("2026-07-15T06:59:59Z", "14 Jul"), ("2026-07-15T07:00:00Z", "15 Jul"),  # summer: 7 hours
    ("2026-01-01T07:59:59Z", "31 Dec 2025"),
])
def test_published_dates_use_pacific_time(published, shown):
    assert show(videos=[video(published=published)])["shorts"][0]["published"] == shown


@pytest.mark.parametrize("now,words", [
    ("2026-12-31T23:59:00-05:00", "Updated today at 11:52"),
    ("2027-01-01T00:01:00-05:00", "Updated yesterday at 11:52"),
    ("2027-01-02T09:00:00-05:00", "Updated on 31 Dec 2026 at 11:52"),
])
def test_when_the_figures_were_updated(now, words):
    assert show(now=datetime.fromisoformat(now))["updated"] == words


def test_an_older_update_this_year_needs_no_year():
    assert show(fetched="2026-12-08T09:05:00-05:00")["updated"] == "Updated on 8 Dec at 09:05"
