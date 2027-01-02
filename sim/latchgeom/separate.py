#!/usr/bin/env python3
"""Build the controlled comparisons and (batch only) 1 fF sensitivity sweep.

    python3 sim/latchgeom/separate.py sim/latchgeom/campaigns/<id>
    cd sim/latchgeom/campaigns/<id>
    klt sim --batch-set *.request.json -o artifacts --wait-for-capacity 600

--probe writes only a one-corner comparison for debugging. The historical
plans stay fixed when the plan selected for manufacture changes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from harness import dut
from kltsim import build

from design import geometry as geo
from latchgeom import timing

SIBLING = {
    "MT": 8, "MSW": 8, "M1": 4, "M2": 4,
    "M3": 4, "M4": 4, "M5": 4, "M6": 4,
    "M7": 4, "M8": 4, "M9": 2, "M10": 2,
}
ONE = dict.fromkeys(SIBLING, 1)
MINIMUM = dict(ONE, MT=4, MSW=4, M1=2, M2=2)
SHARED = dict.fromkeys(SIBLING, "s")
OLD_ENDS = dict(SHARED, M1="d", M2="d")
NODES = ["tmid", "tail", "np", "nn", "ln", "lp", "lnb", "lpb", "na", "nb", "dout", "doutb"]


def grouped(text, counts, junctions=None):
    """The original grouped-card experiment, with independent ng and junctions."""
    out = []
    for line in text.splitlines():
        c = geo.parse(line)
        if c and c.in_core:
            key = c.name[1:]
            j = (geo.ng1_auto(c.w) if junctions is None else
                 geo.strip(junctions[key], c.w * 1e6, OLD_ENDS[key]))
            line = geo.render(c, counts[key], j)
        out.append(line)
    return "\n".join(out) + "\n"


def comparisons(text):
    matched = dict(SIBLING, MT=4)
    return {
        "baseline": grouped(text, ONE),
        "mt": grouped(text, dict(ONE, MT=8)),
        "others": grouped(text, dict(SIBLING, MT=1)),
        "fingers": grouped(text, SIBLING),
        "junctions": grouped(text, ONE, SIBLING),
        "both": grouped(text, SIBLING, SIBLING),
        "old_group": grouped(text, MINIMUM, MINIMUM),
        "old_split": geo.expand(text, MINIMUM, OLD_ENDS),
        "minimum": geo.expand(text, MINIMUM, SHARED),
        "matched": geo.expand(text, matched, SHARED),
        "mixed": geo.expand(text, dict(matched, MSW=4, M1=2, M2=2), SHARED),
    }


def ranking(out: Path):
    """One probe at a time on the actual per-finger DUT."""
    binding = dut.load()
    body = build.body_for("rank_nodes", "regeneration", False, binding)
    probes = [f"Cprobe_{n} {n} 0 {{c_{n}}}" for n in NODES]
    params = [f".param c_{n}=0" for n in NODES]
    body = body.replace(".ends", "\n".join([*probes, ".ends"]), 1)
    body = body.replace(".subckt comparator ", "\n".join([*params, ".subckt comparator "]), 1)
    req = build.request_for("rank_nodes", "regeneration", False, build.STEP)
    units = timing.units(timing.CORNERS)["units"]
    req["corners"] = {"units": units + [
        dict(unit, params={f"c_{n}": 1e-15}) for n in NODES for unit in units]}
    (out / req["netlist"]).write_text(body)
    (out / "rank_nodes.request.json").write_text(json.dumps(req, indent=2) + "\n")


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args(argv)
    timing.write(args.out, "comparison", comparisons(geo.GROUPED.read_text()),
                 probe=args.probe, directions=("rise",), with_mirror=True)
    if not args.probe:
        ranking(args.out)


if __name__ == "__main__":
    main()
