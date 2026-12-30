#!/usr/bin/env bash
set -euo pipefail
if [[ -n ${FOLLOW_AT:-} ]]; then
  [[ $FOLLOW_AT =~ ^[0-9]+$ ]]
  delay=$((FOLLOW_AT - $(date +%s)))
  if (( delay > 0 && delay <= 300 )); then sleep "$delay"; fi
fi
python3 collect.py
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add observations.json MARKET.md
git add -A -- history
if git diff --cached --quiet; then exit 0; fi
git commit -m 'Update FlipLens observations'
for delay in 2 6 12; do
  if git pull --rebase origin main && git push origin HEAD:main; then exit 0; fi
  if [[ -d .git/rebase-merge || -d .git/rebase-apply ]]; then exit 1; fi
  sleep "$delay"
done
exit 1
