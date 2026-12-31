# Analytics Dashboard MVP

## Problem

We are posting videos to YouTube, but we have no way to monitor how they
perform.

## Proposed Solution

An analytics dashboard for one person, running on their own computer. It should
feel sharp, modern and professional, and be a pleasure to use.

At a glance, it should answer two questions:

1. Is the channel growing?
2. Which shorts do best?

It covers every video on the channel, however it was uploaded, and shows real
data only.

### Dashboard Metrics

**All-time totals:** views, engaged views, likes, comments, watch time (hours),
subscribers, and average views per video. Comments are counted, not displayed.

**Growth:** one views chart that switches between weekly and monthly. Views and
subscribers gained are compared with the previous week or month, using complete
periods only.

**Videos:** a sortable table of every video with its views, likes, comments and
watch time.

### Where the data comes from

| Source | Used for | How current |
|---|---|---|
| YouTube Data API v3 | Views, likes, comments, total subscribers, list of videos | Current |
| YouTube Analytics API | Watch time, engaged views, subscribers gained, weekly and monthly history | About 2 to 3 days behind |

We are not using the YouTube Reporting API. It delivers daily files, takes up to
48 hours to produce the first one, only goes back 30 days before setup, and has
no subscriber total.

- Each figure is as current as YouTube allows. Delayed figures show the date they
  run to.
- Total views will therefore not exactly equal the weekly views added up. The
  dashboard says so.
- "Views" counts every time a video starts playing. "Engaged views" counts only
  those that continue past the first frame, or that someone clicked or tapped to
  play. The dashboard explains the difference.
- YouTube rounds the subscriber total down to three significant figures, so it is
  only exact below 1,000.
- YouTube's days run on Pacific time. Weeks are added up from daily figures and
  run Monday to Sunday.

### Refreshing

The dashboard gets new figures when it is opened and when Refresh is pressed. If
YouTube can't be reached, it shows the last saved figures and their date.

### Signing in

The dashboard has its own read-only sign-in, separate from the one used for
uploads. It can never post anything, and uploading keeps working unchanged. It
must show the same channel that uploads go to.

Before first use, the YouTube Analytics API must be enabled in Google Cloud.

### Privacy

This repo is public. Saved figures and sign-in details are never committed, and
test data is made up, so nothing reveals which channel this is.

## Success Criteria

1. On this computer, one documented command opens the dashboard in a browser. If
   sign-in is needed, it says so and how to do it.
2. The dashboard's figures match YouTube:
   - Automated tests check every calculation against made-up API responses,
     without contacting YouTube.
   - The user compares the real dashboard with YouTube Studio once, using the
     same dates, all at least three days old.
3. The two questions above can be answered from the first screen without
   changing any settings.
4. Uploading works exactly as before, and its existing tests still pass.

## Not in this MVP

Sample data, a guided setup for other people or computers, a date range picker,
a filter for shorts posted by this tool, reading or replying to comments,
revenue, background collection, and more than one channel.
