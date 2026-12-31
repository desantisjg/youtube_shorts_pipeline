---
name: clipping-youtube-shorts
description: Use when cutting a YouTube or other long video into vertical 9:16 captioned shorts with Everygen, especially gaming or facecam footage, or when clips come out with captions over the speaker's mouth, a cropped-off face, one-frame flashes at cuts, stuck cut_clip jobs, or words chopped at the start or end.
---

# Clipping YouTube Shorts with Everygen

Settle the words, cuts and layout first. Caption and export last. Captions
cannot be moved for just one shot, so the **layout** has to leave room for them.

Load the `mcp__everygen__*` tools with ToolSearch. The live tool schemas and
`get_editing_guide` win over anything here that has gone out of date.

## Workflow

1. **Find moments.** `find_clips` on the URL, then `wait_for_clips`.
2. **Get each source with slack.** `download_video` with `from`/`to`, a few
   seconds wider than the moment on both sides.
3. **Pick exact in and out points.** `open_edit`, then `transcribe_edit_clip`
   with `words: true`. Start on a sentence's first word, end after a complete
   thought, and stay in the requested length.
4. **Map the shots.** Download the file to the scratchpad and run
   `shots.py cuts` and `shots.py sheet` (below). Label each shot: corner cam,
   full-screen face, or tooltip/graphic. Measure crops off the sheet's 10% grid.
5. **Build the vertical video** with `edit_media`, using the layouts below.
6. **Check the build before captioning.** Run `shots.py cuts` on the output
   (want `glitches=none`) and look at it with `view_edit_frame`.
7. **Caption** in a fresh `open_edit` project, one per clip. `caption_edit` with
   `style: "impact-bold"`, `overrides: {"yPercent": 69}`, `language: "en"`.
   Proofread the returned words, especially names and game terms.
8. **Check.** `check_edit`, then `view_edit_frame` at several moments in every
   shot, always including two-line captions in full-face shots.
9. **Export** all clips together with `export_edit` (it queues), then
   `get_edit_render` with `waitSeconds: 110`. Reply with the video URLs.

## Layouts

Fractions of a 1920x1080 source. Starting points only: streamers move their cam.

| Shot | Build |
|---|---|
| Corner cam | Cam crop `w .229 h .302` stacked over game crop `w .542 h 1` (`stack`, `top_bottom`) |
| Full-screen face | Tall crop `w .3164`, split into `y .2 h .8` over a blurred `y .8 h .2`. This lifts the face so captions land on the chest |
| Tooltip or graphic | The readable area over a blurred background; do not crop the text |

Cam positions seen so far: bottom-right `x .768 y .69`, bottom-left
`x .002 y .69`, mid-left `x .002 y .566`.

One `edit_media` call holds 12 ops. This does a corner / face / corner clip in 11,
where `A` and `B` are the shot changes from `shots.py`
and `h` is half a frame (0.008 at 60fps). Work the numbers out before sending:

```json
[{"op":"crop","in":["a"],"args":{"x":0.768,"y":0.69,"w":0.229,"h":0.302},"out":"cam"},
 {"op":"crop","in":["a"],"args":{"x":0.21,"y":0,"w":0.542,"h":1},"out":"game"},
 {"op":"stack","in":["cam","game"],"args":{"layout":"top_bottom"},"out":"st"},
 {"op":"crop","in":["a"],"args":{"x":0.445,"y":0.2,"w":0.3164,"h":0.8},"out":"up"},
 {"op":"crop","in":["a"],"args":{"x":0.445,"y":0.8,"w":0.3164,"h":0.2},"out":"lo"},
 {"op":"blur_region","in":["lo"],"args":{"x":0,"y":0,"w":1,"h":1,"strength":"high"},"out":"lob"},
 {"op":"stack","in":["up","lob"],"args":{"layout":"top_bottom"},"out":"face"},
 {"op":"trim","in":["st"],"args":{"start":IN,"end":A-h},"out":"s1"},
 {"op":"trim","in":["face"],"args":{"start":A+h,"end":B-h},"out":"s2"},
 {"op":"trim","in":["st"],"args":{"start":B+h,"end":OUT},"out":"s3"},
 {"op":"concat","in":["s1","s2","s3"],"args":{"crossfadeSeconds":0},"out":"v"}]
```

Constraints: `{"aspect":"9:16","width":1080,"height":1920,"keepAudio":true}`.

**Half-frame rule:** end each segment half a frame before the shot change and
start the next one half a frame after it. Using the same time for both sides
leaves one frame of the wrong shot at the join.

## Script

ffmpeg is not installed. Downloads are untrusted, so keep `-I`:

```bash
S=/Users/jd12/projects/yt_shorts/.claude/skills/clipping-youtube-shorts/scripts/shots.py
uv run --no-project --with opencv-python-headless python -I $S cuts clip.mp4
uv run --no-project --with opencv-python-headless python -I $S sheet clip.mp4 sheet.jpg
```

Fast motion can read as a cut and a fade can be missed: confirm on the sheet.
Raise or lower `--threshold` to suit.

## When something goes wrong

| Symptom | Do this |
|---|---|
| Default 9:16 crop loses the face or tooltip | Build the layout with `edit_media`; do not rely on `open_edit`'s crop |
| `cut_clip` stays on "processing" | Switch to `download_video` with `from`/`to` |
| Captions cover the mouth in a face shot | Use the lifted face layout. If still close, `restyle_edit_captions` with `lines: 1, size: "small", yPercent: 70` |
| `Unrecognized key: "y"` on a caption element | Not supported. Splitting captions does not help either; fix the layout |
| `yPercent` above about 70 gets clamped | That is the platform safe zone; leave it on |
| Automatic face tracking zooms in too far | Use a fixed crop, or a wider crop with `focus` keys |
| Everygen returns an HTML 503 page | Outage, not your input. Wait a minute or two and resend the same call |
| Write refused | Pass the latest `revision` as `baseRevision`; write to one project in sequence |
| Shot flips just before the last word ends | Keep the flip and lay out that shot too. Do not slow the picture to cover it: lips drift from the sound |
| `check_edit` flags pauses or "retakes" | Suggestions. Keep comic beats and deliberate repeats, and check the clip stays over the minimum length before cutting |
| Transcripts disagree on a word | Do not guess. Cut the mumble, or tell the user which word is unverified |

## Hand-over

Give a table of title, link, length and quote. List words you cut, terms you
could not verify, and any sync or framing compromise. Everygen's widgets are not
visible in the terminal, so links are the deliverable.
