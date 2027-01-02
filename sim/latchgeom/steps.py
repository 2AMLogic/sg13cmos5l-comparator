#!/usr/bin/env python3
"""Build the sizing-step comparison of the tail branch (issue #4, DR-0009).

    python3 sim/latchgeom/steps.py sim/build/steps
    cd sim/build/steps
    klt sim steps.request.json --backend batch --wait-for-capacity 600 \
      -o artifacts/steps --report-out steps.envelope.json

Each leg is defined by its own finger counts on the frozen DR-0005 export
(``reference/comparator-dr0005.spice``), not by the plan bound today, so a
request is the same before and after a leg is bound. MT and MSW are drawn as
10 um fingers, so their count sets their total width. The other devices keep
their total width and change only how it is split.

``steps``        every leg of STEPS on the regeneration stimulus, rising and
                 falling ``dout`` at 50, 1 and 0.1 mV, with the tail replica
                 current, at the three named corners.
``kick_<leg>``   the kickback bench (charge, residue, peak) on each leg of
                 KICKED at the same corners.
``regen_<leg>``  the regeneration bench of sim/kltsim on each leg of KICKED,
                 for its supply-integral average power.

--more writes the second timing request, ``more``, alone: the legs of MORE.
--bindings writes ``netlists/step-<leg>.spice`` and its binding for the steps
between DR-0005 and the bound design, for the noise bench.
--probe writes the timing request for ss/-40/1.08 alone, as a local run.
--only LEG [LEG ...] restricts the timing request to those legs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from harness import dut
from kltsim import build

from design import geometry as geo
from latchgeom import timing

FINGER_W = 10e-6
TIMING_TIMEOUT_S = 1100

#: The DR-0005 plan. It is the first leg whatever ``design/geometry.py`` binds.
DR0005 = {
    "MT": 4, "MSW": 4, "M1": 2, "M2": 2,
    "M3": 4, "M4": 4, "M5": 4, "M6": 4,
    "M7": 4, "M8": 4, "M9": 2, "M10": 2,
}
DR0005_SHA256 = "308c5aecdcd8fd9d567c9c4fbc836f4fb713aeb9fec5f3cb7bfe1f5d2e890e72"
DR0005_ID = "comparator-sg13g2-d0e54c9-matched-mirror"

LATCH2 = {"M3": 2, "M4": 2, "M5": 2, "M6": 2}
ONE = {"M3": 1, "M4": 1, "M5": 1, "M6": 1, "M7": 1, "M8": 1, "M9": 1, "M10": 1}

#: leg -> the finger counts that differ from DR-0005. One change per step:
#: the switch, then the mirror. The legs after ``mt6_sw2`` probe what is left.
STEPS = {
    "dr0005": {},
    "sw2": {"MSW": 2},
    "mt6_sw2": {"MSW": 2, "MT": 6},
    "mt6_sw1": {"MSW": 1, "MT": 6},
    "mt8_sw2": {"MSW": 2, "MT": 8},
    "mt6_sw2_l2": {"MSW": 2, "MT": 6, **LATCH2},
    "mt6_sw2_one": {"MSW": 2, "MT": 6, **ONE},
}

#: A second request, ``more``: the two-finger latch pair with the other tail
#: sizes. Kept apart so that the first request stays the one that was run.
MORE = {
    "mt6_sw1_l2": {"MSW": 1, "MT": 6, **LATCH2},
    "mt8_sw2_l2": {"MSW": 2, "MT": 8, **LATCH2},
    "mt8_sw1_l2": {"MSW": 1, "MT": 8, **LATCH2},
    "mt8_sw1": {"MSW": 1, "MT": 8},
}
ALL = {**STEPS, **MORE}

#: Legs that also get the kickback and regeneration benches, one request each.
#: The bound leg has both at 45 points in its own campaign.
KICKED = ("dr0005", "sw2", "mt6_sw2", "mt8_sw2")

#: The steps taken, in order, each one change from the leg before it.
TAKEN = ("dr0005", "sw2", "mt8_sw2", "mt8_sw2_l2")
BOUND = TAKEN[-1]

REFERENCE = Path(__file__).resolve().parent / "reference" / "comparator-dr0005.spice"

#: The corner of the local probe: where the wired DR-0005 core misses tau.
PROBE_CORNER = ("ss", -40, 1.08)


def counts(leg: str) -> dict[str, int]:
    return {**DR0005, **ALL[leg]}


def netlist(text: str, leg: str) -> str:
    """The grouped export with this leg's tail widths, one card per finger."""
    plan = counts(leg)
    want = {"XMT": plan["MT"], "XMSW": plan["MSW"]}
    out = []
    for line in text.splitlines():
        c = geo.parse(line)
        if c and c.name in want:
            line = geo.render(replace(c, w=want[c.name] * FINGER_W), want[c.name], None)
        out.append(line)
    return geo.expand("\n".join(out) + "\n", plan, dict.fromkeys(plan, "s"))


def legs(text: str | None = None, only: list[str] | None = None) -> dict[str, str]:
    text = REFERENCE.read_text() if text is None else text
    return {leg: netlist(text, leg) for leg in (only or STEPS)}


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def binding_for(leg: str, text: str) -> dut.Dut:
    """The bound operating point with this leg's netlist and its own id."""
    data = text.encode()
    return replace(dut.load(), dut_id=f"step-{leg}", netlist_bytes=data,
                   netlist_sha256=hashlib.sha256(data).hexdigest())


def leg_request(name: str, bench: str) -> dict:
    """The three-corner request for one sizing step."""
    req = build.request_for(name, bench, False, build.STEP)
    keys = req["corners"]["supply_v"]
    req["corners"] = {"units": [
        {"process": f"mos_{p}", "temperature_c": t, "supply_v": dict.fromkeys(keys, v)}
        for p, t, v in timing.CORNERS]}
    return req


def kickbacks(out: Path, made: dict[str, str]) -> None:
    """The kickback and regeneration benches of sim/kltsim on each leg of KICKED."""
    for leg in KICKED:
        copy = binding_for(leg, made[leg])
        for prefix, bench in (("kick", "kickback"), ("regen", "regeneration")):
            name = f"{prefix}_{leg}"
            req = leg_request(name, bench)
            req["batch"] = {"launch_timeout_s": 3000}
            (out / req["netlist"]).write_text(build.body_for(name, bench, False, copy))
            (out / f"{name}.request.json").write_text(json.dumps(req, indent=2) + "\n")


def bindings(out: Path) -> None:
    """Netlist and binding of each step between DR-0005 and the bound design.

    The noise bench of sim/kltsim/topology.py takes a binding file. The two
    ends of the sequence have their own: DR-0005's noise run names its
    netlist, and the bound design is sim/dut.json.
    """
    bound = json.loads((REPO / "sim" / "dut.json").read_text())
    for leg, text in legs(only=list(TAKEN[1:-1])).items():
        path = out / "netlists" / f"step-{leg}.spice"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        config = {
            "_comment": "A sizing step of DR-0009 (sim/latchgeom/steps.py), not the bound design.",
            "netlist": str(path.resolve().relative_to(REPO / "sim")),
            "id": f"step-{leg}",
            "provenance": "schematic",
            "description": f"DR-0005 netlist with finger counts {STEPS[leg]}, one card per finger.",
            "params": bound["params"],
        }
        (path.parent / f"step-{leg}.dut.json").write_text(json.dumps(config, indent=2) + "\n")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--bindings", action="store_true",
                        help="write only the netlists and bindings of the intermediate steps")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--only", nargs="+", choices=sorted(ALL))
    parser.add_argument("--more", action="store_true",
                        help="write the second request, ``more``, alone")
    args = parser.parse_args(argv)
    if args.bindings:
        bindings(args.out)
        return
    name = "more" if args.more else "steps"
    made = legs(only=args.only or (list(MORE) if args.more else None))
    if "dr0005" in made and sha256(made["dr0005"]) != DR0005_SHA256:
        raise SystemExit("the dr0005 leg is not the DR-0005 netlist")
    timing.write(args.out, name, made, probe=args.probe, with_mirror=True)
    path = args.out / f"{name}.request.json"
    req = json.loads(path.read_text())
    req["options"]["timeout_s"] = TIMING_TIMEOUT_S
    if args.probe:
        p, t, v = PROBE_CORNER
        req["corners"] = timing.units([(p, t, v)])
    else:
        req["batch"] = {"launch_timeout_s": 3000}
    path.write_text(json.dumps(req, indent=2) + "\n")
    (args.out / f"{name}.legs.json").write_text(json.dumps(
        {leg: {"fingers": counts(leg), "sha256": sha256(text)}
         for leg, text in made.items()}, indent=2) + "\n")
    if not args.probe and not args.only and not args.more:
        kickbacks(args.out, legs())


if __name__ == "__main__":
    main()
