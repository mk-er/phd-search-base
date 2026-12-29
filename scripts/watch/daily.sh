#!/usr/bin/env bash
# One daily run on GitHub: read the job sites, write the pages, and push both to main.
# It runs in GitHub's own fresh copy of the repository, and it throws away every change there that is not on main.
# So do not start it on your own computer. There, use: python scripts/phd_search.py run
#
# What a run found is never lost:
#   - when a page cannot be written, the posts are saved all the same, and the run ends red, so that somebody looks;
#   - when somebody pushed other files during the run, the results are put on top of the newest version;
#   - when somebody changed data/watch/ itself (for example with add-finds), the whole run starts again.
# RUN, RENDER and WAIT can be replaced, which the tests do.
set -euo pipefail
RUN="${RUN:-python scripts/phd_search.py run --no-pages}"
RENDER="${RENDER:-python scripts/phd_search.py render}"

if [ "${GITHUB_ACTIONS:-}" != "true" ]; then
  echo "This script is only for GitHub Actions. Here, use: python scripts/phd_search.py run"
  exit 1
fi

pages_failed=""

newest() { git fetch -q origin main && git reset -q --hard FETCH_HEAD; }

save() {  # commit what the run changed, and push it
  pages_failed=""
  if ! $RENDER; then
    pages_failed="yes"
    git checkout -q -- results data/posts 2>/dev/null || true  # keep the old pages and not half of the new ones
  fi
  git add data/watch
  if [ -z "$pages_failed" ]; then git add data results; fi
  if git diff --cached --quiet; then echo "Nothing changed."; return 0; fi
  git commit -q -m "Daily watch $(date -u +%F)" && git push -q origin HEAD:main
}

finish() {
  if [ -n "$pages_failed" ]; then
    echo "::error::The new posts are saved, but the pages could not be written. The message above says why."
    return 1
  fi
}

main() {  # one function, so that bash has read it all before "newest" may replace this file
  local kept start
  kept="$(mktemp -d)"
  git config user.name "daily-watch"
  git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
  for _ in 1 2 3; do
    newest
    start="$(git rev-parse HEAD)"
    $RUN
    if [ ! -d data/watch ]; then echo "The run wrote nothing."; return 0; fi
    rm -rf "$kept/watch" && cp -r data/watch "$kept/watch"
    if save; then finish; return; fi
    for _ in 1 2 3; do
      sleep "${WAIT:-10}"
      newest
      if ! git diff --quiet "$start" HEAD -- data/watch; then
        echo "data/watch changed on main during the run, so the run starts again."
        continue 2
      fi
      rm -rf data/watch && mkdir -p data && cp -r "$kept/watch" data/watch
      if save; then finish; return; fi
    done
  done
  echo "The results could not be pushed."
  return 1
}

main
exit $?
