# trustify-lightwell-osv-watch

Watches [`project-lightwell/lightwell-osv`](https://github.com/project-lightwell/lightwell-osv) for advisory changes and validates them.

Because this repo has no way to be triggered by pushes to `lightwell-osv` (that repo is not under our control), detection is by hourly polling instead of `on: push`:

1. GitHub Actions runs [`.github/workflows/watch.yml`](.github/workflows/watch.yml) on a cron (`17 * * * *`) and on manual dispatch.
2. [`scripts/watch.sh`](scripts/watch.sh) compares `main`'s HEAD with the last-seen SHA in [`state.json`](state.json). If nothing changed, the run exits clean immediately.
3. On new commits it runs [`trustify_tools/check_backport_base_version.py`](trustify_tools/check_backport_base_version.py) over `osv/advisories/`: for every affected entry, `database_specific.lightwell.backport_base_version` must be listed in `versions`.
4. `state.json` is advanced and committed back to this repo (even on failure, so a persistent failure is not re-reported every hour).
5. On any check failure the run **fails** and an **issue** is opened (label `advisory-check-failure`) naming the failing file(s) and reasons; repeated failures on the same commit comment on the existing issue instead of duplicating it.

Notes:

- The baseline run (no `state.json` yet) checks all advisories, records HEAD, and opens an issue only if the check fails.
- Manual run: `gh workflow run watch-lightwell-osv --repo mrizzi/trustify-lightwell-osv-watch`
- Local dry run against a clone: `DRY_RUN=1 bash scripts/watch.sh /path/to/lightwell-osv`
- Polling is hourly and GitHub may delay scheduled runs; this is not real-time push detection. True push reaction would require project-lightwell to install a webhook or workflow in that repo.

## Pull requests

Pull requests run [`.github/workflows/pr.yml`](.github/workflows/pr.yml) (read-only token, no `pull_request_target`):

1. **Checker tests** — [`tests/test_backport_base_version.py`](tests/test_backport_base_version.py) builds synthetic advisory trees and asserts the checker's exit codes (0 clean / 1 findings / 2 usage failure) and output lines. Deterministic, no network.
2. **watch.sh smoke** — runs the real runner against a fresh clone of `lightwell-osv` with `DRY_RUN=1` and a throwaway `STATE_FILE`, forcing the baseline full-check path. Nothing is committed and no issue is opened. It reflects upstream's *current* data, so a red run can mean "upstream has a failing advisory", not "this PR broke something".

PR CI verifies changes only — the hourly poll remains the sole detection signal. The issue create/comment path is not exercised in CI (it would spam trackers); verify it locally with `DRY_RUN=1` and a synthetic bad advisory.
