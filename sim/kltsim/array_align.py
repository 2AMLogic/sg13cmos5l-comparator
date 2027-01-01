#!/usr/bin/env python3
"""Compare the two arms of an R6 pair after lining up their decisions.

The R6 reading is ``with − without`` at a fixed 2.0 ns after the rise. The two
arms decide at different times, and each pin rings for a while after its own
latch regenerates. This reads one unit's waveforms (a local ``klt sim`` run of
the campaign body with ``options.waveforms``) and prints the same difference
with the "with" arm delayed by the gap between the two decisions, so a reader
can see how much of a reading is that gap and how much is charge left behind.

    python3 sim/kltsim/array_align.py <corner directory>
"""
from __future__ import annotations

import bisect
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kltsim import array_kickback as ak  # noqa: E402


def interp(ts: list[float], ys: list[float], t: float) -> float:
    j = min(max(bisect.bisect_left(ts, t), 1), len(ts) - 1)
    return ys[j - 1] + (ys[j] - ys[j - 1]) * (t - ts[j - 1]) / (ts[j] - ts[j - 1])


def aligned(ts: list[float], with_d: list[float], without_d: list[float],
            gap: float, t: float) -> tuple[float, float]:
    """(with − without at t, the same with the "with" arm delayed by gap)."""
    return (interp(ts, with_d, t) - interp(ts, without_d, t),
            interp(ts, with_d, t - gap) - interp(ts, without_d, t))


def main(argv: list[str]) -> int:
    corner = Path(argv[1])
    wave = json.loads((corner / "waveform.raw.json").read_text())
    vals = json.loads((corner / "values.json").read_text())["values"]
    col = {v["name"]: v["index"] for v in wave["variables"]}
    ts = [p[0] for p in wave["points"]]

    def diff(arm: str) -> list[float]:
        p, n = col[f"v({arm}p)"], col[f"v({arm}n)"]
        return [row[p] - row[n] for row in wave["points"]]

    for pair, (w, wo, label) in ak.R6_PAIRS.items():
        gap = max(vals[f"{wo}_td"], vals[f"{wo}_tdb"]) - max(vals[f"{w}_td"], vals[f"{w}_tdb"])
        wd, nd = diff(w), diff(wo)
        print(f"{label}: \"with\" decides {max(vals[f'{w}_td'], vals[f'{w}_tdb']) * 1e9:.4f} ns, "
              f"\"without\" {max(vals[f'{wo}_td'], vals[f'{wo}_tdb']) * 1e9:.4f} ns, "
              f"gap {gap * 1e12:.1f} ps")
        print("  ns after t0 | with - without (uV) | with delayed by the gap - without (uV)")
        for off in (0.0, 0.5, 1.0, 1.5, 1.8, 1.9, 2.0, 2.05, 2.1, 2.2, 2.5, 3.0):
            raw, lined = aligned(ts, wd, nd, gap, (ak.T0 + off) * 1e-9)
            mark = "  <- the R6 reading" if off == 2.05 else ""
            print(f"  {off:5.2f} | {raw * 1e6:10.2f} | {lined * 1e6:10.2f}{mark}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
