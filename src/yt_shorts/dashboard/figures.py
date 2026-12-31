"""Every calculation on the dashboard, and every sentence with a number in it.

Nothing here contacts YouTube or looks at the clock: it is given what YouTube
answered and the current time, so the same answers always give the same page.
"""
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")  # YouTube's days
# From this day YouTube counts everyone watching together on a TV as views, but not as engaged views.
COUNTING_CHANGED = date(2026, 11, 16)
PERIODS_SHOWN = 12
BEHIND = "YouTube is two to three days behind."


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    published: str
    privacy: str
    views: int | None  # None where YouTube gives no count, such as when comments are off
    likes: int | None
    comments: int | None


@dataclass(frozen=True)
class Day:
    day: str
    views: int
    engaged: int
    gained: int
    lost: int


@dataclass(frozen=True)
class Watched:
    engaged: int
    minutes: int


@dataclass(frozen=True)
class Answers:
    """What YouTube returned in one refresh. This is what gets saved, not the results."""
    fetched: str
    channel_id: str
    channel_title: str
    started: str
    subscribers: int | None
    videos: list[Video]
    days: list[Day]
    watched: dict[str, Watched]  # by video ID


@dataclass
class Period:
    """A week or a month."""
    first: date
    last: date
    views: int = 0
    engaged: int = 0
    gained: int = 0
    lost: int = 0


def history_start(today: date) -> date:
    """The first of the month 13 months ago: enough for 12 complete months while YouTube is a few days behind."""
    years, month = divmod(today.year * 12 + today.month - 1 - 13, 12)
    return date(years, month + 1, 1)


def pacific_day(moment: str) -> date:
    return datetime.fromisoformat(moment).astimezone(PACIFIC).date()


def runs_to(days: list[Day]) -> date | None:
    """The last day YouTube has finished counting. It leaves later days out of its answer."""
    return max((date.fromisoformat(d.day) for d in days), default=None)


def present(answers: Answers, now: datetime) -> dict:
    """Everything the page shows."""
    end = runs_to(answers.days)
    shorts = [_short(v, answers.watched.get(v.id), end) for v in answers.videos if v.privacy != "private"]
    return {
        "channel": answers.channel_title,
        "updated": _updated(datetime.fromisoformat(answers.fetched), now),
        "weekly": _growth("week", answers, end),
        "monthly": _growth("month", answers, end),
        "totals": _totals(shorts, answers.subscribers, end),
        "shorts": [{k: v for k, v in s.items() if k != "engaged"} | {"published": _published(s["date"], now)}
                   for s in shorts],
        "leftOut": _left_out(shorts, len(answers.videos) - len(shorts), end),
    }


# Weeks and months

def _bounds(unit: str, day: date) -> tuple[date, date]:
    if unit == "week":
        first = day - timedelta(day.weekday())
        return first, first + timedelta(6)
    return day.replace(day=1), day.replace(day=monthrange(day.year, day.month)[1])


def _periods(unit: str, answers: Answers) -> list[Period]:
    """Every period since the channel began, oldest first. Days YouTube skipped count as zero."""
    began = pacific_day(answers.started)
    days = sorted((date.fromisoformat(d.day), d) for d in answers.days if date.fromisoformat(d.day) >= began)
    periods = []
    if days:
        first, last = _bounds(unit, days[0][0])
        while first <= days[-1][0]:
            periods.append(Period(first, last))
            first, last = _bounds(unit, last + timedelta(1))
    remaining = iter(periods)
    period = next(remaining, None)
    for day, counts in days:
        while day > period.last:
            period = next(remaining)
        period.views += counts.views
        period.engaged += counts.engaged
        period.gained += counts.gained
        period.lost += counts.lost
    return periods


def _growth(unit: str, answers: Answers, end: date | None) -> dict:
    began = pacific_day(answers.started)
    periods = _periods(unit, answers)
    complete = [p for p in periods if p.last <= end]
    shown = complete[-PERIODS_SHOWN:]
    # A period the channel began partway through has fewer days, so comparing with it would show a rise that never happened.
    if len(complete) > 1 and complete[-2].first >= began:
        words = _comparison(unit, complete[-2], complete[-1])
    elif complete:
        words = _nothing_earlier(unit, complete[-1])
    else:
        words = _none_yet(unit, began)
    return {
        "unit": unit,
        **words,
        "names": [_span(p.first, p.last) if unit == "week" else f"{p.first:%B %Y}" for p in shown],
        "axis": [_date(p.last) if unit == "week" else f"{p.first:%b}" for p in shown],
        "views": [p.views for p in shown],
        "engaged": [p.engaged for p in shown],
        "mark": _mark(shown),
        "sofar": _so_far(unit, periods, end),
    }


def _comparison(unit: str, before: Period, after: Period) -> dict:
    if before.views == after.views == 0:
        headline = "No views"
    else:
        headline = f"Views {_change(before.views, after.views) or 'rose from zero'}"
    change = _change(before.engaged, after.engaged) or "rose"
    versus = f"{after.engaged:,} compared with {before.engaged:,}" if change == "held steady" \
        else f"from {before.engaged:,} to {after.engaged:,}"
    across_change = before.first < COUNTING_CHANGED <= after.last
    return {
        "headline": f"{headline} in {_when(unit, after)}",
        "facts": [[_count(after.views, "view"), f"compared with {before.views:,} the {unit} before"],
                  [f"Engaged views {change}", versus],
                  [_subscribers(after), f"compared with {before.gained:,} and {before.lost:,}"]],
        "note": "YouTube changed how it counts views on 16 Nov, so engaged views are the fairer guide."
                if across_change else "",
    }


def _nothing_earlier(unit: str, period: Period) -> dict:
    return {
        "headline": f"{_count(period.views, 'view')} in {_when(unit, period)}",
        "facts": [[_count(period.engaged, "engaged view"), ""], [_subscribers(period), ""]],
        "note": f"There is no earlier complete {unit} to compare with yet.",
    }


def _none_yet(unit: str, began: date) -> dict:
    return {
        "headline": f"No complete {unit} to show yet",
        "facts": [],
        "note": f"The first one ends on {_date(_bounds(unit, began)[1])}. "
                "YouTube’s figures arrive two to three days later.",
    }


def _change(before: int, after: int) -> str | None:
    """Rose, fell or held steady. None if it rose from zero, which has no percentage."""
    if before == after:
        return "held steady"
    if before == 0:
        return None
    percent = (200 * abs(after - before) + before) // (2 * before)  # rounded, halves up
    if percent == 0:
        return "held steady"
    return f"{'rose' if after > before else 'fell'} {percent:,}%"


def _mark(shown: list[Period]) -> int | None:
    """The first period the counting change affects, if the chart also shows one before it."""
    first = next((i for i, p in enumerate(shown) if p.last >= COUNTING_CHANGED), None)
    return first or None


def _so_far(unit: str, periods: list[Period], end: date | None) -> str:
    if not periods:
        return ""
    latest = periods[-1]
    if latest.last <= end:
        return f"These figures run to {_date(end)}. {BEHIND}"
    name = _span(latest.first, end) if unit == "week" else f"{latest.first:%B}"
    return f"{name} so far: {_count(latest.views, 'view')}, {_count(latest.engaged, 'engaged view')}. {BEHIND}"


# Totals and the table

def _short(video: Video, watched: Watched | None, end: date | None) -> dict:
    if watched is None and end is not None and pacific_day(video.published) <= end:
        watched = Watched(0, 0)  # YouTube leaves out videos it has nothing for
    return {
        "title": video.title,
        "url": f"https://www.youtube.com/shorts/{video.id}",
        "date": video.published,
        "views": video.views,
        "likes": video.likes,
        "comments": video.comments,
        "engaged": watched and watched.engaged,
        "watch": watched and watched.minutes / 60,
    }


def _totals(shorts: list[dict], subscribers: int | None, end: date | None) -> list[list[str]]:
    def add(key):
        return sum(s[key] or 0 for s in shorts)
    views = add("views")
    waiting = _waiting(shorts)
    to_date = f" to {_date(end)}" if shorts and not waiting else ""
    return [
        ["Views", f"{views:,}"],
        ["Likes", f"{add('likes'):,}"],
        ["Comments", f"{add('comments'):,}"],
        ["Subscribers", "–" if subscribers is None else f"{subscribers:,}"],
        ["Average views per short", f"{_round(views / len(shorts)):,}" if shorts else "–"],
        [f"Engaged views{to_date}", "Not yet" if waiting else f"{add('engaged'):,}"],
        [f"Watch time{to_date}", "Not yet" if waiting else _hours(add("watch"))],
    ]


def _waiting(shorts: list[dict]) -> bool:
    """Whether every short is too new for YouTube's delayed figures."""
    return bool(shorts) and all(s["watch"] is None for s in shorts)


def _left_out(shorts: list[dict], private: int, end: date | None) -> str:
    sentences = []
    if _waiting(shorts):
        sentences.append("Watch time takes two to three days to arrive.")
    elif shorts:
        sentences.append(f"Watch time runs to {_date(end)}.")
    if private:
        sentences.append("1 private video is left out." if private == 1 else f"{private:,} private videos are left out.")
    return " ".join(sentences)


# Words

def _count(number: int, noun: str) -> str:
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def _subscribers(period: Period) -> str:
    return f"{_count(period.gained, 'subscriber')} gained, {period.lost:,} lost"


def _hours(hours: float) -> str:
    if hours == 0:
        return "0 h"
    return f"{hours:.1f} h" if round(hours, 1) < 10 else f"{_round(hours):,} h"


def _round(number: float) -> int:
    return int(number + 0.5)


def _date(day: date) -> str:
    return f"{day.day} {day:%b}"


def _date_and_year(day: date, now: datetime) -> str:
    return _date(day) if day.year == now.year else f"{_date(day)} {day.year}"


def _span(first: date, last: date) -> str:
    if first == last:
        return _date(last)
    return f"{first.day if first.month == last.month else _date(first)} to {_date(last)}"


def _when(unit: str, period: Period) -> str:
    return f"the week to {_date(period.last)}" if unit == "week" else f"{period.first:%B}"


def _published(moment: str, now: datetime) -> str:
    return _date_and_year(pacific_day(moment), now)


def _updated(fetched: datetime, now: datetime) -> str:
    """In the time of the place where the figures were fetched, as saved with them."""
    ago = (now.date() - fetched.date()).days
    day = {0: "today", 1: "yesterday"}.get(ago) or f"on {_date_and_year(fetched.date(), now)}"
    return f"Updated {day} at {fetched:%H:%M}"
