# Project status and decisions

**This document is the authority on what this project is, where it stands and
what has been decided.** If another document disagrees with it, this one wins.
Update it in the same change whenever the status or a decision changes.

Last updated: 2026-12-31

## What this is

Give Claude Code a video link and get finished shorts posted publicly to
YouTube, with no manual steps in between. This is an MVP.

It exists because clipping was already automated, but writing titles and
uploading each short to YouTube by hand took too much effort.

## Current status

**Working. The first real public run posted five shorts on 2026-12-31 with no
manual steps after the link.**

| Part | Status |
|---|---|
| `yt-shorts` program | Done. 142 tests pass, none of which contact YouTube |
| `link-to-shorts` skill | Used for the first real run; one line added from what it showed |
| Independent code review | Done. All serious findings fixed |
| Google Cloud: YouTube Data API v3 | Enabled; the sign-in's channel check worked |
| Google Cloud: publishing status "In production" | Not confirmed |
| Sign-in to YouTube | Done 2026-12-30, confirmed by the user |
| Private test upload | Uploaded 2026-12-30 and accepted by YouTube as private. Asked to check it before sending a real link, the user sent one. It can be deleted in YouTube Studio |
| First real public run | Done 2026-12-31: five clips posted, none held. All five are publicly visible on the right channel |
| Same link given again | Checked 2026-12-31: all five show as posted, also through a `youtu.be` link, so none would be posted again |
| Analytics dashboard | Intent agreed 2026-12-31. Not designed or built yet |

The dashboard is being worked on in the `analytics-dashboard` branch. Everything
else is on `main`. The remote, `origin`, is
https://github.com/desantisjg/youtube_shorts_pipeline. The user makes the first
commit and push to it themselves. Treat everything pushed there as public.

On 2026-12-31 the git history was rewritten to remove details that identify the
channel, so commit IDs from before then no longer exist. The old history is kept in
`.local/history-before-cleanup.bundle`. Never push it.

### Next steps, in order

1. **User:** in Google Cloud, confirm that the app's publishing status is "In
   production". Otherwise the sign-in expires after 7 days.
2. **User:** watch the five shorts and say what to change about the clips,
   captions, titles or descriptions.
3. Run `link-to-shorts` on the next link the user supplies. This posts publicly.
4. Design the analytics dashboard from `docs/changes/analytics-dashboard/intent.md`.
5. **User:** in Google Cloud, enable the YouTube Analytics API. The dashboard
   needs it before it can show real figures.

## How it works

1. The user gives Claude Code a link.
2. The `link-to-shorts` skill runs the existing `clipping-youtube-shorts` skill,
   which cuts and captions clips with Everygen.
3. Claude checks each clip and writes its title and description.
4. `yt-shorts` records each clip, re-checks it, and uploads it.
5. Claude reports the links, and the reason for anything not posted.

| Where | What |
|---|---|
| `.claude/skills/link-to-shorts/` | What Claude does with a link |
| `.claude/skills/clipping-youtube-shorts/` | Cutting and captioning. Existed first; not modified |
| `src/yt_shorts/records.py` | Run records, link matching, overlap rule, locking |
| `src/yt_shorts/media.py` | Fetching clips; video, title and description checks |
| `src/yt_shorts/account.py` | Google sign-in and the remembered channel |
| `src/yt_shorts/upload.py` | Uploading, retrying, asking YouTube what happened |
| `src/yt_shorts/cli.py` | The commands. `README.md` lists them |

A clip is always in one of four states:

| State | Meaning |
|---|---|
| `ready` | Checked and waiting to be posted |
| `uploading` | Sending, or cut off partway. **May already be live**, so never re-sent automatically |
| `posted` | On YouTube |
| `held` | Not to be posted, with the reason |

## Decisions

### Made by the user

| Decision | Alternatives turned down |
|---|---|
| Post publicly with no approval step | One approval in chat; upload as private and publish by hand |
| Claude Code runs the pipeline | One background terminal command (can be added later); a standalone program |
| MVP first | |
| Use the YouTube Data API v3 | |
| Make this repo public, without revealing which channel it posts to | |
| Dashboard: use the YouTube Analytics API with the Data API | The YouTube Reporting API, named in the first draft |
| Dashboard: cover the whole channel, with real data only | Only shorts posted by this tool; sample data |
| Dashboard: its own read-only sign-in | Sharing the sign-in used for uploads |
| Dashboard: only has to run on this computer | A setup that works for non-technical people on a fresh copy |
| Dashboard: refresh on opening and by button, keeping the last figures | Daily background collection; saving nothing |

### Proposed by Claude and approved in the design

| Decision | Why |
|---|---|
| The user starts each run by giving a link | Simplest version that removes the manual work |
| Claude writes titles and descriptions | Typing them would bring the manual work back |
| Up to five clips per video unless told otherwise | Matches the user's last batch |
| A clip that fails a check is held, not posted | Nobody else looks before it goes public |
| Clips must be vertical and under 60 seconds | YouTube blocks Shorts over a minute that have a copyright claim |
| One channel, remembered at sign-in; any other is refused | Prevents posting to the wrong channel |
| Descriptions link to the source video | Credits the source |
| Google access is upload plus read-only | Confirms the channel and sees rejections; cannot edit or delete |
| Marked not made for kids, and no synthetic media | Clips are cropped, captioned real footage |

### Made by Claude while building

The user was told about these but was not asked to approve each one.

| Decision | Why |
|---|---|
| Six commands, not the two in the design | Claude would otherwise edit records by hand and risk a double post |
| One command at a time per source video | The review showed two at once could post a clip twice |
| An upload that fails after sending starts counts as possibly live | A lost reply looks like a failure. Costs an occasional check in YouTube Studio |
| A damaged record stops the run | Reading it as empty would allow reposting |
| Downloads shorter than expected are refused | A clip cut short could otherwise be posted |
| A ready clip can be held; one whose file is missing is held automatically | Otherwise it could be neither stopped nor replaced |
| Asking to check on a run never posts | Someone asking for status doesn't expect a public upload |

## Not in the MVP

Scheduling, watching channels for new videos, custom thumbnails, other
platforms, more than one YouTube channel. Analytics was left out of the first
MVP and is now its own change.

## Known limits and open issues

- Shorts can't have their video replaced after posting. Fixing a mistake means
  deleting the short in YouTube Studio.
- The program can't tell whether the user has the rights to a source video.
  Three copyright strikes can cost the channel.
- Finding clips takes about 15 to 35 minutes for a one-hour video, before
  editing.
- Where a source video mutes a word, the captioner can fill the gap with a
  guess, usually a swear word. The skill now says to hide it.
- If the daily quota runs out at the channel check, the error also suggests the
  wrong causes. Minor; not fixed.
- Commits use the user's GitHub no-reply address, set for this checkout only. A
  fresh clone needs it set again, or commits will show the Mac's name.

## Facts this relies on

Read from Google's documentation on 2026-12-30. Check again if behavior differs.

- Uploads from unverified API projects are no longer forced to private (changed
  2026-11-02). Uploads default to public, so visibility is always set explicitly.
- The default limit is 100 uploads a day.
- While a Google app is in "Testing", sign-ins expire after 7 days.
- Vertical or square videos up to three minutes count as Shorts.

Read on 2026-12-31, for the dashboard:

- YouTube Analytics API figures run 48 to 72 hours behind. It reports by day and
  month; the pages read list no weekly option.
- It gives subscribers gained and lost, but not the total. The Data API gives the
  total, rounded down to three significant figures.
- The documentation is unclear on whether the current read-only permission covers
  analytics. Plan to ask for `yt-analytics.readonly` as well.

## Rules for working on this project

- Use `uv run` and `uv add`; never `python3` or `pip`. Tests: `uv run pytest`.
- Never commit or print `client_secrets.json`, `.local/`, `runs/` or `clips/`.
- Never put anything that identifies the channel in a committed file or commit
  message: its name or ID, links to its videos, source video links, or clip
  titles. Record those in `.local/notes.md` and keep the status here general.
- Never edit or delete files in `runs/` by hand. They prevent double posting.
- Work in the main checkout, not a worktree: `client_secrets.json` is untracked
  and would be missing there.

## Other documents

`docs/changes/analytics-dashboard/intent.md` is current: it says what the
dashboard should do.

The rest are history, kept for the reasoning behind the decisions. Where they
differ from this document, this one is right.

- `docs/changes/initial setup/intent.md`: the original request
- `docs/superpowers/specs/2026-12-30-link-to-shorts-design.md`: approved design
- `docs/superpowers/plans/2026-12-30-link-to-shorts.md`: build plan. Task 7 is
  the live check listed under "Next steps"
