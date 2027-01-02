#!/usr/bin/env python3
"""Tabulate the comparison and optional core, switch and ranking envelopes.

    python3 sim/latchgeom/record.py comparison.json measurements.md \
        --core core.json --rank rank_nodes.json --switch switch.json

Pass report.json for batch results. All interpretation belongs in a separate
record. A missing measurement cannot turn into a zero delay or a pass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

DRIVES = {"50": "50", "1": "1", "01": "0.1"}


def values(corner):
    return {m["name"]: m.get("value") for m in corner["measurements"]}


def point(corner):
    process = corner["process"].removeprefix("mos_")
    return f"{process}/{corner['temperature_c']:g}/{corner['supply_v']['vsup']:.2f}"


def measured(value):
    return value is not None and math.isfinite(value)


def flip(first, end, delay, edge="rise"):
    """Return a valid delay or all reasons the flip is unusable."""
    problems = []
    for sample, v, high in (("first", first, edge == "fall"), ("end", end, edge == "rise")):
        if not measured(v):
            problems.append(f"missing {sample}")
        elif (v < 0.9 if high else v > 0.1):
            problems.append(f"wrong {sample}")
    if not measured(delay) or delay <= 0:
        problems.append("no delay")
    return (None if problems else delay), ", ".join(problems)


def timing(m, leg, edge):
    cells = []
    delays = {}
    for od in DRIVES:
        key = f"{leg}_{edge}_{od}"
        delay, error = flip(m.get(key + "_first"), m.get(key + "_end"), m.get(key + "_td"), edge)
        if delay is not None and delay > 9.95e-9:
            delay, error = None, "after strobe"
        delays[od] = delay
        cells.append(error or f"{delay * 1e9:.4f}")
    tau = None
    if delays["01"] is not None and delays["1"] is not None:
        fit = (delays["01"] - delays["1"]) * 1e12 / math.log(10)
        if fit > 0:
            tau = fit
    cells.append("invalid" if tau is None else f"{tau:.1f}")
    return cells, (delays["50"], delays["01"], tau)


def slower(rise, fall):
    if rise is None or fall is None:
        return None
    return max(rise, fall)


def result(value, limit, scale=1e9):
    if value is None:
        return "invalid"
    number = f"{value * scale:.4f}" if scale == 1e9 else f"{value:.1f}"
    return f"{number} ({'met' if value <= limit else 'miss'})"


def table(envelope, core=False):
    bias_header = "" if core else " MT (µA) |"
    rows = [f"| Corner | Leg | Edge |{bias_header} 50 mV (ns) | 1 mV (ns) | 0.1 mV (ns) | τ (ps) |",
            "|" + "---|" * (7 if core else 8)]
    for c in envelope["corners"]:
        m = values(c)
        for probe, expected in [("vdd_meas", c["supply_v"]["vsup"]),
                                ("vdda_meas", c["supply_v"]["vsupa"]),
                                ("temp_meas", c["temperature_c"])]:
            if not measured(m.get(probe)) or not math.isclose(m[probe], expected, abs_tol=1e-5):
                raise ValueError(f"unverified {probe} at {point(c)}")
        legs = (["graded", "devonly", "pex"] if core else
                list(dict.fromkeys(n.partition("_rise_")[0].removesuffix("_ids")
                                   for n in m if "_rise_" in n or n.endswith("_ids"))))
        if not legs:
            raise ValueError(f"no measured legs in {c['corner_id']}")
        for leg in legs:
            current = m.get(leg + "_ids")
            bias = "" if core else (f" {-current * 1e6:.2f} |" if measured(current) else " missing |")
            timings = []
            for edge in (("rise", "fall") if core else ("rise",)):
                cells, delays = timing(m, leg, edge)
                timings.append(delays)
                rows.append(f"| {point(c)} | {leg} | {edge} |{bias} " + " | ".join(cells) + " |")
            if core:
                td50, td01, tau = (slower(a, b) for a, b in zip(*timings))
                rows.append(f"| {point(c)} | {leg} | slower | {result(td50, 1.5e-9)} | — | "
                            f"{result(td01, 2e-9)} | {result(tau, 250, scale=1)} |")
    return rows


def ranking(envelope):
    """Rank valid 50 mV flips only. Report failures independently at each drive."""
    delays, errors = {}, []
    for c in envelope["corners"]:
        key = point(c)
        node = c["corner_id"].partition("/params:c_")[2].split("=")[0] or "ref"
        m = values(c)
        problems = []
        for od, mv in DRIVES.items():
            delay, reason = flip(m.get(f"dout_od{od}_first"), m.get(f"dout_od{od}_end"),
                                 m.get(f"td_od{od}_ns"))
            if od == "50":
                delays.setdefault(node, {})[key] = delay
            if reason:
                problems.append(f"{mv} mV ({reason})")
        if problems or c["status"] == "error":
            errors.append(f"| {key} | {node} | {c['status']} | {' / '.join(problems) or 'engine error'} |")
    ref = delays.pop("ref")
    lines = ["| Node | " + " | ".join(ref) + " | Sum (ps) |", "|---|" + "---|" * (len(ref) + 1)]
    scores = []
    for node, result in delays.items():
        delta = [None if result.get(k) is None or ref[k] is None else
                 (result[k] - ref[k]) * 1e3 for k in ref]
        score = None if None in delta else sum(delta)
        cells = ["invalid" if d is None else f"{d:+.1f}" for d in [*delta, score]]
        scores.append((score if score is not None else -math.inf, node, cells))
    lines.extend(f"| {node} | " + " | ".join(cells) + " |" for _, node, cells in sorted(scores, reverse=True))
    if errors:
        lines.extend(["", f"Invalid flips or errors at {len(errors)} of {len(envelope['corners'])} points.",
                      "", "| Corner | Node | Status | Invalid flips |", "|---|---|---|---|", *errors])
    return lines


def switch(envelope):
    rows = ["| Corner | MSW | Off (fF) | On (mA) |", "|---|---|---|---|"]
    for c in envelope["corners"]:
        m = values(c)
        for key, value in m.items():
            if key.endswith("_ff"):
                name = key.removesuffix("_ff")
                current = m.get(name + "_on")
                cap = f"{value:.3f}" if measured(value) else "missing"
                on = f"{-current * 1e3:.4f}" if measured(current) else "missing"
                rows.append(f"| {point(c)} | {name} | {cap} | {on} |")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--core", type=Path, action="append", default=[])
    for key in ("rank", "switch"):
        parser.add_argument("--" + key, type=Path)
    args = parser.parse_args()
    pin = json.loads((Path(__file__).parents[1] / "pdk.json").read_text())
    lines = ["# Geometry measurements", "", (f"PDK pin `{pin['revision']}`. "
             "MT current is the replica at 0.4 V drain bias with a 20 µA reference. "
             "The comparison and ranking use rising dout only. "
             "The core tables compare the slower of two valid flips at each point with "
             "the proposed limits in rows 6–8. A single point cannot establish a grid pass. "
             "A τ fit needs valid 1 and 0.1 mV flips in the same direction and a positive slope.")]
    for path, title, report in [
        (args.comparison, "Mirror and finger comparison", table),
        (args.switch, "Switch control", switch),
        *((path, f"Core comparison, {path.parent.name}", lambda e: table(e, core=True))
          for path in args.core),
        (args.rank, "1 fF sensitivity of the 50 mV rising delay in ps", ranking),
    ]:
        if path:
            raw = path.read_bytes()
            e = json.loads(raw)
            env = e["environment"]
            lines.extend(["", f"## {title}", "",
                          f"`{path.name}` SHA-256 `{hashlib.sha256(raw).hexdigest()}`", "",
                          (f"ngspice {env['engine_version']}, {env['backend']['resolved']}, "
                          f"netlist SHA-256 `{env['netlist_sha256']}`"), "", *report(e)])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
