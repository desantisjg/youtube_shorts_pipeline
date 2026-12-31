# Link to Shorts: MVP design

Status: approved 2026-12-30. Extends `docs/intent.md`.

## Intent

Give Claude Code a video link and get finished shorts live on YouTube, with no
manual steps in between. Clipping already works through the
`clipping-youtube-shorts` skill. Titles, descriptions and uploading are the
manual parts this removes.

## Goals

- One message containing a video link is the only input.
- Clips go public with no approval step.
- Each run ends with a report: YouTube links for what was posted, and reasons
  for anything that wasn't.

**Not in the MVP:** scheduling, watching channels, custom thumbnails, analytics,
other platforms, more than one YouTube channel.

**Would count as failure:** posting the same clip twice, posting to the wrong
channel, or posting a clip Claude knew had a problem.

## Approaches

| Approach | Trade-off |
|---|---|
| **1. Claude Code runs the pipeline (chosen)** | Reuses the clipping skill as is. Needs a Claude Code session for each link |
| 2. One terminal command running it in the background | More hands-off, but nobody can step in when a run goes wrong. Can be added later on top of 1 |
| 3. Standalone program | Could run on a server, but the clipping skill's visual judgement would have to be rebuilt in code |

Chosen by the user: approach 1, fully automatic posting.

## What gets built

### 1. A new skill, `link-to-shorts`

The instructions Claude follows for a link:

1. Open the run record for that video, or create one.
2. Follow `clipping-youtube-shorts` to produce up to five clips, or the number
   the user asked for. That skill is not modified.
3. Check each clip. Hold it if any check still fails after one fix attempt.
4. Write a title and description for each clip that passes.
5. Upload each one with the program below.
6. Report what was posted and what was held.

**Checks before posting:** no unverified caption words (cut the words if the
clip still makes sense, otherwise hold it), no stray frames at cuts, face and
captions both visible, vertical, and under 60 seconds.

The 60-second limit is there because YouTube blocks any Short over one minute
that has a copyright claim. Existing clips run 19 to 37 seconds.

**Titles and descriptions:** the title comes from what is actually said in the
clip, with no invented claims. The description is a line or two plus a link to
the source video.

### 2. An upload program

A small Python program run with `uv`, using the YouTube Data API v3. It has two
commands:

- **Sign in** (once): opens the browser, then shows which channel was connected
  and remembers it.
- **Upload**: takes a clip (Everygen link or local file), title, description and
  source details. It uploads the clip, updates the run record and prints the
  YouTube link.

Rules the program enforces itself, so they don't depend on Claude remembering:

- Refuses to upload to any channel other than the one remembered at sign-in.
- Refuses a clip that overlaps one already posted from the same source video.
- Refuses files that aren't vertical or run 60 seconds or longer.
- Refuses titles over 100 characters, descriptions over 5,000, or either
  containing `<` or `>`.
- Always sets visibility explicitly. Public is the normal setting; private is
  available for testing.
- Retries network errors and YouTube server errors, resuming the same upload.
  Stops on anything else and shows YouTube's message.
- Afterwards, checks whether YouTube accepted or rejected the video.

Every upload is marked "not made for kids" and "no synthetic media", and uses
YouTube's default subscriber notifications.

### 3. Run records

One file per source video, listing each clip's start and end time, title, state
and YouTube link. States: `ready`, `uploading`, `posted`, `held`.

If a run stops partway, giving Claude the same link continues from the record.
A clip left in `uploading` might already be live, so it is reported for the user
to check and never re-uploaded automatically.

## Setup the user does once

1. In Google Cloud, confirm the YouTube Data API v3 is enabled for the project.
2. Set the Google app's publishing status to "In production". In "Testing", the
   sign-in expires every 7 days.
3. Run the sign-in command and pick the right channel. Google may warn that the
   app is unverified, which is expected for a personal app.

## How we'll know it works

1. Automated tests cover every rule above without contacting YouTube.
2. One existing short is uploaded as **private**, and the user confirms it is on
   the right channel and looks right.
3. One real link goes all the way through to public shorts.

## Decided on the user's behalf

- Up to five clips per video, matching the last batch.
- Clips that fail a check are held, not posted.
- Descriptions link back to the source video.
- The program asks Google for upload access plus read-only access. Read-only is
  what lets it confirm the channel and check whether a video was rejected. It
  cannot edit or delete videos.
- The project folder becomes a git repository. The Google credentials, sign-in
  token, downloaded clips and run records are excluded from it.

## Left to the builder

File layout, command names, run record format, retry timing, and how video size
and length are read.

## Known limits

- Finding clips takes time: about 15 to 35 minutes for a one-hour video, before
  editing.
- YouTube allows 100 uploads a day by default.
- The program cannot tell whether the user has the rights to a source video.
