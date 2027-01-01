#!/usr/bin/env python3
"""Write the two-direction regeneration comparison for the drawn core.

    python3 layout/core/bench.py layout/core/campaigns/<id>

Default is the full 45-point batch request. --probe restricts the comparison
to ss/-40/1.32 for a single local diagnostic. All three copies have the same
schematic output stage and independent bias branches.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from harness import dut as dut_mod
from latchgeom import timing

from design import geometry as geo


def with_core(netlist: str, core: str) -> str:
    """Replace every graded finger exactly once, leaving the output stage intact."""
    out = []
    removed = 0
    for line in netlist.splitlines():
        card = geo.parse(line)
        if card and card.in_core:
            if removed == 0:
                out.append(core.rstrip())
            removed += 1
        else:
            out.append(line)
    if removed != sum(geo.FINGERS.values()):
        raise ValueError(f"unexpected number of core fingers: {removed}")
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    dut = dut_mod.load()
    text = dut.netlist_bytes.decode()
    legs = {"graded": text}
    for name in ("devonly", "pex"):
        legs[name] = with_core(text, (HERE / f"core.{name}.spice").read_text())
    timing.write(args.out, "core", legs, probe=args.probe, extracted=True)
    hashes = {leg: hashlib.sha256(data.encode()).hexdigest() for leg, data in legs.items()}
    (args.out / "legs.json").write_text(json.dumps(hashes, indent=2) + "\n")


if __name__ == "__main__":
    main()
