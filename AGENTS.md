# AGENTS.md

Guidance for coding agents (any harness) working in this repository.

## What this repo is

Trustify's automated check runner for [`project-lightwell/lightwell-osv`](https://github.com/project-lightwell/lightwell-osv) — a repo we do **not** control. It validates that the data assumptions Trustify builds on are still true of that repo's advisories, and it must do so reliably: it runs on a schedule, survives failures, and surfaces failures as GitHub issues without spamming.

The repo is structured as **shared infrastructure plus checks**. The polling workflow, `state.json` tracking, and issue reporting are shared; individual checks plug into them. Today there is one check (`backport_base_version` must be listed in `versions`); more are expected to be added.

See [README.md](README.md) for the end-to-end run flow.

## Layout

- `.github/workflows/watch.yml` — hourly cron (`17 * * * *`) plus manual dispatch. Top-level `permissions: {}`; the job gets exactly `contents: write` (commit `state.json` back) and `issues: write` (open issues). `concurrency: watch` with `cancel-in-progress: false`.
- `.github/workflows/pr.yml` — PR verification, read-only, never uses `pull_request_target`. Two jobs: fixture tests for the checker, and a `DRY_RUN=1` smoke of `scripts/watch.sh` against a fresh clone of the target repo (throwaway `STATE_FILE` forces the baseline full-check path). PR CI verifies changes; the hourly poll remains the only detection signal.
- `tests/test_backport_base_version.py` — stdlib-only fixture tests for the checker (exit codes 0/1/2 and output lines).
- `scripts/watch.sh` — the runner. Compares the target repo's `main` HEAD against the last-seen SHA in `state.json`; on change it runs the check(s), advances `state.json`, commits and pushes it (even if the check failed), then opens or comments on an issue if anything failed.
- `trustify_tools/check_backport_base_version.py` — the first check. Stdlib-only Python.
- `state.json` — `last_seen_sha` + `checked_at`. Bot-managed; do not hand-edit.
- `.gitignore` — ignores `osv/` (local clone of the target repo) and the dry-run artifacts (`changed-advisories.txt`, `check-output.txt`).

## Invariants that make execution reliable

1. `state.json` advances even when a check fails, so a persistent failure is not re-reported every hour. Never "fix" a failure by rewinding or hand-editing `state.json`.
2. Issue reporting dedups by exact issue title with the label `advisory-check-failure`; a repeat failure comments on the existing issue instead of opening a new one.
3. Detection is hourly polling, not `on: push`, because the target repository is not ours. Do not "modernize" this to a push trigger.
4. The workflow's minimal permissions are deliberate — keep them minimal.

## Prerequisites

- `bash`, `python3` (**stdlib only** — no `pip` installs, no requirements file, no build step), `git`, and `gh` (authenticated) for the issue-reporting path.

## Verifying changes

Run a check directly against a checkout of the target repo:

```sh
git clone https://github.com/project-lightwell/lightwell-osv /tmp/lightwell-osv
python3 trustify_tools/check_backport_base_version.py --dir /tmp/lightwell-osv/advisories -v
```

Exit codes: `0` clean, `1` errors found, `2` usage failure.

Dry-run the full runner without committing state or opening issues:

```sh
DRY_RUN=1 bash scripts/watch.sh /tmp/lightwell-osv
```

`changed-advisories.txt` and `check-output.txt` are written to the repo root and are gitignored — do not commit them.

There is no heavyweight test suite. `tests/test_backport_base_version.py` covers the checker (run it directly, or via the `pr.yml` CI on every PR). The hourly workflow is the detection path, not the test path. Validate check changes by exercising the checker against real advisory data, plus a synthetic bad advisory (a scratch copy with a mismatched `backport_base_version`) when changing the failure path. Clean up synthetic files afterward.

## Adding a new check

1. **Write the check** as `trustify_tools/check_<thing>.py`, following the existing checker's contract:
   - stdlib-only Python; `argparse`; `--dir` pointing at the advisories directory; `-v` for per-entry OK lines.
   - Print one `LEVEL message` line per finding (`ERROR` / `WARN`), then a summary line.
   - Exit `0` clean, `1` findings, `2` usage failure.
2. **Wire it into `scripts/watch.sh`.** The runner is currently hardwired to the single check (it invokes it directly and branches on one `$CHECK_CODE`), so adding a check means generalizing that section: run each check (a loop over `trustify_tools/check_*.py` is the natural shape), aggregate their exit codes, and keep exactly one `state.json` advance per run regardless of outcome. Preserve the failure path: on any nonzero exit, open/comment the issue and exit nonzero so the workflow run fails.
3. **Decide issue semantics explicitly.** Dedup is by exact title. Either fold the new check's output into the same combined report (one issue per failing commit) or extend the dedup key to include the check name (one issue per failing check) — don't end up with both by accident.
4. **Update the docs** — README.md (run flow and check list) and this file.
5. **Verify** with `DRY_RUN=1` against a real checkout, and prove the failure path works with at least one deliberately-failing synthetic advisory (or by inspecting the constructed issue body locally).

## Conventions

- Bash: `set -euo pipefail`; quote expansions; `DRY_RUN=1` is a hard gate on anything outward-facing (state commit/push, label creation, issue create/comment).
- Python: stdlib only. No new dependencies.
- Keep the `ERROR <file>: ...` line shape in check output — issue bodies tell triagers to look for exactly those lines.
- Keep the cron minute at something other than `0` to avoid the top-of-hour rush; don't tighten the schedule without asking.
- Commits: short imperative/chore style, e.g. `chore: advance last_seen_sha to <sha12>`. State commits are made by the workflow bot (`github-actions[bot]`), not by humans or agents.

## Don'ts

- Don't hand-edit, rewind, or "repair" `state.json`.
- Don't commit manual edits to `state.json` to `main`.
- Don't push to `main` or open/comment on issues from an agent session unless the human asked; the bot pushes its own state commits.
- Don't add pip dependencies, package manifests, or a build system.
- Don't vendor or submodule the target repo; clone it for local verification only (`osv/` is gitignored).
- Don't downgrade or silence `WARN`s to make runs green.
- Don't treat `state.json` lag as a bug — GitHub delays scheduled runs; hourly is best-effort by design.
