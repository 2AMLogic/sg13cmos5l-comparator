#!/bin/bash
# Resume both requests on the fleet. Retry capacity refusals until the cap.
#
#   sim/reset-memory/resume-until-done.sh <campaign dir> <YYYY-MM-DDTHH:MM:SSZ cap>
set -eu
C="$1"
CAP="$2"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
# shellcheck disable=SC1091
source "$REPO/sim/env.sh" >/dev/null || exit $?
export KLT_SIM_BACKEND=batch
export KLT_BATCH_PROVISION_SCRIPT="${KLT_BATCH_PROVISION_SCRIPT:-/home/ubuntu/GitHub/2am/infra/aws/batch-fleet-provision.sh}"
export KLT_BATCH_PROFILE="${KLT_BATCH_PROFILE:-batch-runner-submit}"
export KLT_BATCH_REGION="${KLT_BATCH_REGION:-us-east-1}"
cd "$C" || exit 2
end=$(date -u -d "$CAP" +%s)
status=3
while [ "$(date +%s)" -lt "$end" ]; do
  echo "$(date -u +%FT%TZ) resume pass" >> resume.log
  status=0
  summary=$(klt sim --batch-set memory.request.json long.request.json -o artifacts --resume \
      --wait-for-capacity 600 --capacity-retries 3 --retry-interrupted 1 \
      --max-in-flight 2 --format json 2>>resume.log </dev/null) || status=$?
  printf '%s\n' "$summary" >> resume.log
  echo "$(date -u +%FT%TZ) resume exit $status" >> resume.log
  if (( status == 0 )); then
    python3 "$REPO/sim/kltsim/reset_memory.py" check-resume . <<<"$summary" >>resume.log 2>&1
    echo "$(date -u +%FT%TZ) both requests complete" >> resume.log
    exit 0
  fi
  # An interrupted client or an unknown launch state is not safe to retry.
  python3 -I -c '
import json, sys
codes = set(json.load(sys.stdin).get("refused_codes") or [])
sys.exit(0 if codes and codes <= {"batch_no_capacity", "batch_concurrency_cap"} else 1)
' <<<"$summary" 2>/dev/null || exit "$status"
  sleep 20
done
echo "$(date -u +%FT%TZ) time cap reached without both requests complete" >> resume.log
exit "$status"
