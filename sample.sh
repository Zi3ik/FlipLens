#!/usr/bin/env bash
set -euo pipefail
if [[ ${GITHUB_EVENT_NAME:-} == workflow_dispatch && -n ${FOLLOW_AT:-} ]]; then exit 0; fi
if [[ -n ${FOLLOW_AT:-} ]]; then
  [[ $FOLLOW_AT =~ ^[0-9]+$ ]]
  delay=$((FOLLOW_AT - $(date +%s)))
  if (( delay > 0 && delay <= 300 )); then sleep "$delay"; fi
fi
# A Google dispatch already recurs every five minutes. Leave cron as fallback.
if [[ ${GITHUB_EVENT_NAME:-} == schedule && -z ${FOLLOW_AT:-} ]]; then
  if python3 - <<'PY'
import json, datetime as dt
from pathlib import Path
last = json.loads(Path("observations.json").read_text())[-1]
age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(last["time"])).total_seconds()
raise SystemExit(0 if last.get("event") == "workflow_dispatch" and 0 <= age < 420 else 1)
PY
  then
    echo "Recent dispatch recorded. Skipping backup scan."
    exit 0
  fi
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
