#!/usr/bin/env python3
"""Tabulate the comparison and optional core, switch and ranking envelopes.

    python3 sim/latchgeom/record.py comparison.json measurements.md \
        --core core.json --rank rank_nodes.json --switch switch.json

Pass report.json for batch results. All interpretation belongs in a separate
record. A missing measurement cannot turn into a zero delay or a pass.

Every timing table needs the deck beside its envelope, as ``<name>.body.spice``,
and all but --grid the request, as ``<name>.request.json``. The deck must be
the generated bench around the netlists its labels name. A core deck must be
the one built from the live extraction, or a superseded one known by its hash.

--grid takes a core envelope of the whole 45-point grid and writes the count
of points met, missed and without a value for rows 6 to 8, then every point.
A point absent from the envelope has no value; one off the grid is refused.
--ratio takes the two-direction envelope of ``separate.py --ratio``.
The comparison envelope may be left out when only the other tables are wanted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from harness import dut
from kltsim import build, compare
from latchgeom import separate, steps
from latchgeom import timing as timing_bench

from layout.core import bench as core_bench

DRIVES = {"50": "50", "1": "1", "01": "0.1"}


def values(corner):
    return {m["name"]: m.get("value") for m in corner["measurements"]}


def point(corner):
    process = compare.bare_process(corner).removeprefix("mos_")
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


ROWS = (("50 mV", 1.5e-9, 1e9, "ns"), ("0.1 mV", 2e-9, 1e9, "ns"), ("τ", 250, 1, "ps"))
CORE_LEGS = ("graded", "devonly", "pex")
# SHA-256 of the recorded core decks whose layout has since been replaced. Add
# the deck of the bound core here in the change that replaces that core.
SUPERSEDED_CORES = {
    # layout/core/campaigns/20270101-matched: DR-0005 core, full-width buses
    "b18e23625d7e49ad29d7640e015ad827739a35bbf78134c07d19eb655bbc6f25",
    # 20270101-balanced there and sim/latchgeom/campaigns/20270102-grid: DR-0005 core
    "dc23d0bc6a4994a94177218e4942db8330f6ac80fffa750e9e32c8413f3a937c",
}
DIGITS = {"ns": ".4f", "ps": ".1f"}


def requested(corner):
    """The corner's name, once it asks for that point on both rails and changes nothing else."""
    name = point(corner)
    _, temp, supply = name.split("/")
    rails = corner["supply_v"]
    if (set(rails) != {"vsup", "vsupa"}
            or any(not math.isclose(v, float(supply), abs_tol=1e-9) for v in rails.values())
            or not math.isclose(corner["temperature_c"], float(temp), abs_tol=1e-9)):
        raise ValueError(f"{name}: requested {rails} at {corner['temperature_c']} °C")
    if compare.overrides(corner):
        raise ValueError(f"{name}: corner overrides parameters: {compare.overrides(corner)}")
    return name


def applied(corner):
    """Measurements of a corner, once its request matches its name and the run reached it."""
    requested(corner)
    m = values(corner)
    for probe, expected in [("vdd_meas", corner["supply_v"]["vsup"]),
                            ("vdda_meas", corner["supply_v"]["vsup"]),
                            ("temp_meas", corner["temperature_c"])]:
        if not measured(m.get(probe)) or not math.isclose(m[probe], expected, abs_tol=1e-5):
            raise ValueError(f"unverified {probe} at {point(corner)}")
    return m


def ran(corner):
    """klt marks a point "error" when one crossing is never reached. Such a
    point ran and keeps its other flips. One with no reading at all did not."""
    return any(measured(v) for v in values(corner).values())


def table(envelope, core=False, edges=None):
    edges = edges or (("rise", "fall") if core else ("rise",))
    bias_header = "" if core else " MT (µA) |"
    rows = [f"| Corner | Leg | Edge |{bias_header} 50 mV (ns) | 1 mV (ns) | 0.1 mV (ns) | τ (ps) |",
            "|" + "---|" * (7 if core else 8)]
    for c in envelope["corners"]:
        if not ran(c):
            cells = ["did not run"] + ["—"] * (5 if core else 6)
            rows.append(f"| {requested(c)} | " + " | ".join(cells) + " |")
            continue
        m = applied(c)
        legs = (list(CORE_LEGS) if core else
                list(dict.fromkeys(n.partition("_rise_")[0].removesuffix("_ids")
                                   for n in m if "_rise_" in n or n.endswith("_ids"))))
        if not legs:
            raise ValueError(f"no measured legs in {c['corner_id']}")
        for leg in legs:
            current = m.get(leg + "_ids")
            bias = "" if core else (f" {-current * 1e6:.2f} |" if measured(current) else " missing |")
            timings = []
            for edge in edges:
                cells, delays = timing(m, leg, edge)
                timings.append(delays)
                rows.append(f"| {point(c)} | {leg} | {edge} |{bias} " + " | ".join(cells) + " |")
            if len(edges) == 2:
                td50, td01, tau = (slower(a, b) for a, b in zip(*timings))
                rows.append(f"| {point(c)} | {leg} | slower |{bias} {result(td50, 1.5e-9)} | — | "
                            f"{result(td01, 2e-9)} | {result(tau, 250, scale=1)} |")
    return rows


def graded(m, leg):
    """Rows 6 to 8 of one leg at one point: the slower delays, the larger τ, and why not."""
    timings, problems = [], []
    for edge in ("rise", "fall"):
        cells, delays = timing(m, leg, edge)
        timings.append(delays)
        flips = [f"{edge} {mv} mV: {cell}" for mv, cell in zip(DRIVES.values(), cells)
                 if not cell[0].isdigit()]
        problems += flips or ([f"{edge}: τ fit not positive"] if delays[2] is None else [])
    return [slower(a, b) for a, b in zip(*timings)], problems


def grid(envelope):
    """Rows 6 to 8 over the 45 specified points. No value is not a pass."""
    points = {}
    for c in envelope["corners"]:
        name = requested(c)
        if name not in compare.POINTS or name in points:
            raise ValueError(f"{name}: {'repeated' if name in points else 'not a grid point'}")
        if not ran(c):
            points[name] = None
            continue
        m = applied(c)
        points[name] = {leg: graded(m, leg) for leg in CORE_LEGS}
    absent = [k for k in compare.POINTS if k not in points]
    points.update(dict.fromkeys(absent))
    n = len(points)
    lines = [f"{n} points. A point counts for a row only with a valid flip in both directions.",
             "", "| Leg | Row | Limit | Met | Missed | No value | Slowest point | Value |",
             "|---|---|---|---|---|---|---|---|"]
    for leg in CORE_LEGS:
        for i, (name, limit, scale, unit) in enumerate(ROWS):
            have = {k: v[leg][0][i] for k, v in points.items() if v and v[leg][0][i] is not None}
            met = sum(v <= limit for v in have.values())
            worst = max(have, key=lambda k: (have[k], k)) if have else None
            value = "—" if worst is None else f"{have[worst] * scale:{DIGITS[unit]}} {unit}"
            lines.append(f"| {leg} | {name} | {limit * scale:g} {unit} | {met} | {len(have) - met} | "
                         f"{n - len(have)} | {worst or '—'} | {value} |")
    head = " | ".join(f"{leg} {name}" for name, *_ in ROWS for leg in CORE_LEGS)
    lines += ["", "Slower of the two directions at each point: delays in ns, τ in ps.", "",
              f"| Corner | {head} |", "|---|" + "---|" * 9]
    for key, legs in points.items():
        cells = ["absent" if key in absent else "error" if legs is None else
                 "no value" if legs[leg][0][i] is None else
                 f"{legs[leg][0][i] * scale:{DIGITS[unit]}}"
                 for i, (_, _, scale, unit) in enumerate(ROWS) for leg in CORE_LEGS]
        lines.append(f"| {key} | " + " | ".join(cells) + " |")
    bad = [(key, leg, why) for key, legs in points.items() if legs
           for leg in CORE_LEGS for why in legs[leg][1]]
    errors = [key for key, legs in points.items() if legs is None and key not in absent]
    lines += ["", f"Flips without a value: {len(bad)}. Points that did not run: {len(errors)}."]
    if errors:
        lines += ["", "Did not run: " + ", ".join(errors) + "."]
    if absent:
        lines += ["", "Absent from the envelope: " + ", ".join(absent) + "."]
    if bad:
        lines += ["", "| Corner | Leg | Flip and cause |", "|---|---|---|",
                  *(f"| {key} | {leg} | {why} |" for key, leg, why in bad)]
    return lines


def ranking(envelope):
    """Rank valid 50 mV flips only. Report failures independently at each drive."""
    delays, errors = {}, []
    for c in envelope["corners"]:
        key = point(c)
        changed = compare.overrides(c)
        if any(not name.startswith("c_") for name in changed) or len(changed) > 1:
            raise ValueError(f"{key}: a ranking corner adds one capacitor, not {changed}")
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
        if compare.overrides(c):
            raise ValueError(f"{point(c)}: corner overrides parameters: {compare.overrides(c)}")
        m = values(c)
        for key, value in m.items():
            if key.endswith("_ff"):
                name = key.removesuffix("_ff")
                current = m.get(name + "_on")
                cap = f"{value:.3f}" if measured(value) else "missing"
                on = f"{-current * 1e3:.4f}" if measured(current) else "missing"
                rows.append(f"| {point(c)} | {name} | {cap} | {on} |")
    return rows


def check_core(name, deck):
    """Require the deck of the live extraction, or one of the two superseded decks.

    A deck cannot vouch for its own netlists: a wrapper calling another core or
    a dropped capacitor looks like any other circuit. The live copies come from
    the checked extraction, and the superseded ones match only byte for byte.
    """
    if hashlib.sha256(deck.encode()).hexdigest() not in SUPERSEDED_CORES:
        timing_bench.check_deck(name, deck, core_bench.checked_legs(dut.load()))


def check_timing(path, envelope, kind):
    """Tie a timing envelope to the generated deck, its labelled netlists and its readings."""
    name = path.name.split(".")[0]
    raw = path.with_name(name + ".body.spice").read_bytes()
    if hashlib.sha256(raw).hexdigest() != envelope["environment"]["netlist_sha256"]:
        raise ValueError(f"{path.name}: the envelope ran another deck")
    deck = raw.decode()
    compare.deck_operating_point(path.name, deck)
    if kind in ("grid", "core"):
        check_core(name, deck)
        legs, options = CORE_LEGS, {}
    else:
        frozen = steps.REFERENCE.read_text()
        builders = {"comparison": {"comparison": lambda: separate.comparisons(frozen)},
                    "ratio": {"ratio": lambda: separate.ratios(frozen),
                              "narrow": lambda: separate.ratios(frozen, separate.NARROW)}}[kind]
        if name not in builders:
            raise ValueError(f"{path.name}: a {kind} envelope is one of {', '.join(builders)}")
        legs, options = builders[name](), {"with_mirror": True}
        if kind == "comparison":
            options["directions"] = ("rise",)
        timing_bench.check_deck(name, deck, legs, **options)
    request = timing_bench.request_for(name, legs, extracted=kind in ("grid", "core"), **options)
    if kind != "grid":  # local probes and older runs carry other worker settings
        saved = json.loads(path.with_name(name + ".request.json").read_bytes())
        if any(saved[key] != request[key] for key in ("analysis", "measurements")):
            raise ValueError(f"{name}: request does not match the generated bench")
        request = saved
    build.check_identity(name, envelope, request)


def fleet(env):
    """The fleet job, its instance and the worker's PDK stamp, for a batch envelope."""
    remote = env.get("remote")
    if not remote:
        return ""
    stamp = ((remote.get("worker_environment") or {}).get("pdk") or {}).get("stamp_text")
    return (f", job `{remote.get('job_id')}` on {remote.get('instance_type')}, "
            f"worker PDK stamp `{stamp}`")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison", type=Path, nargs="?")
    parser.add_argument("output", type=Path)
    parser.add_argument("--core", type=Path, action="append", default=[])
    for key in ("rank", "switch", "grid", "ratio"):
        parser.add_argument("--" + key, type=Path)
    args = parser.parse_args(argv)
    pin = json.loads((Path(__file__).parents[1] / "pdk.json").read_text())
    lines = ["# Geometry measurements", "", (f"PDK pin `{pin['revision']}`. "
             "MT current is the replica at 0.4 V drain bias with a 20 µA reference. "
             "The comparison and ranking use rising dout only. "
             "The core tables compare the slower of two valid flips at each point with "
             "the proposed limits in rows 6–8. A single point cannot establish a grid pass. "
             "A τ fit needs valid 1 and 0.1 mV flips in the same direction and a positive slope.")]
    def both_edges(e):
        return table(e, core=True)

    for path, kind, reports in [
        (args.comparison, "comparison", [("Mirror and finger comparison", table)]),
        (args.switch, None, [("Switch control", switch)]),
        *((path, "core", [(f"Core comparison, {path.parent.name}", both_edges)])
          for path in args.core),
        (args.ratio, "ratio", [("Mirror and switch finger count, both directions",
                                lambda e: table(e, edges=("rise", "fall")))]),
        (args.grid, "grid", [("Rows 6 to 8 on the core, 45 points", grid),
                             ("Every flip of the 45-point core run", both_edges)]),
        (args.rank, None, [("1 fF sensitivity of the 50 mV rising delay in ps", ranking)]),
    ]:
        if not path:
            continue
        # One read serves the checks and every table made from this envelope.
        raw = path.read_bytes()
        e = json.loads(raw)
        env = e["environment"]
        if kind:
            check_timing(path, e, kind)
        for title, report in reports:
            lines.extend(["", f"## {title}", "",
                          f"`{path.name}` SHA-256 `{hashlib.sha256(raw).hexdigest()}`", "",
                          (f"ngspice {env['engine_version']}, {env['backend']['resolved']}, "
                          f"netlist SHA-256 `{env['netlist_sha256']}`{fleet(env)}"), "", *report(e)])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
