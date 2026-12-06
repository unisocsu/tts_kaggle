#!/usr/bin/env bash
# Copies build/result into jobs/<JOB_ID>/ on the "results" branch and pushes it.
set -euo pipefail

: "${JOB_ID:?JOB_ID is required}"
: "${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required}"
: "${GITHUB_TOKEN:?GITHUB_TOKEN is required}"

SRC="build/result"
[ -d "$SRC" ] || { echo "No $SRC folder to publish"; exit 1; }

REMOTE="https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"
DIR="results-wt"
rm -rf "$DIR"

if git ls-remote --exit-code --heads "$REMOTE" results >/dev/null 2>&1; then
  git clone --quiet --depth 1 --branch results "$REMOTE" "$DIR"
else
  mkdir "$DIR"
  git -C "$DIR" init --quiet -b results
  git -C "$DIR" remote add origin "$REMOTE"
fi

cd "$DIR"
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

mkdir -p "jobs/${JOB_ID}"
cp -r "../${SRC}/." "jobs/${JOB_ID}/"
[ -f README.md ] || printf '# results\n\nGenerated audio. Written by the TTS workflow; do not edit by hand.\n' > README.md

git add -A
if git diff --cached --quiet; then
  echo "Nothing new to publish"
  exit 0
fi
git commit --quiet -m "tts: ${JOB_ID}"

for attempt in 1 2 3 4 5; do
  if git push --quiet origin HEAD:results; then
    echo "Published jobs/${JOB_ID} to the results branch"
    exit 0
  fi
  echo "Push failed (attempt ${attempt}), rebasing and retrying"
  git pull --quiet --rebase origin results || true
  sleep $((RANDOM % 5 + 2))
done

echo "Could not push results" >&2
exit 1
