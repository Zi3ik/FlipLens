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
start=$SECONDS
python3 collect.py
python3 league.py --main
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
publish_snapshot() {
git add observations.json MARKET.md
git add -A -- history
if git diff --cached --quiet; then return 0; fi
git commit -m 'Update FlipLens observations'
for delay in 2 6 12; do
  if git pull --rebase origin main && git push origin HEAD:main; then return 0; fi
  if [[ -d .git/rebase-merge || -d .git/rebase-apply ]]; then return 1; fi
  sleep "$delay"
done
return 1
}
publish_snapshot
if [[ ${GITHUB_EVENT_NAME:-} == workflow_dispatch ]]; then
  for offset in 60 120 180 240; do
    wait_for=$((start + offset - SECONDS))
    if (( wait_for < -25 )); then publish_snapshot; continue; fi
    if (( wait_for > 0 )); then sleep "$wait_for"; fi
    timeout 42s python3 league.py
    # Leave Pages time to deploy. Publish strict signals without batching.
    if (( offset % 120 == 0 )) || python3 - <<'PYTHON'
import json, time
from pathlib import Path
p=Path('history/league.json')
alerts=json.loads(p.read_text())['live']['alerts'] if p.exists() else []
raise SystemExit(0 if alerts and time.time()-alerts[-1]['t']<75 else 1)
PYTHON
    then
      publish_snapshot
    fi
  done
fi
