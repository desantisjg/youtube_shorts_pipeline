# Agent guide

**Read `docs/spec.md` before doing anything in this project.** It is the
authority on the current status, the decisions made so far, the next steps and
the working rules.

- If another document disagrees with `docs/spec.md`, follow `docs/spec.md`.
  Everything else in `docs/` is history.
- When your work changes the status or a decision, update `docs/spec.md` in the
  same change, including its "Last updated" date.
- This project posts publicly to a real YouTube channel. Check "Current status"
  in `docs/spec.md` before running any upload.
- After completing work, ensure you are updating spec.md
- Run `uv run pytest` before calling any change finished. It runs every unit and
  end-to-end test, and fails if any of them fail. The tests never contact
  YouTube. The end-to-end ones need a browser, downloaded once with
  `uv run playwright install --only-shell chromium`.
