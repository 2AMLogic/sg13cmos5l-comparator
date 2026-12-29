#!/usr/bin/env bash
# The corner-switching control as a batch-fleet repo-script job (sim/README.md).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
mkdir -p sim/build
{
  # shellcheck source=../env.sh
  source sim/env.sh
  ngspice --version | sed -n 2p
  PYTHONPATH=sim python3 -m harness.cli selftest sim/smoke --corners mos
  echo "selftest exit 0"
} 2>&1 | tee sim/build/fleet-selftest.log
