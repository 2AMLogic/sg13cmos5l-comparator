#!/usr/bin/env python3
"""Build the controlled comparisons and (batch only) 1 fF sensitivity sweep.

    python3 sim/latchgeom/separate.py sim/latchgeom/campaigns/<id>
    cd sim/latchgeom/campaigns/<id>
    klt sim --batch-set *.request.json -o artifacts --wait-for-capacity 600

--probe writes only a one-corner comparison for debugging. The historical
plans stay fixed when the plan selected for manufacture changes: every leg
here is built on the frozen DR-0005 export of ``steps.REFERENCE``, and
"bound" in this file means the DR-0005 plan. ``steps.py`` holds the sizing
steps taken from it (DR-0009).

--narrow writes one request, ``narrow``: the bound plan against a switch of
two 10 um fingers, at four and at six mirror fingers, in both directions.

--ratio writes one more request, ``ratio``: the bound plan against copies
with more 10 um fingers in MT, MSW or both, timed in both directions at the
three named corners. It changes total width, so it is a probe of what
limits the delay and not a netlist of this repo. It also writes the kickback
bench at the same corners for the copies named in KICKED.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from dataclasses import replace
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from harness import dut
from kltsim import build

from design import geometry as geo
from latchgeom import steps, timing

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


#: leg -> (MT fingers, MSW fingers), each finger 10 um wide as drawn.
RATIO = {"bound": (4, 4), "mt6": (6, 4), "mt8": (8, 4), "sw8": (4, 8), "mt8_sw8": (8, 8)}
FINGER_W = 10e-6


def widened(text, mt, msw):
    """The bound plan with ``mt`` and ``msw`` fingers of FINGER_W in MT and MSW."""
    want = {"XMT": mt, "XMSW": msw}
    out = []
    for line in text.splitlines():
        c = geo.parse(line)
        if c and c.name in want:
            if not math.isclose(c.w, steps.DR0005[c.name[1:]] * FINGER_W):
                raise ValueError(f"{c.name} is not drawn as {FINGER_W * 1e6:g} um fingers")
            line = geo.render(replace(c, w=want[c.name] * FINGER_W), want[c.name], None)
        out.append(line)
    counts = dict(steps.DR0005, MT=mt, MSW=msw)
    return geo.expand("\n".join(out) + "\n", counts, geo.ENDS)


#: The bound plan against a switch of half the width, at two mirror ratios.
NARROW = {"bound": (4, 4), "sw2": (4, 2), "mt6_sw2": (6, 2)}


def ratios(text, plan=None):
    legs = {leg: widened(text, mt, msw) for leg, (mt, msw) in (plan or RATIO).items()}
    if steps.sha256(legs["bound"]) != steps.DR0005_SHA256:
        raise ValueError("the bound leg is not the DR-0005 timing DUT")
    return legs


#: Copies that also get the kickback bench, one request each.
KICKED = ("mt6", "mt8")


def kickbacks(out: Path, legs):
    """The kickback bench of sim/kltsim on a widened copy, at the named corners."""
    binding = dut.load()
    for leg in KICKED:
        data = legs[leg].encode()
        copy = replace(binding, dut_id=f"{steps.DR0005_ID}+{leg}", netlist_bytes=data,
                       netlist_sha256=hashlib.sha256(data).hexdigest())
        name = f"kick_{leg}"
        req = build.request_for(name, "kickback", False, build.STEP)
        req["corners"] = {"units": [
            {"process": f"mos_{p}", "temperature_c": t, "supply_v": {"vsup": v}}
            for p, t, v in timing.CORNERS]}
        (out / req["netlist"]).write_text(build.body_for(name, "kickback", False, copy))
        (out / f"{name}.request.json").write_text(json.dumps(req, indent=2) + "\n")


def ranking(out: Path):
    """One probe at a time on the original DR-0005 per-finger DUT."""
    text = ratios(steps.REFERENCE.read_text())["bound"]
    binding = replace(steps.binding_for("dr0005", text), dut_id=steps.DR0005_ID)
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
    parser.add_argument("--ratio", action="store_true")
    parser.add_argument("--narrow", action="store_true")
    args = parser.parse_args(argv)
    if args.narrow:
        timing.write(args.out, "narrow", ratios(steps.REFERENCE.read_text(), NARROW),
                     probe=args.probe, with_mirror=True)
        return
    if args.ratio:
        legs = ratios(steps.REFERENCE.read_text())
        timing.write(args.out, "ratio", legs, probe=args.probe, with_mirror=True)
        if not args.probe:
            kickbacks(args.out, legs)
        return
    timing.write(args.out, "comparison", comparisons(steps.REFERENCE.read_text()),
                 probe=args.probe, directions=("rise",), with_mirror=True)
    if not args.probe:
        ranking(args.out)


if __name__ == "__main__":
    main()
