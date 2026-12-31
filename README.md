# yt-shorts

Give Claude Code a video link and get finished shorts posted to YouTube.
The `link-to-shorts` skill runs the whole thing; this program does the posting
and makes sure nothing goes out twice or to the wrong channel.

## Set up once

1. In Google Cloud, enable the **YouTube Data API v3** for the project that
   `client_secrets.json` came from.
2. Set the Google app's publishing status to **In production**. In "Testing",
   the sign-in expires every 7 days.
3. Run `uv run yt-shorts sign-in`, tick both permission boxes, and pick the
   channel. Google may warn that the app is unverified; that is expected for a
   personal app.

For the dashboard, also:

4. In the same Google Cloud project, enable the **YouTube Analytics API**.
5. Run `uv run yt-shorts dashboard --sign-in`, tick both permission boxes, and pick
   the same channel. This is a separate sign-in that can only read.

## Use

In Claude Code: `make shorts from <link>`. Clips are posted publicly without
asking. Giving the same link again resumes an unfinished run.

To see how the channel is doing: `uv run yt-shorts dashboard`. It opens in the
browser, gets the latest figures from YouTube, and runs until you press Ctrl+C.

![The dashboard: a headline saying views rose 9% in the week, a chart of views and engaged views, all-time totals, and a table of shorts sorted by views](docs/screenshots/dashboard.png)

The channel and figures in this picture are made up.

## Commands

| Command | Does |
|---|---|
| `sign-in [--change-channel]` | Connects a channel and remembers it |
| `show --source 'URL'` | Lists the clips made from a video |
| `add FILE` | Checks a finished clip and records it as ready |
| `hold FILE` | Records a new clip that should not be posted, with the reason |
| `hold --source 'URL' --clip N --reason 'why'` | Stops a ready clip from being posted |
| `upload --source 'URL' --clip N [--private]` | Posts one ready clip |
| `resolve --source 'URL' --clip N (--live URL \| --not-live)` | Settles an upload that may or may not have finished |
| `dashboard [--sign-in]` | Shows the channel's growth and best shorts. `--sign-in` connects the channel first |

Run each as `uv run yt-shorts ...`. `add` takes a JSON file with `source`,
`start`, `end` (seconds), `title`, `description` and `clip` (an https link or a
file). `hold` takes `source`, `start`, `end`, `title` and `reason`.

Sign-in details and the dashboard's last figures are kept in `.local/`, records in `runs/` and videos in
`clips/`. None of them are committed. Deleting a file in `runs/` makes the
program forget what it posted from that video.

## Tests

`uv run pytest`. They never contact YouTube. The dashboard's page is tested in a real
browser, which has to be downloaded once: `uv run playwright install --only-shell chromium`.
