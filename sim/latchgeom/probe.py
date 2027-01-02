#!/usr/bin/env python3
"""Write a single-corner MSW control for the grouped versus split card gap.

The off-state drain traverses 0.4 V with equal and opposite ramps. Subtract
the currents to cancel leakage. After the ramp the gate goes to VDD for an
on-current control. The small-area pair changes AD alone.
"""

import json
import sys
from dataclasses import replace
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from kltsim import build

from design import geometry as geo
from latchgeom import steps, timing


def variants():
    card = next(geo.parse(s) for s in steps.REFERENCE.read_text().splitlines() if s.startswith("XMSW "))
    j = geo.strip(4, 40, "s")
    yield "strip", geo.finger_cards(card, 4, "s")
    for suffix, area in (("", j.ad), ("_small", j.ad / 100)):
        yield "group" + suffix, [geo.render(card, 4, replace(j, ad=area))]
        part = geo.Junction(j.as_ / 4, area / 4, j.ps / 4, j.pd / 4)
        yield "equal" + suffix, [
            geo.render(replace(card, name=f"XSW{i}", w=card.w / 4), 1, part) for i in range(4)]


def main(out):
    req = build.request_for("switch", "regeneration", False, "1p 6n 0 1p")
    req = build.local_probe(req, timing.units(timing.CORNERS[:1]))
    req["measurements"] = []
    body = ["* MSW control", ".options reltol=1e-5 abstol=1e-14 vntol=1e-9",
            "vsup vdd 0 1.2", "vsupa vdda 0 1.2", "Vstep step 0 pwl(0 0 4n 0 4.1n 1)",
            "Bclk clk 0 v='v(vdd)*v(step)'", "Btchk tcheck 0 v='temper'"]
    for name, cards in variants():
        body.extend([f".subckt {name} tail clk tmid vss", *cards, ".ends",
                     f"V{name} d_{name} 0 pwl(0 0.35 1n 0.35 2n 0.45 3n 0.35 4n 0.4)",
                     f"X{name} d_{name} clk 0 0 {name}"])
        for phase, at in (("up", 1.5), ("down", 2.5), ("on", 5.5)):
            req["measurements"].append(timing.measurement(
                f"{name}_{phase}", f"find i(v{name}) at={at}n", "A"))
        req["measurements"].append(timing.measurement(
            f"{name}_ff", f"param='({name}_down-{name}_up)*5e6'", "fF"))
    out.mkdir(parents=True, exist_ok=True)
    (out / req["netlist"]).write_text("\n".join(body) + "\n")
    (out / "switch.request.json").write_text(json.dumps(req, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
