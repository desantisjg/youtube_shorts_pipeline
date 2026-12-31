# Link to Shorts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give Claude Code a video link and get finished shorts live on YouTube with no manual steps in between.

**Architecture:** A `link-to-shorts` skill tells Claude how to run the existing clipping skill, check clips, write titles and post. A small Python program, `yt-shorts`, owns everything that must not go wrong: run records, clip checks, the remembered channel and the upload. The skill only reaches YouTube through that program.

**Tech Stack:** Python 3.12, uv, google-api-python-client, google-auth-oauthlib, opencv-python-headless, pytest.

**Spec:** `docs/superpowers/specs/2026-12-30-link-to-shorts-design.md`

## Global Constraints

- Always `uv run` and `uv add`; never `python3` or `pip`.
- Do not modify `.claude/skills/clipping-youtube-shorts/`.
- Never commit or print `client_secrets.json`, `.local/`, `runs/` or `clips/`.
- Work in the main checkout, not a worktree: `client_secrets.json` is untracked and would be missing there.
- Tests never contact YouTube or download anything.
- Vertical means height greater than width. Length must be under 60 seconds.
- Title: 1 to 100 characters. Description: up to 5,000. Neither may contain `<` or `>`.
- Every upload sets `privacyStatus` explicitly, `selfDeclaredMadeForKids: false` and `containsSyntheticMedia: false`.
- Clip states are exactly `ready`, `uploading`, `posted`, `held`.
- Every error a user can cause is a `ShortsError` with a message saying what to do next.
- End commit messages with the attribution trailer your session specifies.

## Review Focus

1. The same video given as a different link form (`youtu.be`, `?si=`, `&t=`) must find the same run record. Test in Task 1.
2. A damaged run record must stop the run, not read as empty, which would allow reposting. Test in Task 1.
3. An expired Everygen link that returns a web page must be refused with nothing recorded. Tests in Tasks 2 and 5.
4. Signing in again and picking a different channel by accident must be refused, keeping the old sign-in. Test in Task 3.
5. YouTube making a video private when public was requested must be reported, not called live. Tests in Tasks 4 and 5.

## Files

| File | Responsibility |
|---|---|
| `src/yt_shorts/__init__.py` | `ShortsError` only |
| `src/yt_shorts/records.py` | Run records, link matching, overlap rule |
| `src/yt_shorts/media.py` | Fetching clips; video, title and description checks |
| `src/yt_shorts/account.py` | Google sign-in and the remembered channel |
| `src/yt_shorts/upload.py` | Uploading, retrying, asking YouTube what happened |
| `src/yt_shorts/cli.py` | Commands joining the above |
| `.claude/skills/link-to-shorts/SKILL.md` | What Claude does with a link |

Local, git-ignored: `.local/token.json`, `.local/channel.json`, `runs/<source key>.json`, `clips/<source key>-<number>.mp4`.

---

### Task 1: Repository, package and run records

**Files:**
- Create: `.gitignore`, `pyproject.toml` (by `uv init`), `src/yt_shorts/__init__.py`, `src/yt_shorts/records.py`
- Test: `tests/test_records.py`

**Interfaces:**
- Produces:
  - `yt_shorts.ShortsError(Exception)`
  - `Clip` dataclass: `number: int, start: float, end: float, title: str, description: str, file: str | None, state: str, reason: str | None = None, video_id: str | None = None, url: str | None = None`
  - `Run` dataclass: `source_url: str, source_key: str, clips: list[Clip]`; methods `next_number() -> int`, `get(number: int) -> Clip` (raises `ShortsError` if absent)
  - `source_key(url: str) -> str`
  - `load_run(runs_dir: Path, source_url: str) -> Run`
  - `save_run(runs_dir: Path, run: Run) -> None`
  - `overlapping(run: Run, start: float, end: float, states: set[str], ignore: int | None = None) -> list[Clip]`

- [ ] **Step 1: Create the repository with secrets excluded first**

Write `.gitignore` containing `client_secrets.json`, `.local/`, `runs/`, `clips/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.claude/settings.local.json`, `.DS_Store`. Then:

```bash
git init -b main
git check-ignore client_secrets.json .claude/settings.local.json
```

Expected: both paths printed. Stop if either is missing.

- [ ] **Step 2: Commit the existing files, then branch**

```bash
git add .gitignore .mcp.json docs .claude/skills
git status --short
git commit -m "Add project docs and clipping skill"
git switch -c link-to-shorts
```

Expected: `git status` lists no secrets.

- [ ] **Step 3: Create the package**

```bash
uv init --package --name yt-shorts --python 3.12 --vcs none .
uv add google-api-python-client google-auth-oauthlib opencv-python-headless
uv add --dev pytest
```

Set the script entry in `pyproject.toml` to `yt-shorts = "yt_shorts.cli:main"`. Replace the contents of `__init__.py` with `ShortsError`.

- [ ] **Step 4: Write the failing tests**

```python
@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://youtu.be/dQw4w9WgXcQ?si=abc&t=42",
    "https://m.youtube.com/watch?app=desktop&v=dQw4w9WgXcQ&list=PL1",
    "https://www.youtube.com/live/dQw4w9WgXcQ",
    "https://www.youtube.com/shorts/dQw4w9WgXcQ",
])
def test_all_youtube_link_forms_share_a_key(url):
    assert source_key(url) == "youtube-dQw4w9WgXcQ"

def test_other_sites_ignore_time_but_keep_identity():
    a = source_key("https://www.twitch.tv/videos/123?t=1h")
    assert a == source_key("https://www.twitch.tv/videos/123")
    assert a != source_key("https://www.twitch.tv/videos/124")
    assert source_key("https://www.facebook.com/watch?v=1") != source_key("https://www.facebook.com/watch?v=2")

def test_not_a_link_is_refused():
    with pytest.raises(ShortsError): source_key("my video")

def test_missing_record_is_empty_and_saved_record_round_trips(tmp_path):
    run = load_run(tmp_path, URL)
    assert run.clips == [] and run.next_number() == 1
    run.clips.append(CLIP)            # a ready clip, 10.0 to 40.0
    save_run(tmp_path, run)
    assert load_run(tmp_path, URL) == run
    assert run.next_number() == 2

def test_damaged_record_stops_and_is_left_alone(tmp_path):
    path = tmp_path / "youtube-dQw4w9WgXcQ.json"
    path.write_text('{"clips": [')
    with pytest.raises(ShortsError, match="youtube-dQw4w9WgXcQ.json"): load_run(tmp_path, URL)
    assert path.read_text() == '{"clips": ['

@pytest.mark.parametrize("start,end,hit", [(39, 60, True), (0, 11, True), (20, 25, True), (40, 60, False), (0, 10, False)])
def test_overlap(start, end, hit):    # one posted clip, 10.0 to 40.0
    assert bool(overlapping(RUN, start, end, {"posted"})) is hit

def test_overlap_respects_states_and_ignore():
    assert overlapping(RUN, 10, 40, {"ready"}) == []
    assert overlapping(RUN, 10, 40, {"posted"}, ignore=1) == []
```

- [ ] **Step 5: Run** `uv run pytest tests/test_records.py -v`. Expected: FAIL on import.

- [ ] **Step 6: Implement `records.py`**

- Keys for other sites: `<host>-<first 12 hex of sha1(host + path + query)>`, with the query sorted after dropping `t`, `start`, `si`, `feature` and `utm_*`.
- `save_run` creates the folder, writes a temporary file beside the target, then `os.replace`, so a crash never leaves half a record.
- Records are indented JSON, readable by hand.

- [ ] **Step 7: Run the tests.** Expected: PASS.

- [ ] **Step 8: Commit** `pyproject.toml uv.lock .python-version README.md src tests` with "Add package and run records".

---

### Task 2: Fetching and checking clips

**Files:**
- Create: `src/yt_shorts/media.py`, `tests/conftest.py`
- Test: `tests/test_media.py`

**Interfaces:**
- Consumes: `ShortsError`
- Produces:
  - `check_text(title: str, description: str) -> None`
  - `check_video(path: Path) -> None`
  - `fetch_clip(clip: str, dest: Path, *, opener=urllib.request.urlopen) -> Path`
  - Fixture `make_video(name="clip.mp4", w=90, h=160, seconds=5) -> Path`

- [ ] **Step 1: Write the `make_video` fixture.** `cv2.VideoWriter`, codec `mp4v`, 10 fps, black frames, in `tmp_path`.

- [ ] **Step 2: Write the failing tests**

```python
def test_good_text_passes():
    check_text("x" * 100, "y" * 5000)

@pytest.mark.parametrize("title,description", [
    ("", "ok"), ("   ", "ok"), ("x" * 101, "ok"), ("a < b", "ok"), ("ok", "y" * 5001), ("ok", "a > b")])
def test_bad_text_is_refused(title, description):
    with pytest.raises(ShortsError): check_text(title, description)

def test_vertical_short_video_passes(make_video):
    check_video(make_video(seconds=59))

@pytest.mark.parametrize("kw,word", [
    ({"w": 160, "h": 90}, "vertical"), ({"w": 90, "h": 90}, "vertical"), ({"seconds": 60}, "60 seconds")])
def test_bad_video_is_refused(make_video, kw, word):
    with pytest.raises(ShortsError, match=word): check_video(make_video(**kw))

def test_web_page_instead_of_video_is_refused(tmp_path):
    page = tmp_path / "clip.mp4"; page.write_text("<html>expired</html>")
    with pytest.raises(ShortsError, match="not a readable video"): check_video(page)

def test_link_is_downloaded(tmp_path):
    out = fetch_clip("https://cdn.example/a.mp4", tmp_path / "clips/a.mp4", opener=lambda *a, **k: io.BytesIO(b"data"))
    assert out.read_bytes() == b"data"

def test_local_file_is_copied_and_original_kept(make_video, tmp_path):
    src = make_video()
    out = fetch_clip(str(src), tmp_path / "clips/a.mp4")
    assert out.read_bytes() == src.read_bytes() and src.exists()

@pytest.mark.parametrize("clip", ["http://cdn.example/a.mp4", "ftp://x/a.mp4", "/no/such/file.mp4"])
def test_unusable_clip_is_refused(clip, tmp_path):
    with pytest.raises(ShortsError): fetch_clip(clip, tmp_path / "a.mp4")

def test_failed_download_leaves_nothing_behind(tmp_path):
    def fail(*a, **k): raise urllib.error.URLError("gone")
    with pytest.raises(ShortsError): fetch_clip("https://cdn.example/a.mp4", tmp_path / "a.mp4", opener=fail)
    assert list(tmp_path.iterdir()) == []
```

- [ ] **Step 3: Run** `uv run pytest tests/test_media.py -v`. Expected: FAIL on import.

- [ ] **Step 4: Implement `media.py`.** Length is frame count divided by fps; zero for either means "not a readable video". Download to `<dest>.part`, then rename. Send `User-Agent: Mozilla/5.0` and nothing identifying. Use a 60-second timeout.

- [ ] **Step 5: Run the tests.** Expected: PASS.

- [ ] **Step 6: Commit** with "Add clip fetching and checks".

---

### Task 3: Sign-in and the remembered channel

**Files:**
- Create: `src/yt_shorts/account.py`
- Modify: `tests/conftest.py`
- Test: `tests/test_account.py`

**Interfaces:**
- Consumes: `ShortsError`
- Produces:
  - `SCOPES`: `https://www.googleapis.com/auth/youtube.upload` and `https://www.googleapis.com/auth/youtube.readonly`
  - `Channel` frozen dataclass: `id: str, title: str`
  - `browser_flow(secrets: Path) -> Credentials`
  - `build_service(creds) -> Resource`
  - `sign_in(secrets: Path, local: Path, *, change_channel: bool = False, flow=browser_flow, build=build_service) -> Channel`
  - `connect(local: Path) -> Resource`
  - `get_channel(service) -> Channel`
  - `require_channel(service, local: Path) -> Channel`
  - Fixture `youtube(*replies) -> tuple[service, http]` and helper `reply(body=None, status=200, **headers)`

- [ ] **Step 1: Write the `youtube` fixture.** `HttpMockSequence(list(replies))` passed to `build("youtube", "v3", http=http, static_discovery=True)`. Static discovery keeps it offline. `http.request_sequence` holds `(uri, method, body, headers)` for assertions.

- [ ] **Step 2: Write the failing tests**

`MINE` is a `channels.list` reply for id `UC1`, title `My Channel`. `OTHER` is the same for `UC2`. `FakeCreds.to_json()` returns the text it was built with.

```python
def test_first_sign_in_remembers_channel(tmp_path, youtube):
    ch = sign_in(SECRETS, tmp_path, flow=lambda s: FakeCreds("one"), build=lambda c: youtube(MINE)[0])
    assert ch == Channel("UC1", "My Channel")
    assert (tmp_path / "token.json").read_text() == "one"
    assert (tmp_path / "token.json").stat().st_mode & 0o777 == 0o600
    require_channel(youtube(MINE)[0], tmp_path)

def test_signing_in_to_another_channel_is_refused_and_keeps_old_token(tmp_path, youtube):
    sign_in(SECRETS, tmp_path, flow=lambda s: FakeCreds("one"), build=lambda c: youtube(MINE)[0])
    with pytest.raises(ShortsError, match="--change-channel"):
        sign_in(SECRETS, tmp_path, flow=lambda s: FakeCreds("two"), build=lambda c: youtube(OTHER)[0])
    assert (tmp_path / "token.json").read_text() == "one"

def test_change_channel_is_allowed_when_asked(tmp_path, youtube):
    sign_in(SECRETS, tmp_path, flow=lambda s: FakeCreds("one"), build=lambda c: youtube(MINE)[0])
    ch = sign_in(SECRETS, tmp_path, change_channel=True, flow=lambda s: FakeCreds("two"), build=lambda c: youtube(OTHER)[0])
    assert ch.id == "UC2"
    require_channel(youtube(OTHER)[0], tmp_path)

def test_upload_channel_must_match(tmp_path, youtube):
    sign_in(SECRETS, tmp_path, flow=lambda s: FakeCreds("one"), build=lambda c: youtube(MINE)[0])
    with pytest.raises(ShortsError, match="My Channel"): require_channel(youtube(OTHER)[0], tmp_path)

def test_account_without_channel(youtube):
    with pytest.raises(ShortsError, match="no YouTube channel"): get_channel(youtube(reply({"items": []}))[0])

def test_never_signed_in(tmp_path):
    with pytest.raises(ShortsError, match="yt-shorts sign-in"): connect(tmp_path)

def test_expired_sign_in_says_to_sign_in_again(tmp_path, monkeypatch):
    # an expired token.json whose refresh raises google.auth.exceptions.RefreshError
    with pytest.raises(ShortsError, match="yt-shorts sign-in"): connect(tmp_path)
```

- [ ] **Step 3: Run** `uv run pytest tests/test_account.py -v`. Expected: FAIL on import.

- [ ] **Step 4: Implement `account.py`**

- `browser_flow`: `InstalledAppFlow.from_client_secrets_file(...).run_local_server(port=0)`.
- `sign_in`: get the channel before writing anything. Write the token, then `channel.json`.
- `connect`: load the token, refresh it if it isn't valid, save the refreshed token at mode 0600.
- A 403 from `get_channel` becomes a `ShortsError` naming the two likely causes: a permission box left unticked at sign-in, or the YouTube Data API not enabled in Google Cloud.

- [ ] **Step 5: Run the tests.** Expected: PASS.

- [ ] **Step 6: Commit** with "Add Google sign-in with remembered channel".

---

### Task 4: Uploading

**Files:**
- Create: `src/yt_shorts/upload.py`
- Test: `tests/test_upload.py`

**Interfaces:**
- Consumes: `ShortsError`; fixtures `youtube`, `reply`, `make_video`
- Produces:
  - `UploadRefused(ShortsError)`: the video is definitely not on YouTube
  - `UploadUncertain(ShortsError)`: it might be
  - `upload_video(service, path: Path, title: str, description: str, privacy: str, *, sleep=time.sleep) -> str` (the video ID)
  - `Outcome` frozen dataclass: `status: str, privacy: str | None, reason: str | None`, status one of `accepted`, `processing`, `rejected`, `unknown`
  - `check_outcome(service, video_id: str, *, attempts: int = 20, wait: float = 15, sleep=time.sleep) -> Outcome`

- [ ] **Step 1: Write the failing tests**

`START = reply(location="http://up.example/1")`, `DONE = reply({"id": "abc"})`. `send` calls `upload_video` with a `make_video` clip, title `T`, description `D`, `public`, and a no-op sleep.

```python
def test_upload_sends_the_required_settings(youtube, send):
    service, http = youtube(START, DONE)
    assert send(service) == "abc"
    assert json.loads(http.request_sequence[0][2]) == {
        "snippet": {"title": "T", "description": "D"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}}

def test_server_error_resumes_the_same_upload(youtube, send):
    service, http = youtube(START, reply(status=503), reply(status=308), DONE)
    assert send(service) == "abc"
    assert [r[1] for r in http.request_sequence].count("POST") == 1

def test_lost_reply_is_recovered_without_a_second_upload(youtube, send):
    service, http = youtube(START, reply(status=503), DONE)
    assert send(service) == "abc"
    assert [r[1] for r in http.request_sequence].count("POST") == 1

def test_quota_refusal_is_definite_and_not_retried(youtube, send):
    service, http = youtube(reply(QUOTA_ERROR, status=403))
    with pytest.raises(UploadRefused, match="quota"): send(service)
    assert len(http.request_sequence) == 1

def test_never_getting_started_is_definite(youtube, send):
    with pytest.raises(UploadRefused): send(youtube(*[reply(status=503)] * 11)[0])

def test_giving_up_midway_is_uncertain(youtube, send):
    with pytest.raises(UploadUncertain): send(youtube(START, *[reply(status=503)] * 11)[0])

def test_refusal_after_an_earlier_error_is_uncertain(youtube, send):
    with pytest.raises(UploadUncertain): send(youtube(START, reply(status=503), reply(status=404))[0])

@pytest.mark.parametrize("status,expected", [
    ({"uploadStatus": "processed", "privacyStatus": "public"}, Outcome("accepted", "public", None)),
    ({"uploadStatus": "processed", "privacyStatus": "private"}, Outcome("accepted", "private", None)),
    ({"uploadStatus": "rejected", "rejectionReason": "duplicate", "privacyStatus": "public"}, Outcome("rejected", "public", "duplicate")),
    ({"uploadStatus": "failed", "failureReason": "codec", "privacyStatus": "public"}, Outcome("rejected", "public", "codec")),
])
def test_outcomes(youtube, status, expected):
    assert check_outcome(youtube(reply({"items": [{"status": status}]}))[0], "abc", sleep=NOOP) == expected

def test_outcome_waits_then_reports_processing(youtube):
    busy = reply({"items": [{"status": {"uploadStatus": "uploaded", "privacyStatus": "public"}}]})
    assert check_outcome(youtube(busy, busy)[0], "abc", attempts=2, sleep=NOOP).status == "processing"

def test_failing_to_check_is_unknown_not_an_error(youtube):
    assert check_outcome(youtube(reply(status=500))[0], "abc", attempts=1, sleep=NOOP).status == "unknown"
```

- [ ] **Step 2: Run** `uv run pytest tests/test_upload.py -v`. Expected: FAIL on import.

- [ ] **Step 3: Implement `upload.py`**

- `MediaFileUpload(path, mimetype="video/mp4", chunksize=5 * 1024 * 1024, resumable=True)`, looping on `next_chunk()`. Do not use its `num_retries`: it resends without asking YouTube what already arrived.
- Retry HTTP 500, 502, 503, 504, `httplib2.HttpLib2Error`, `http.client.HTTPException` and `OSError`, up to 10 retries, sleeping `random() * min(2 ** retry, 60)`.
- Raise `UploadRefused` if `request.resumable_uri is None`, or on any other HTTP error with no earlier error since the upload session began. Otherwise raise `UploadUncertain`.
- `check_outcome`: `videos().list(part="status", id=video_id)`. An empty list counts as not known yet.

- [ ] **Step 4: Run the tests.** Expected: PASS.

- [ ] **Step 5: Commit** with "Add resumable upload and outcome check".

---

### Task 5: Commands

**Files:**
- Create: `src/yt_shorts/cli.py`
- Modify: `README.md`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: everything above
- Produces: `main(argv: list[str] | None = None, *, root: Path = PROJECT_ROOT, connect=account.connect, sleep=time.sleep) -> int`, with `PROJECT_ROOT` two folders above the package. Returns 0 on success; prints `error: ...` to stderr and returns 1 on `ShortsError`.

| Command | Does |
|---|---|
| `sign-in [--change-channel]` | Signs in, prints the channel name |
| `show --source URL` | Prints number, state, times, title, then link or reason, one line per clip. `no record yet` if none |
| `add FILE` | Checks and records a clip as `ready`, prints its number |
| `hold FILE` | Records a clip as `held` with a reason |
| `upload --source URL --clip N [--private]` | Uploads one `ready` clip |
| `resolve --source URL --clip N (--live URL \| --not-live)` | Settles a clip left in `uploading`: to `posted` or back to `ready` |

`add` and `hold` read JSON so that `$`, quotes and apostrophes in titles never pass through the shell. `add` fields: `source, start, end, title, description, clip`. `hold` fields: `source, start, end, title, reason`. A missing field or `end <= start` is a `ShortsError` naming the field.

- [ ] **Step 1: Write the failing tests**

`run_cli(*args, replies=())` calls `main` with `root=tmp_path`, a no-op sleep and a `connect` that returns `youtube(*replies)`. `.local/channel.json` is already set to `UC1`. `MINE`, `START`, `DONE` and `LIVE` (processed, public) are the replies from Tasks 3 and 4.

```python
def test_add_then_upload_posts_publicly(cli, clip_json):
    assert cli("add", clip_json()) == 0
    assert cli("upload", "--source", URL, "--clip", "1", replies=(MINE, START, DONE, LIVE)) == 0
    clip = record().clips[0]
    assert (clip.state, clip.video_id, clip.url) == ("posted", "abc", "https://www.youtube.com/shorts/abc")
    assert sent_body()["status"]["privacyStatus"] == "public"

def test_private_flag(cli, clip_json): ...          # sent privacyStatus == "private"
def test_title_survives_untouched(cli, clip_json):  # title: It's $500 "off" `now`
    ...                                             # sent snippet.title is identical

def test_add_refuses_page_instead_of_video_and_records_nothing(cli, clip_json, html_file):
    assert cli("add", clip_json(clip=str(html_file))) == 1
    assert record().clips == [] and list((root / "clips").glob("*")) == []

@pytest.mark.parametrize("state", ["ready", "uploading", "posted"])
def test_add_refuses_overlap(state): ...            # returns 1, record unchanged
def test_add_allows_overlap_with_held(): ...        # returns 0

@pytest.mark.parametrize("state", ["uploading", "posted", "held"])
def test_only_ready_clips_upload(state): ...        # returns 1, no request sent

def test_wrong_channel_sends_nothing(cli):          # replies=(OTHER,)
    ...                                             # returns 1, one request sent, clip still ready

def test_state_is_uploading_before_the_first_byte(): ...  # read the record from inside a patched upload_video
def test_refused_upload_goes_back_to_ready(): ...         # UploadRefused
def test_uncertain_upload_stays_uploading(capsys): ...    # UploadUncertain; stderr mentions YouTube Studio and resolve
def test_posted_is_saved_before_checking_outcome(): ...   # read the record from inside a patched check_outcome
def test_rejected_video_becomes_held(): ...               # reason == "YouTube rejected it: duplicate", returns 1
def test_unexpected_private_is_reported(capsys): ...      # public asked, private returned: output has "private", not "live"
def test_resolve_live_and_not_live(): ...                 # posted with the link; ready; refused unless uploading
def test_hold_records_reason(): ...                       # held, reason kept, shown by show
```

Write each `...` body to assert exactly what its comment states.

- [ ] **Step 2: Run** `uv run pytest tests/test_cli.py -v`. Expected: FAIL on import.

- [ ] **Step 3: Implement `cli.py`**

`upload` runs in this order, and the order is the safety property:

1. Load the record; the clip must be `ready`.
2. Repeat `check_text`, `check_video` and the overlap check against `uploading` and `posted`.
3. Connect and `require_channel`.
4. Save as `uploading`.
5. `upload_video`. On `UploadRefused`, save as `ready`. On `UploadUncertain`, or anything unexpected, leave it.
6. Save as `posted` with the ID and link.
7. `check_outcome`, then print one of:
   - `live: <url>`
   - `posted: <url> (YouTube is still processing it)`
   - `posted: <url> (could not confirm its status)`
   - `posted: <url> (private)` when `--private` was given
   - `warning: <url> is private, but public was requested`

- [ ] **Step 4: Run** `uv run pytest -v`. Expected: every test passes.

- [ ] **Step 5: Write `README.md`.** The three setup steps from the spec, the command table above, and how to run the tests.

- [ ] **Step 6: Commit** with "Add yt-shorts commands".

---

### Task 6: The `link-to-shorts` skill

**Files:**
- Create: `.claude/skills/link-to-shorts/SKILL.md`

**Interfaces:**
- Consumes: the Task 5 commands and the `clipping-youtube-shorts` skill

- [ ] **Step 1: Write the skill with this text**

````markdown
---
name: link-to-shorts
description: Use when the user gives a video link and wants shorts made and posted to their YouTube channel, or wants to resume, check or finish an earlier posting run.
---

# Link to Shorts

Turn one video link into public shorts. The user chose fully automatic posting:
do not ask for approval before uploading. Because nobody else looks first, a
clip with a known problem is held, never posted.

Run commands from the project root. Only touch run records through `yt-shorts`.

## Workflow

1. **Check the record.** `uv run yt-shorts show --source URL`.
   - `uploading`: may already be live. Do not upload it. Put it in the report.
   - `ready`: upload these first.
   - Target is five clips, or the number the user asked for. If `posted` plus
     `held` already reaches it, report that and stop. Otherwise make only the
     difference, from different moments.
2. **Make the clips.** Follow `clipping-youtube-shorts` through export, passing
   the number needed as `maxClips`. Where it says to tell the user about an
   unverified word, cut the word or hold the clip instead.
3. **Check each clip** against the list below. One fix attempt, then hold.
4. **Write the title and description.**
5. **Record it.** Write a JSON file in the scratchpad and run
   `uv run yt-shorts add FILE`. Fields: `source`, `start`, `end` (seconds in the
   source video), `title`, `description`, `clip` (Everygen video link or file).
   To hold: `uv run yt-shorts hold FILE` with `source`, `start`, `end`, `title`,
   `reason`.
6. **Upload** each recorded clip, one at a time, with a 10-minute timeout:
   `uv run yt-shorts upload --source URL --clip N`.
7. **Report.**

## Checks

- Every caption word is verified, especially names and game terms.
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
| Overlaps an earlier clip | Pick a different moment. Do not adjust the times to get past it |
| Wrong channel | Stop the run and tell the user. Never pass `--change-channel` yourself |
| Quota or upload limit | Stop uploading. Clips stay `ready`; the same link resumes them later |
| Everygen is out of credits | Post what is finished, then report |

## Report

One table: title, length, and the YouTube link or the reason it was held. Then
list anything still `uploading`, and any warning the program printed.
````

- [ ] **Step 2: Check the commands.** Run `uv run yt-shorts --help` and `--help` for each subcommand. Expected: every command and option in the skill exists with that spelling.

- [ ] **Step 3: Commit** with "Add link-to-shorts skill".

---

### Task 7: Live check with the user

Needs the user present. Nothing goes public until Step 4.

- [ ] **Step 1: Google Cloud setup.** Ask the user to confirm that the YouTube Data API v3 is enabled and the app's publishing status is "In production".

- [ ] **Step 2: Sign in.** The user runs `! uv run yt-shorts sign-in`. Expected: it prints their channel name, and they confirm it is the right one.

- [ ] **Step 3: Private test.** `add` then `upload --private` using an existing short, source `https://example.com/private-test`, start 0, end 21, title `Private test upload`. Expected: `posted: <url> (private)`. The user confirms that it's on the right channel, plays, and shows as a Short. They can delete it in YouTube Studio.

- [ ] **Step 4: First real run.** The user supplies a link; follow `link-to-shorts`. Expected: a report with working public links, and `show` agreeing with it.

- [ ] **Step 5: Run it again with the same link.** Expected: nothing is posted twice.

- [ ] **Step 6: Fix and commit** anything the live run exposed, with a test for each program fix.
