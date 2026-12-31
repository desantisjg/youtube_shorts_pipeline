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
| `yt-shorts` program | Done. 382 tests pass, none of which contact YouTube: 142 for uploading and 240 for the dashboard |
| `link-to-shorts` skill | Used for the first real run; one line added from what it showed |
| Independent code review | Done. All serious findings fixed |
| Google Cloud: YouTube Data API v3 | Enabled; the sign-in's channel check worked |
| Google Cloud: publishing status "In production" | Not confirmed |
| Sign-in to YouTube | Done 2026-12-30, confirmed by the user |
| Private test upload | Uploaded 2026-12-30 and accepted by YouTube as private. Asked to check it before sending a real link, the user sent one. It can be deleted in YouTube Studio |
| First real public run | Done 2026-12-31: five clips posted, none held. All five are publicly visible on the right channel |
| Same link given again | Checked 2026-12-31: all five show as posted, also through a `youtu.be` link, so none would be posted again |
| Google Cloud: YouTube Analytics API | Enabled 2026-12-31; the first real read worked |
| Dashboard sign-in | Done 2026-12-31, on the channel uploads go to |
| Analytics dashboard | Built 2026-12-31 and opened on the real channel. The page matches the chosen mockup. **Not yet compared with YouTube Studio**, because YouTube has not processed any of the channel's days. Reviewed 2026-12-31 against `docs/REVIEW.md`, and both Important findings fixed. Merged to `main` and pushed |

Everything is on `main`, including the dashboard, which was merged from the
`analytics-dashboard` branch. `main` is pushed to the remote, `origin`:
https://github.com/desantisjg/youtube_shorts_pipeline. Treat everything pushed
there as public.

On 2026-12-31 the git history was rewritten to remove details that identify the
channel, so commit IDs from before then no longer exist. The old history is kept in
`.local/history-before-cleanup.bundle`. Never push it.

### Next steps, in order

1. **User:** in Google Cloud, confirm that the app's publishing status is "In
   production". Otherwise the sign-in expires after 7 days.
2. **User:** watch the five shorts and say what to change about the clips,
   captions, titles or descriptions.
3. Run `link-to-shorts` on the next link the user supplies. This posts publicly.
4. **User:** from about 7 January, compare the dashboard with YouTube Studio, as
   described under "How it will be checked". By then the week of 28 December to
   3 January is complete and at least three days old. Check that each short has a
   watch time: that is the one answer the first real read couldn't give.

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
| `.claude/skills/brand/` | Brand colors and how to use them, for the dashboard and other visuals |
| `src/yt_shorts/records.py` | Run records, link matching, overlap rule, locking |
| `src/yt_shorts/media.py` | Fetching clips; video, title and description checks |
| `src/yt_shorts/account.py` | Google sign-in and the remembered channel |
| `src/yt_shorts/upload.py` | Uploading, retrying, asking YouTube what happened |
| `src/yt_shorts/cli.py` | The commands. `README.md` lists them |
| `src/yt_shorts/dashboard/` | The analytics dashboard. Its parts are listed under "Running it" |

A clip is always in one of four states:

| State | Meaning |
|---|---|
| `ready` | Checked and waiting to be posted |
| `uploading` | Sending, or cut off partway. **May already be live**, so never re-sent automatically |
| `posted` | On YouTube |
| `held` | Not to be posted, with the reason |

## Analytics dashboard: MVP design

Written 2026-12-31 from `docs/changes/analytics-dashboard/intent.md`. The user
settled its open questions the same day, and it was built the same day.

### Concerns

**Still open.**

| # | Concern | What to do |
|---|---|---|
| 1 | The first real read, on 2026-12-31, worked, but the channel is too new for YouTube to have processed any of its days. A request naming 200 videos was accepted; that it returns a row for each is documented but not yet seen | Check when the user compares the dashboard with YouTube Studio. If rows are missing, make one request per video |
| 2 | If the Google app is still in "Testing", the dashboard's sign-in expires every 7 days, like the upload one | Confirm "In production" (next step 1) |
| 3 | New posts reach the growth figures late. The shorts posted on 2026-12-31 count in the totals at once, and should reach the period in progress about 3 January and the first complete week about 6 January. The first weekly comparison should come about 20 January and the first monthly one in early March, because the channel began partway through a week and a month, and those aren't compared with | Nothing to fix. The page shows the date its figures run to, and when the first complete week or month ends |

**Settled by the user on 2026-12-31.**

| Concern | Decision |
|---|---|
| Views may make growth look better than it is. On 2026-11-16 YouTube began counting everyone watching together on a TV, which adds to views and watch time but not to engaged views. Monthly comparisons are affected until early February, and the weekly chart includes the change until about 10 February | Show views and engaged views on the same chart, with the change marked |
| "Which shorts do best" depends on what "best" means | Most views of all time. A Published column shows which shorts are older |
| The Data API doesn't say which videos are shorts | The channel only has shorts, so no label is needed. A longer video posted later would be listed like the rest |
| Subscribers gained can hide a loss | Show subscribers lost beside subscribers gained |
| Private videos, including the test upload, would lower the average | Leave them out of the table and totals, and say how many |

### Requirements

| # | The dashboard must |
|---|---|
| R1 | Open in a browser with one documented command, on this computer |
| R2 | Answer "Is the channel growing?" and "Which shorts do best?" on the first screen, with no settings changed, in a 1280 by 680 window or larger |
| R3 | Show all-time views, engaged views, likes, comments, watch time in hours, subscribers, and average views per video |
| R4 | Show views and engaged views on one chart that switches between weekly and monthly |
| R5 | Compare views, engaged views, and subscribers gained and lost with the previous week or month, using complete periods only |
| R6 | List every video that isn't private, however it was uploaded, with views, likes, comments and watch time, sortable by each |
| R7 | Show the date that delayed figures run to, and explain views, engaged views, and why the weekly figures don't add up to the total |
| R8 | Refresh on opening and by button. If that fails, keep the last saved figures, with their date and the reason |
| R9 | Use its own read-only sign-in, and refuse any channel other than the one uploads go to |
| R10 | Never commit saved figures, sign-in details or anything that identifies the channel |
| R11 | Leave uploading unchanged, with its existing tests passing as they are |

### Running it

| Command | Does |
|---|---|
| `uv run yt-shorts dashboard` | Opens the dashboard. Ctrl+C stops it. If sign-in is needed, says so and gives the next command |
| `uv run yt-shorts dashboard --sign-in` | Signs in through the browser, then opens the dashboard |

It is a small web server using only Python's standard library, plus one page of
plain HTML, CSS and JavaScript. This adds no dependencies and no build step.
Playwright is installed for tests only.

| Where | What |
|---|---|
| `src/yt_shorts/dashboard/youtube.py` | Asks YouTube for the figures |
| `src/yt_shorts/dashboard/figures.py` | Every calculation, including percentages and the growth headline. Contacts nothing, so it is easy to test |
| `src/yt_shorts/dashboard/server.py` | Serves the page, refreshes, and saves the last figures |
| `src/yt_shorts/dashboard/page/` | The page, its styles, the script that draws and sorts, and the font with its license |
| `src/yt_shorts/account.py` | The permissions and token file become options. Their defaults stay as they are now, so uploading is unaffected |

### Getting the figures

One refresh makes these requests, in this order:

| # | Request | Gives |
|---|---|---|
| 1 | Data API `channels.list` | Channel ID to check, start date, subscribers, uploads playlist |
| 2 | Data API `playlistItems.list`, 50 at a time | The ID of every upload |
| 3 | Data API `videos.list`, 50 at a time | Title, published date, privacy, views, likes, comments |
| 4 | Analytics API by `day`, from the first day of the month 13 months ago | Views, engaged views, subscribers gained and lost. **The last day returned is the date figures run to.** Also asks for watch time, which isn't used: YouTube stops at the last day for which everything asked for is ready, so this keeps the date true for watch time too |
| 5 | Analytics API by `video`, 200 at a time, from the channel's start to that date | Engaged views and watch time for each video |

For 100 videos this uses 5 of the Data API's 10,000 daily units, so refreshing
often is fine.

**Saving.** Figures go in `.local/dashboard.json`, readable only by the user. A
refresh replaces them only if every request succeeds, so the page never mixes old
and new. Figures saved for another channel, or a damaged file, are ignored.

### Calculations

- **Totals** add up the videos in the table, so the page agrees with itself. The
  exception is subscribers, which comes from the channel.
- **Average views per video** is total views divided by the number of videos in
  the table.
- **Weeks** run Monday to Sunday and **months** are calendar months, both on
  Pacific time. A day missing between two returned days counts as zero.
- **History starts at the channel's first day.** YouTube returns zeros for the days
  before it, which would look like real days without views.
- **A period is complete** when YouTube has returned its last day or a later one.
  If the channel began partway through it, it is still shown, but nothing is compared
  with it: it has fewer days, so the next one would seem to rise.
- **Comparison:** the latest complete period against the one before it. Both
  numbers are always shown with the percentage. If the earlier number is zero, no
  percentage is shown. If there is no earlier period to compare with, the page says so.
- **Watch time** arrives in minutes and is shown in hours.
- **Missing numbers:** a video published after the "runs to" date shows "Not yet"
  for watch time. An older video YouTube returns no row for shows 0. A count
  YouTube leaves out, such as when comments are off, shows a dash and adds
  nothing to the total.

The totals won't exactly match the weekly figures or YouTube Studio's channel
total: weekly figures are two to three days behind and include deleted videos.

### The page

Colors come from the `brand` skill, and layout, type and wording from
`taste-skill`. Where they disagree on color, `brand` wins. Light theme only.

**Build from `docs/mockups/1-side-by-side-v2.html`, the user's final choice on
2026-12-31.** It is mockup 1 with containers around the totals. It uses made-up figures and shows both
answers without scrolling at 1280 by 680. The sketch below is the same layout.

The other mockups in `docs/mockups/` are kept for comparison. Each has a
screenshot.

| Mockup | Layout | Differs from this design by |
|---|---|---|
| `1-side-by-side.html` | Growth on the left, shorts on the right, totals under the chart | Totals have no containers |
| `2-growth-first.html` | Large headline and full-width chart, then shorts with the totals beside them. Only the top three shorts show at 1280 by 680 | Totals sit in one bone panel |
| `3-shorts-first.html` | Totals across the top, then shorts, with growth in a narrower column on the right | Totals sit in a bone band. Views comes second in the table, with a pine blue bar for each short |

```
Channel name                                     Updated today at 11:52  [Refresh]

Views rose 18% in                  Which shorts do best
the week to 27 Dec                 Short      Published  Views  Likes  Comments  Watch time
4,310 views, compared with 3,650   ...
Engaged views rose 14%             ...
23 subscribers gained, 3 lost      ...
[Weekly | Monthly]                 ...
Chart: views and engaged views     ...
All time: seven totals             ...
```

| Part | Design |
|---|---|
| Growth headline | A sentence stating the answer and naming the period: rose, fell or held steady. The largest text on the page. If the two periods fall on different sides of the 16 November change, the text below says engaged views are the fairer guide |
| Chart | Two lines on one scale over the last 12 complete weeks or months. Weeks are labelled by their last day, to match the headline. Each ends in a dot with its name and latest number beside it, so no legend is needed. If the ends are too close, the labels move apart and thin lines connect them |
| Counting change | A dashed upright line before the first period the 16 November change affects, labelled "Views counted differently from 16 Nov" |
| Period in progress | A sentence under the chart, such as "December so far", with both numbers. It isn't drawn, because an unfinished week would look like a sudden fall |
| Chart details | Pointing at a period, or reaching it with the keyboard, shows its dates and both numbers. The same figures are in a table for screen readers |
| Totals | Each in its own container, number above label: four in the first row, three in the second, as wide as the chart column. The average is labelled "Average views per short". Engaged views and watch time carry their date in the label |
| Table | Opens sorted by views, highest first. Headers are buttons, and the sorted one is underlined. Titles link to the video on YouTube. Missing values sort last |
| Explanations | A closed "About these figures" section below the table: views, engaged views, delays, subscriber rounding, and why totals differ |
| Narrow window | One column: growth, totals, then shorts. Below 1,000 pixels the table drops Published, Likes and Comments |

| Use | Color role | Color |
|---|---|---|
| Background | `--page` | Parchment |
| Text, and notes and labels | `--text`, `--text-muted` | Jet black, iron grey |
| Refresh button and links | `--action`, `--link` | Emerald depths |
| Selected chart period | `--text` | Jet black with parchment text |
| Views line | `--chart-main` | Pine blue |
| Engaged views line | `--chart-highlight` | Blaze orange. **The only orange on the page** |
| Table and chart lines | `--divider` | Bone |
| Containers for the totals | `--panel` | Bone |

Rises and falls are given in words and numbers, never by color. The font is
Figtree, which has an open license and is stored in the repo.

**What the page says when something is wrong.** Messages sit under the top row,
with an icon and words.

| Situation | What the user sees |
|---|---|
| First opening | "Getting your figures from YouTube" until they arrive |
| Refreshing | Saved figures stay on screen. The button reads "Refreshing" and can't be pressed twice |
| YouTube can't be reached | Saved figures, their date, and that YouTube couldn't be reached |
| Sign-in expired | Saved figures, and the command to sign in again |
| Analytics API not enabled | That it must be enabled in Google Cloud |
| Wrong channel | Nothing from that channel, and how to sign in to the right one |
| No upload channel chosen yet | In the terminal: run `uv run yt-shorts sign-in` first |
| No videos, or fewer than two complete periods | That there isn't enough to show or compare yet. With no complete period, also when the first one ends |
| The dashboard itself has stopped | How to start it again |

### Signing in and privacy

- It uses the existing `client_secrets.json` but keeps its own token in
  `.local/dashboard-token.json`. It asks for `youtube.readonly` and
  `yt-analytics.readonly`, so it can't upload, edit or delete.
- The channel is checked against `.local/channel.json` at sign-in and on every
  refresh. The dashboard never writes to that file.
- The server only accepts connections from this computer. It rejects requests
  made by other websites open in the browser.
- The page loads nothing from the internet, including fonts and thumbnails. Video
  titles are treated as plain text, never as code.
- Test data and any screenshots in the repo use made-up channels and videos.
  `docs/screenshots/dashboard.png`, shown in `README.md`, is the real page with the tests'
  made-up channel. Never replace it with a picture of the real channel.

### How it will be checked

1. **Tests, without contacting YouTube:** every calculation above, including week
   and month edges, daylight saving, missing days, zero and missing numbers; more
   than 50 and more than 200 videos; each problem in the table above; that a
   failed refresh keeps the saved figures; and that a wrong channel is refused.
2. **The existing tests** pass unedited.
3. **The page** is viewed at 1280 by 680, 1440 by 790 and 600 wide, with a long
   title, no videos and a failed refresh, and used with only the keyboard.
4. **The user compares it with YouTube Studio once:** one complete week's views,
   engaged views and subscribers gained, and three shorts' views and watch time. All dates are
   at least three days old and the same in both.

### Not in the dashboard MVP

Everything the intent leaves out, plus a dark theme, thumbnails, and views per day
since posting.

## Decisions

### Made by the user

| Decision | Alternatives turned down |
|---|---|
| Post publicly with no approval step | One approval in chat; upload as private and publish by hand |
| Claude Code runs the pipeline | One background terminal command (can be added later); a standalone program |
| MVP first | |
| Use the YouTube Data API v3 | |
| Make this repo public, without revealing which channel it posts to | |
| Brand palette: the eight colors in the `brand` skill | |
| Dashboard: use the YouTube Analytics API with the Data API | The YouTube Reporting API, named in the first draft |
| Dashboard: cover the whole channel, with real data only | Only shorts posted by this tool; sample data |
| Dashboard: its own read-only sign-in | Sharing the sign-in used for uploads |
| Dashboard: only has to run on this computer | A setup that works for non-technical people on a fresh copy |
| Dashboard: refresh on opening and by button, keeping the last figures | Daily background collection; saving nothing |
| Dashboard: views and engaged views on the same chart | Views alone; engaged views alone |
| Dashboard: "best" means most views of all time | |
| Dashboard: show subscribers lost as well as gained | |
| Dashboard: leave private videos out | |
| Dashboard: the `1-side-by-side-v2` mockup, with growth and shorts side by side and containers around the totals | `1-side-by-side`, without containers; `2-growth-first`; `3-shorts-first` |
| Dashboard: test the page in a real browser with Playwright | Checking the page's script only by hand |
| Run every test, unit and end-to-end, with `uv run pytest` | An `npm test` shortcut |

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
| Dashboard: history starts at the channel's first day | YouTube fills earlier days with zeros, which would look like a fall or a rise that never happened |
| Dashboard: the week and month the channel began in aren't compared with | They have fewer days, so the next one would show a rise that never happened. Found in the code review; the user asked for the fix |
| Dashboard: the daily request also asks for watch time | Otherwise the date shown beside watch time could be later than the watch time itself |
| Dashboard: Google having a problem is reported as such, not as an expired sign-in | Google reports both the same way, and signing in again wouldn't help |
| Brand colors: green for actions, orange only for highlights, not used for captions | Small text on orange is hard to read, and captions already have their own style |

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
- Reading analytics now requires `youtube.readonly`, according to a note in the
  documentation. Its list of permissions names `yt-analytics.readonly` instead, so
  the dashboard asks for both.
- From 2026-11-16, views and watch time count everyone watching together on a TV.
  Engaged views don't. The documentation doesn't say whether older figures changed.
- Engaged views were added in April 2025. The documentation doesn't say whether
  they cover earlier dates. It makes no difference here, because the channel is
  newer than that.
- An Analytics request can name up to 500 videos, but a report by video returns at
  most 200 rows. Days still being processed are left out of the answer, not
  returned as zeros. Confirmed by the first real read.
- The Data API allows 10,000 units a day, and each list request costs one. It has
  no field that says whether a video is a Short.

Seen in the first real read on 2026-12-31:

- While the Analytics API is off, YouTube answers 403 with the reason
  `accessNotConfigured`.
- Days before the channel existed come back as zeros.
- A report by video leaves out videos it has nothing for. If the start date is after
  the end date it is refused with a 412, so that request is skipped when YouTube
  hasn't processed any of the channel's days yet.
- Asking for an uploads list that doesn't exist gives a 404, `playlistNotFound`.
- With many video IDs, Google's client sends the request as a POST. That works.
- View counts of shorts posted that day go up and down between identical requests
  made seconds apart, even to 0 and back. The dashboard shows whatever YouTube says
  at that moment.

## Rules for working on this project

- Use `uv run` and `uv add`; never `python3` or `pip`. Tests: `uv run pytest`,
  which runs every unit and end-to-end test. Run it before calling any change finished.
- Never commit or print `client_secrets.json`, `.local/`, `runs/` or `clips/`.
- Never put anything that identifies the channel in a committed file or commit
  message: its name or ID, links to its videos, source video links, or clip
  titles. Record those in `.local/notes.md` and keep the status here general.
- Never edit or delete files in `runs/` by hand. They prevent double posting.
- Work in the main checkout, not a worktree: `client_secrets.json` is untracked
  and would be missing there.

## Other documents

`docs/changes/analytics-dashboard/intent.md` is current: it says what the
dashboard should do. Its design is in this document, which adds the user's later
answers and wins where the two differ. `plan.md` beside it gives the order of the
build, its risks and its tests.

The rest are history, kept for the reasoning behind the decisions. Where they
differ from this document, this one is right.

- `docs/changes/initial setup/intent.md`: the original request
- `docs/superpowers/specs/2026-12-30-link-to-shorts-design.md`: approved design
- `docs/superpowers/plans/2026-12-30-link-to-shorts.md`: build plan. Task 7 is
  the live check listed under "Next steps"
