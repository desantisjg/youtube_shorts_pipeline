---
name: link-to-shorts
description: Use when the user gives a video link and wants shorts made and posted to their YouTube channel, or wants to resume, check or finish an earlier posting run.
---

# Link to Shorts

Turn one video link into public shorts. The user chose fully automatic posting:
do not ask for approval before uploading. Because nobody else looks first, a
clip with a known problem is held, never posted.

Run commands from the project root, one at a time, with the link in single quotes.
Only touch run records through `yt-shorts`.

## Workflow

1. **Check the record.** `uv run yt-shorts show --source 'URL'`.
   - If the user only asked to check on a run, report what it says and stop here.
     Checking never posts anything.
   - `uploading`: may already be live. Do not upload it. Put it in the report.
   - `ready`: upload these first.
   - Target is five clips, or the number the user asked for. If `posted`,
     `held` and `uploading` together already reach it, report that and stop. Otherwise make only the
     difference, from different moments.
2. **Make the clips.** Follow `clipping-youtube-shorts` through export, passing
   the number needed as `maxClips`. Where it says to tell the user about an
   unverified word, cut the word or hold the clip instead.
3. **Check each clip** against the list below. One fix attempt, then hold.
4. **Write the title and description.**
5. **Record it.** Write a JSON file in the scratchpad and run
   `uv run yt-shorts add FILE`. Fields: `source`, `start`, `end` (seconds in the
   source video), `title`, `description`, `clip` (Everygen video link or file).
   To hold instead: `uv run yt-shorts hold FILE` with `source`, `start`, `end`,
   `title`, `reason`. If a problem turns up after `add`:
   `uv run yt-shorts hold --source 'URL' --clip N --reason 'why'`.
6. **Upload** each recorded clip, one at a time, with a 10-minute timeout:
   `uv run yt-shorts upload --source 'URL' --clip N`.
7. **Report.**

## Checks

- Every caption word is verified, especially names and game terms. Where the
  source mutes a word, the captioner may guess one, often a swear. Hide it with
  `edit_timeline` `captionEdits` (`hidden: true`).
- `shots.py cuts` on the finished file shows `glitches=none`.
- Face and captions are both visible in every shot.
- It starts on a sentence's first word and ends on a complete thought.
- Vertical and under 60 seconds.

## Title and description

- Title: up to 100 characters, taken from what is said in the clip. No claims
  the clip doesn't make, and no words put in someone's mouth.
- Description: one or two plain lines, then `Full video: <source link>`.
- No `<` or `>` in either.

## When something goes wrong

| What you see | Do this |
|---|---|
| Error says to run `yt-shorts sign-in` | Ask the user to run `! uv run yt-shorts sign-in`, then continue |
| Upload "may already be live" | Leave it. Ask the user to check YouTube Studio, then use `resolve` with what they say |
| An upload timed out or was cut off | Run `show` and go by the state it gives. Only `ready` clips may be uploaded |
| "Another yt-shorts command is working" | Wait for that command to finish. Do not start a second one |
| YouTube rejected a clip | It is now `held`. Report YouTube's reason; do not re-export it to try again |
| A record is damaged | Stop and tell the user. Never edit, delete or rebuild a record: clips could be posted twice |
| Overlaps an earlier clip | Pick a different moment. Do not adjust the times to get past it |
| Wrong channel | Stop the run and tell the user. Never pass `--change-channel` yourself |
| Quota or upload limit | Stop uploading. Clips stay `ready`; the same link resumes them later |
| Everygen is out of credits | Post what is finished, then report |

## Report

One table: title, length, and the YouTube link or the reason it was held. Then
list anything still `uploading`, and any warning the program printed.
