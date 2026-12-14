#!/usr/bin/env bash
# Checks project-lightwell/lightwell-osv for new commits since the last run and
# validates `backport_base_version` against `versions` in every advisory.
#
# Behavior on a change:
#   1. Run trustify_tools/check_backport_base_version.py over osv/advisories.
#   2. Advance state.json (last_seen_sha) and commit it back to this repo.
#   3. If the check found errors: open (or update) an issue naming the failing
#      file(s) and reasons, then exit non-zero so the workflow run fails.
#
# Usage: scripts/watch.sh [osv-checkout-dir]
# Env:   DRY_RUN=1  run the check but skip committing state and opening issues.
set -euo pipefail

OSV_DIR="${1:-osv}"
STATE_FILE="${STATE_FILE:-state.json}"
DRY_RUN="${DRY_RUN:-0}"
REPO="${GITHUB_REPOSITORY:-mrizzi/trustify-lightwell-osv-watch}"
TARGET_REPO="${TARGET_REPO:-project-lightwell/lightwell-osv}"
LABEL="advisory-check-failure"

HEAD_SHA="$(git -C "$OSV_DIR" rev-parse HEAD)"
LAST_SHA=""
if [[ -f "$STATE_FILE" ]]; then
  LAST_SHA="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("last_seen_sha",""))' "$STATE_FILE")"
fi

echo "target repo: $TARGET_REPO"
echo "HEAD:        $HEAD_SHA"
echo "last seen:   ${LAST_SHA:-<none - baseline run>}"

if [[ "$HEAD_SHA" == "$LAST_SHA" ]]; then
  echo "No new commits. Nothing to do."
  exit 0
fi

if [[ -n "$LAST_SHA" ]] && git -C "$OSV_DIR" cat-file -e "${LAST_SHA}^{commit}" 2>/dev/null; then
  RANGE="${LAST_SHA}..${HEAD_SHA}"
  git -C "$OSV_DIR" diff --name-only "$RANGE" -- advisories/ > changed-advisories.txt
  COMMIT_LINES="$(git -C "$OSV_DIR" log --format='- %h %s' "$RANGE")"
  LINK="https://github.com/${TARGET_REPO}/compare/${LAST_SHA}...${HEAD_SHA}"
else
  RANGE=""
  COMMIT_LINES="(baseline run - full check of $HEAD_SHA)"
  LINK="https://github.com/${TARGET_REPO}/commit/${HEAD_SHA}"
  git -C "$OSV_DIR" ls-tree -r --name-only HEAD -- advisories > changed-advisories.txt
fi
echo "changed advisory files: $(wc -l < changed-advisories.txt | tr -d ' ')"

set +e
python3 trustify_tools/check_backport_base_version.py --dir "$OSV_DIR/advisories" > check-output.txt 2>&1
CHECK_CODE=$?
set -e
cat check-output.txt

python3 - "$HEAD_SHA" "$STATE_FILE" <<'PY'
import datetime
import json
import sys

with open(sys.argv[2], "w") as fh:
    json.dump(
        {
            "last_seen_sha": sys.argv[1],
            "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        fh,
        indent=2,
    )
    fh.write("\n")
PY

if [[ "$DRY_RUN" == "1" ]]; then
  echo "DRY_RUN=1: not committing state or opening issues (check exit code $CHECK_CODE)"
  exit "$CHECK_CODE"
fi

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add "$STATE_FILE"
if git diff --cached --quiet; then
  echo "state.json unchanged"
else
  git commit -m "chore: advance last_seen_sha to ${HEAD_SHA:0:12}"
  git push origin HEAD:main
fi

if [[ $CHECK_CODE -ne 0 ]]; then
  TITLE="Advisory check failed at ${HEAD_SHA:0:12}"
  gh label create "$LABEL" --repo "$REPO" --color d73a4a \
    --description "Automated advisory check failure" --force >/dev/null
  EXISTING="$(gh issue list --repo "$REPO" --state open --label "$LABEL" --json number,title \
    | python3 -c 'import json,sys
target = sys.argv[1]
print(next((str(i["number"]) for i in json.load(sys.stdin) if i["title"] == target), ""))' "$TITLE")"
  BODY="$(cat <<EOF
Automated check of \`${TARGET_REPO}\` found advisory file inconsistencies.

- **Range:** \`${RANGE:-baseline}\`
- **Compare:** ${LINK}
- **Commits:**

${COMMIT_LINES}

- **Changed advisory files ($(wc -l < changed-advisories.txt | tr -d ' ')):**

\`\`\`
$(cat changed-advisories.txt)
\`\`\`

- **Check output:**

\`\`\`
$(cat check-output.txt)
\`\`\`

The failing files and reasons are the \`ERROR <file>: ...\` lines above; \`backport_base_version\` must be one of the values in \`versions\`.
EOF
)"
  if [[ -n "$EXISTING" ]]; then
    echo "open issue #$EXISTING already reports ${HEAD_SHA:0:12}; commenting instead"
    gh issue comment "$EXISTING" --repo "$REPO" --body "$BODY"
  else
    gh issue create --repo "$REPO" --title "$TITLE" --label "$LABEL" --body "$BODY"
  fi
fi

exit "$CHECK_CODE"
