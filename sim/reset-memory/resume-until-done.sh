#!/bin/bash
# Finish the reset-memory campaign from where the fleet holds it: rerun the
# resume until both reports exist or the time cap passes. Nothing runs here;
# the client only submits, waits for capacity and collects.
#
#   scripts/resume-until-done.sh <campaign dir> <YYYY-MM-DDTHH:MM:SSZ cap>
set -u
C="$1"
CAP="$2"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
# shellcheck disable=SC1091
source "$REPO/sim/env.sh" >/dev/null 2>&1
export KLT_SIM_BACKEND=batch
export KLT_BATCH_PROVISION_SCRIPT="${KLT_BATCH_PROVISION_SCRIPT:-/home/ubuntu/GitHub/2am/infra/aws/batch-fleet-provision.sh}"
export KLT_BATCH_PROFILE="${KLT_BATCH_PROFILE:-batch-runner-submit}"
export KLT_BATCH_REGION="${KLT_BATCH_REGION:-us-east-1}"
cd "$C" || exit 2
end=$(date -u -d "$CAP" +%s)
while [ "$(date +%s)" -lt "$end" ]; do
  echo "$(date -u +%FT%TZ) resume pass" >> resume.log
  klt sim --batch-set memory.request.json long.request.json -o artifacts --resume \
      --wait-for-capacity 600 --capacity-retries 3 --retry-interrupted 1 \
      --max-in-flight 2 >> resume.log 2>&1 < /dev/null
  echo "$(date -u +%FT%TZ) resume exit $?" >> resume.log
  if [ -f artifacts/memory/report.json ] && [ -f artifacts/long/report.json ]; then
    echo "$(date -u +%FT%TZ) both reports present" >> resume.log
    exit 0
  fi
  sleep 20
done
echo "$(date -u +%FT%TZ) time cap reached without both reports" >> resume.log
exit 3
