# Analytics Dashboard MVP: build plan

Written 2026-12-31 from `intent.md` and "Analytics dashboard: MVP design" in
`docs/spec.md`. The design decides what gets built; this plan decides how and in
what order. R1 to R11 are the requirements listed there. No code has been
written yet.

## Files that change

### New: the dashboard

All in `src/yt_shorts/dashboard/`.

| File | What it does |
|---|---|
| `__init__.py` | Empty |
| `figures.py` | Every calculation and every sentence containing a number. Also defines the plain records that `youtube.py` fills in. Contacts nothing, and is told the current time instead of looking it up |
| `youtube.py` | The dashboard's own sign-in, the channel check, and the five requests |
| `server.py` | Serves the page and its figures, runs a refresh, and saves the last figures |
| `page/index.html`, `page/style.css`, `page/page.js` | The chosen mockup, split into three files, with its made-up figures removed |
| `page/figtree.woff2`, `page/Figtree-OFL.txt` | The font, taken out of the mockup, and its license |

`figures.py` returns figures in the same shape as `DATA` in the mockup. The
mockup's drawing and sorting code can then be reused with few changes.

### Changed

| File | Change |
|---|---|
| `src/yt_shorts/account.py` | Permissions, token file and "sign in again" command become options, with today's values as defaults. Loading a sign-in is split from building the YouTube client, because the dashboard needs two clients. A missing or expired sign-in gets its own error type, with the same message. `_remembered` and `_write_private` lose their underscore so the dashboard can use them |
| `src/yt_shorts/cli.py` | Adds `dashboard` and `dashboard --sign-in` |
| `pyproject.toml`, `uv.lock` | Adds Playwright (`pytest-playwright`) for tests only. Done 2026-12-31. The dashboard itself adds no dependencies |
| `README.md` | The command, enabling the Analytics API, and the one-time browser download for tests |
| `docs/spec.md` | Status, test count and what the real read showed |

### New: tests

`tests/dashboard_fakes.py` holds made-up answers and a stand-in for YouTube. The
tests are `test_dashboard_signin.py`, `test_dashboard_figures.py`,
`test_dashboard_youtube.py`, `test_dashboard_server.py` and
`test_dashboard_e2e.py`.

They sit directly in `tests/`. A second `conftest.py` in a subfolder breaks the
existing tests' `from conftest import reply`; this was tried.

### Not touched

`upload.py`, `records.py`, `media.py`, every existing test file including
`conftest.py`, and `.gitignore`, which already covers `.local/`.

## Order of work

Tests are written before the code they check. Each phase is sized to be one
commit and leaves uploading working.

### Phase 0: Before any code (user)

1. Give the go-ahead to build.
2. In Google Cloud, confirm the app is "In production".
3. Be ready to enable the YouTube Analytics API, but wait until phase 1 asks.

### Phase 1: Sign-in and one real read

This comes first because everything else rests on how YouTube really answers.

1. Add the options to `account.py`. Run the existing tests, unedited.
2. Write the dashboard sign-in. It checks the channel against
   `.local/channel.json`, writes only `.local/dashboard-token.json`, and doesn't
   reuse `sign_in`, which would overwrite the upload channel.
3. **User:** sign in through the browser when it opens.
4. Make one Analytics request while the API is still off, to see exactly how
   YouTube refuses. **User:** then enable the API.
5. Make each of the five requests once, with a throwaway script kept out of the
   repo. Raw answers go only in `.local/`.
6. Answer these questions, and record the answers in `docs/spec.md` in general
   terms:

| Question | If the answer is bad |
|---|---|
| Can one request name many videos and return a row for each? | Make one request per video |
| Are days still being processed left out, or returned as zeros? | Work out the "runs to" date another way before building on it |
| Do days before the channel existed come back as zeros? | Start the history at the channel's first day |
| Do engaged views cover dates before April 2025? | Say so beside the all-time total |

**Done when** all four are answered and the upload sign-in files are unchanged.

### Phase 2: Calculations

1. Define the records, and make up a channel whose results match the mockup's
   figures.
2. Weeks, months, complete periods, comparisons and the period in progress.
3. Totals, average, table rows and missing numbers.
4. The sentences: headline, comparisons, 16 November note, "so far", dates.

Rules the design leaves open, settled here:

- **Held steady** means the change rounds to 0%.
- **The 16 November note** shows when the earlier period has any day before 16
  November and the later one has any day from then on. December against November
  therefore gets the note too, because half of November used the old counting.
- **Published dates** use Pacific time, like every other date from YouTube.

**Done when** the made-up channel produces the mockup's numbers and sentences.

### Phase 3: Getting the figures

1. The five requests, in the design's order, stopping at once if the channel is
   wrong.
2. More than 50 videos, more than 200 videos, and none.
3. Sort failures into the kinds the page explains: can't be reached, sign-in
   expired, API not enabled, wrong channel, and anything else with YouTube's
   reason.

**Done when** made-up answers shaped like phase 1's real ones become phase 2's
records.

### Phase 4: Server and command

1. Save and load the last figures: private to the user, replaced all at once,
   ignored if damaged or from another channel. What YouTube returned is saved,
   not the results, so wording such as "today" stays right.
2. Serve a fixed list of files, the figures, and refresh. Only one refresh runs
   at a time.
3. Accept connections from this computer only, and refuse requests that come
   from other websites.
4. Add the command. It picks a free port, opens the browser, and stops on Ctrl+C.
   With no dashboard sign-in it prints the command to run and exits.

**Done when** the command opens a bare page that shows real saved figures.

### Phase 5: The page

Use the `brand` skill for color, and `taste-skill` for layout and wording.

1. Split the mockup into the three files and connect it to the server. Compare it
   with the mockup's screenshot.
2. Refresh, and every message in the design's "when something is wrong" table.
3. Cases the mockup doesn't handle: one period, all zeros, one or two views, no
   16 November line in range, no period in progress, no videos, and missing likes,
   which it labels "Comments are off".
4. Keyboard use, screen reader table and narrow window.

**Done when** the page matches the mockup with the same made-up figures.

### Phase 6: Prove it and hand over

1. Finish the end-to-end tests and run everything.
2. Open the real dashboard and check it by hand.
3. **User:** compare it with YouTube Studio.
4. Update `README.md` and `docs/spec.md`.

**Done when** everything under Proof has passed.

## Risks

| Risk | What would happen | What we do |
|---|---|---|
| Shared sign-in code changes how uploading behaves | Uploads fail, or go to the wrong channel | Defaults stay the same, existing tests pass unedited, and a test confirms the dashboard leaves both upload files untouched |
| Real figures or names reach the public repo | The channel is identified, permanently | Real answers stay in `.local/`. Before each commit, search the changes for the channel's name, ID and video titles. Screenshots in the repo use made-up data |
| YouTube answers differently from its documentation | Rework, or wrong numbers that look right | Phase 1 comes before anything built on those answers |
| Unprocessed days arrive as zeros | The page reports a fall that never happened | Checked in phase 1, then covered by a test |
| The 16 November change makes growth look better than it is | The headline misleads until early February | Engaged views on the same chart, the marked line, and the note rule in phase 2 |
| Very little data breaks the chart | A blank or garbled chart. Running the mockup's chart sums confirmed this for one period and for all zeros | Handled in phase 5, with a browser test for each |
| An expired sign-in looks like a lost connection | The user is told to wait when they need to sign in | Each has its own error type and test |
| A channel with no uploads may get "not found" instead of an empty list | An error instead of "not enough to show yet" | Treat both as no videos |
| Two refreshes at once, such as from two tabs | Mixed-up answers, because Google's library isn't built for sharing | One at a time, with a new connection for each refresh |
| Another website open in the browser contacts the dashboard | It could read private figures | Check where each request was addressed and where it came from; test both |
| The Google app is still in "Testing" | Sign-in expires every 7 days | Phase 0. The page also gives the command to sign in again |
| Playwright's browser is missing, on another computer or after an update | The end-to-end tests can't run | They fail instead of being skipped. `uv run playwright install --only-shell chromium` downloads it. Already done on this computer |

## Proof

`uv run pytest` runs the unit, end-to-end and existing tests. None of them contact
YouTube: any connection beyond this computer fails the test. The clock is fixed,
so results don't depend on the day they run.

### Unit tests

**Sign-in** (`test_dashboard_signin.py`)

| Test | Proves |
|---|---|
| Asks for exactly the two read-only permissions | R9 |
| Saves only `dashboard-token.json`, readable only by the user; upload token and channel file stay byte for byte the same | R9, R11 |
| A different channel is refused and nothing is saved | R9 |
| No upload channel yet: says to run `yt-shorts sign-in` first | R9 |
| Missing, expired or damaged sign-in: gives the dashboard's command, not the upload one | R1 |
| Uploading still uses its own token file and permissions by default | R11 |

**Calculations** (`test_dashboard_figures.py`)

| Test | Proves |
|---|---|
| Weeks run Monday to Sunday, including across a new year | R4 |
| Months of 28, 29, 30 and 31 days | R4 |
| Published dates near midnight Pacific, in summer and winter time | R6 |
| A period is complete on its last day, and not the day before | R5 |
| A missing day between two others counts as zero | R4 |
| Rose, fell and held steady, including a change that rounds to 0% | R2, R5 |
| Earlier number zero: no percentage. No earlier period: says so | R5 |
| Subscribers gained and lost are both compared | R5 |
| The 16 November line and note: before, across and after, by week and month | R4, R5 |
| Period in progress: one day, several days, and none | R4 |
| Totals equal the table added up; subscribers come from the channel | R3 |
| Average with several videos and with none | R3 |
| Minutes become hours | R3, R6 |
| "Not yet" for a new video, 0 for an old one with no row, a dash for a hidden count | R6 |
| Private videos are left out and counted; unlisted ones stay | R6 |
| The made-up channel gives the mockup's numbers and sentences | R3 to R7 |

**Asking YouTube** (`test_dashboard_youtube.py`)

| Test | Proves |
|---|---|
| Sends the five requests with the right dates, metrics and channel | R3 to R6 |
| 51 and 201 videos: every one is asked for once and none is lost | R6 |
| No videos, as an empty list and as "not found" | R6 |
| The last day returned becomes the "runs to" date | R7 |
| Wrong channel: stops after the first request | R9 |
| Offline, expired sign-in, API not enabled, daily limit reached, server error: each gives its own reason | R8 |

**Server and saved figures** (`test_dashboard_server.py`)

| Test | Proves |
|---|---|
| Figures are saved privately and load back the same | R8, R10 |
| A failure at each of the five requests keeps the old file unchanged | R8 |
| Damaged figures, or another channel's, are ignored | R8, R9 |
| Two refreshes at once lead to one set of requests | R8 |
| Listens only on this computer; refuses requests from other sites or addressed to another name | R10 |
| Serves only its listed files, not `.local/` or the sign-in | R10 |
| Git ignores the saved figures and the dashboard token | R10 |

### End-to-end tests

These run the real command, server and page in a real browser. Only YouTube is
replaced, by made-up answers at the network level (`test_dashboard_e2e.py`).

| Test | Proves |
|---|---|
| `yt-shorts dashboard` opens the page and shows the made-up channel's figures | R1, R3 |
| No sign-in: prints the command to run and opens nothing | R1 |
| `--sign-in` signs in, then opens the dashboard | R1, R9 |
| At 1280 by 680, the headline, the chart and the top five shorts show without scrolling | R2 |
| Monthly and back to Weekly changes the headline, comparisons and chart | R4, R5 |
| Table opens by views, sorts by each column both ways, and keeps missing values last | R6 |
| Dates and explanations are present | R7 |
| Refresh shows new figures, and can't be pressed twice while running | R8 |
| Refresh fails: old figures stay, with their date and the reason | R8 |
| First opening while offline: says why there is nothing to show | R8 |
| Expired sign-in, API not enabled and wrong channel each show their message | R8, R9 |
| No videos, one period, all zeros, and one or two views: no broken chart | R2, R4 |
| A title containing code is shown as text and doesn't run | R10 |
| The page requests nothing from the internet | R10 |
| Everything works using only the keyboard | R2, R4, R6 |
| At 600 wide: one column, fewer table columns, no sideways scrolling | Design |

### Existing tests

All 142 pass, with no change to their files (R11). `git diff main -- tests/` shows
only new files.

### Checks by hand

1. **Look of the page:** at 1280 by 680, 1440 by 790 and 600 wide, beside the
   mockup, with a long title, no videos and a failed refresh.
2. **Uploading:** `uv run yt-shorts show` on a past link gives the same answer as
   before. Nothing is uploaded to test this.
3. **The user compares it with YouTube Studio, once:**

| Figure | Compare with |
|---|---|
| One complete week's views, engaged views and subscribers gained, ending at least three days ago | Studio's analytics for the same Monday to Sunday |
| Watch time for three shorts | Studio's analytics from the channel's first day to the dashboard's "runs to" date |
| Views for the same three shorts | The current count in Studio's content list, not its analytics, because the dashboard shows current views |
