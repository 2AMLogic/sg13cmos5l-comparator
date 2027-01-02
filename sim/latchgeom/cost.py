#!/usr/bin/env python3
"""Decision time, kickback, power and noise of one latch netlist against an earlier one.

    python3 sim/latchgeom/cost.py <before campaign> <after campaign> <output.md> \
        [--noise <noise campaign> --noise-before <topology record.json>] \
        [--kick-probe <kickback envelope of another netlist> ...]

The two latch campaigns are those of ``sim/kltsim/build.py``, on the 45-point
grid. The after campaign's reversed-polarity control and half-timestep repeats
are reported under their own heading. Each netlist is named from its own decks, checked against the envelope
hashes. Kickback ranges are diagnostics only. Report missing waveform
evidence separately for rows 9 and 10.

A kickback probe is the same bench on another netlist at a few points
(``separate.py --ratio``). Its rows sit beside the after campaign's.

The noise campaign holds ``noise``, ``noise_zero`` and ``noise_activity`` from
``sim/kltsim/topology.py build``. It is reduced by the functions of
``topology_report.py``, and set beside the ``baseline`` circuit of a
topology-comparison record. All interpretation belongs in a separate record.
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
from kltsim import compare
from kltsim import topology_report as noise_report
from latchgeom import evidence

#: measurement, label, unit, run, limit
QUANTITIES = [
    ("td_od50_ns", "Decision time at 50 mV, rising `dout`", "ns", "regeneration", 1.5),
    ("td_od01_ns", "Decision time at 0.1 mV, rising `dout`", "ns", "regeneration", 2.0),
    ("tau_ps", "Regeneration time constant, rising `dout`", "ps", "regeneration", 250.0),
    ("qkick_fc", "Kickback charge diagnostic, worse side", "fC", "kickback", None),
    ("kick_sigdep_uv", "Kickback residue diagnostic", "µV", "kickback", None),
    ("kick_1k_peak_mv", "Peak excursion diagnostic at 1 kΩ", "mV", "kickback", None),
    ("p_avg_uw", "Average power, supply integral", "µW", "regeneration", None),
]
RUNS = ("kickback", "regeneration")
#: decimals by unit; two elsewhere
DIGITS = {"ns": 3, "ps": 1}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gate_timing(data: dict) -> list[str]:
    """Remove the decision times of wrong answers and list them."""
    wrong = compare.decision_levels(data, first_low=True)
    for entry in wrong:
        k, od = entry.rsplit(" ", 1)
        data[k][f"td_{od}_ns"] = None
        if od != "od50":
            data[k]["tau_ps"] = None
    return wrong


def qualification(data: dict) -> list[str]:
    """Group points with identical missing or failed waveform checks, per row."""
    groups = {}
    for point, measurements in data.items():
        for row, reasons in compare.kickback_issues(measurements).items():
            if reasons:
                groups.setdefault((row, tuple(reasons)), []).append(point)
    return [f"Row {row} unqualified at {', '.join(points)} ({', '.join(reasons)})."
            for (row, reasons), points in groups.items()]


def campaign(path: Path) -> dict:
    """Identified DUT and gated values of one latch campaign."""
    env, dut, hashes, requests = compare.load_campaign(path)
    data = {r: compare.values(env[r]) for r in compare.RUNS}
    unqualified = qualification(data["kickback"])
    screened = compare.screen_outputs(data["kickback"])
    compare.screen_outputs(data["kickback_halfstep"])
    reversed_run = data["regeneration_reversed"]
    control = {"points": len(compare.POINTS),
               "fail_main_gates": len(compare.decision_levels(reversed_run, first_low=True)),
               "fail_mirrored_gates": compare.decision_levels(reversed_run, first_low=False),
               "klt_failed": env["regeneration_reversed"]["failed"]}
    wrong = gate_timing(data["regeneration"])
    gate_timing(data["regeneration_halfstep"])
    return {"name": path.name, "dut": dut, "data": data, "unqualified": unqualified,
            "windows": {r: compare.residue_window(requests[r])
                        for r in ("kickback", "kickback_halfstep")},
            "screened": screened, "wrong": wrong, "control": control,
            "envelopes": {r: hashes[r] for r in RUNS}}


def number(x, digits=2):
    return "no value" if x is None else f"{x:.{digits}f}"


def windowed(name: str, label: str, *sides: tuple[str, str]) -> tuple[str, bool]:
    """Name the residue window in its label. Two windows are two quantities."""
    windows = {window for _, window in sides}
    if name != "kick_sigdep_uv":
        return label, True
    if len(windows) == 1:
        return f"{label}, {windows.pop()}", True
    return ", ".join([label, *(f"{tag} {window}" for tag, window in sides)]), False


def latch_tables(before: dict, after: dict) -> list[str]:
    lines = ["## Decision time, kickback and power, 45 points", ""]
    for tag, c in (("Before", before), ("After", after)):
        lines.append(f"- {tag}: campaign `{c['name']}`, DUT `{c['dut']['id']}` SHA-256 "
                     f"`{c['dut']['sha256']}`; envelopes kickback `{c['envelopes']['kickback']}`, "
                     f"regeneration `{c['envelopes']['regeneration']}`")
    lines += ["", "Kickback ranges and differences are diagnostics only. The legacy 55 ns "
              "output screen excludes low outputs. Rows 9 and 10 separately require low outputs "
              "at 29 and 30 ns, a fresh rise by 45 ns and high outputs at 60 ns. Row 10 also "
              "requires both pin inputs within 2% at 30 ns and displacements through 60 ns. "
              "A decision time counts only if `dout` "
              "starts at or below 0.1 of supply and ends at or above 0.9. The schematic bench "
              "times rising `dout` only.", "",
              "| Quantity | Limit | Before: range | Before: within | After: range | After: within "
              "| Change: range | Points compared |", "|---|---|---|---|---|---|---|---|"]
    sides = [(tag, c["windows"]["kickback"]) for tag, c in (("before", before), ("after", after))]
    for name, label, unit, run, limit in QUANTITIES:
        label, comparable = windowed(name, label, *sides)
        cells = [f"{label} ({unit})", "none" if limit is None else f"{limit:g}"]
        d = DIGITS.get(unit, 2)
        for c in (before, after):
            have = [c["data"][run][k][name] for k in compare.POINTS
                    if c["data"][run][k].get(name) is not None]
            cells.append(f"{min(have):.{d}f} to {max(have):.{d}f}" if have else "no value")
            cells.append("—" if limit is None else
                         f"{sum(v <= limit for v in have)} of {len(compare.POINTS)}")
        delta = [after["data"][run][k][name] - before["data"][run][k][name]
                 for k in compare.POINTS
                 if comparable and None not in (after["data"][run][k].get(name),
                                                before["data"][run][k].get(name))]
        cells.append("different windows" if not comparable else
                     f"{min(delta):+.{d}f} to {max(delta):+.{d}f}" if delta else "no value")
        cells.append(f"{len(delta)} of {len(compare.POINTS)}")
        lines.append("| " + " | ".join(cells) + " |")
    for tag, c in (("before", before), ("after", after)):
        if c["screened"]:
            lines += ["", f"Excluded by the output screen {tag}: " + ", ".join(c["screened"]) + "."]
        if c["unqualified"]:
            lines += ["", f"Missing qualification {tag}", ""]
            lines += [f"- {note}" for note in c["unqualified"]]
        if c["wrong"]:
            lines += ["", f"Wrong decisions {tag}: " + ", ".join(c["wrong"]) + "."]
    head = " | ".join(
        f"{label.split(',')[0]} ({unit}): before | after" if name != "kick_sigdep_uv" else
        f"{label} ({unit}): " + " | ".join(f"{tag}, {window}" for tag, window in sides)
        for name, label, unit, _, _ in QUANTITIES)
    lines += ["", f"| Corner | {head} |", "|---|" + "---|" * (2 * len(QUANTITIES))]
    for k in compare.POINTS:
        cells = [number(c["data"][run][k].get(name), DIGITS.get(unit, 2))
                 for name, _, unit, run, _ in QUANTITIES
                 for c in (before, after)]
        lines.append(f"| {k} | " + " | ".join(cells) + " |")
    return lines


def control_tables(c: dict) -> list[str]:
    """Polarity control and half-timestep repeat of one campaign."""
    ctl = c["control"]
    decisions = 3 * ctl["points"]
    mirrored = ctl["fail_mirrored_gates"]
    lines = ["", f"## Controls of campaign `{c['name']}`", "",
             f"- Reversed input polarity: {ctl['fail_main_gates']} of {decisions} decisions fail "
             f"the gates of the main run and {len(mirrored)} fail the mirrored gates"
             + (f" ({', '.join(mirrored)})" if mirrored else "")
             + f". klt failed {ctl['klt_failed']} of {ctl['points']} points, as the control must.",
             "- Half timestep: the largest difference between each run and its repeat at half "
             "the maximum timestep, over the points where both have a value.", "",
             "| Quantity | Largest difference | At | Points compared |", "|---|---|---|---|"]
    for name, label, unit, run, _ in QUANTITIES:
        here, half = c["data"][run], c["data"][run + "_halfstep"]
        label, comparable = windowed(name, label, ("full step", c["windows"]["kickback"]),
                                     ("half step", c["windows"]["kickback_halfstep"]))
        if not comparable:
            lines.append(f"| {label} ({unit}) | different windows | — | 0 of {len(compare.POINTS)} |")
            continue
        diff, at = compare.max_abs_diff(here, half, name)
        both = sum(None not in (here[k].get(name), half[k].get(name)) for k in compare.POINTS)
        lines.append(f"| {label} ({unit}) | "
                     + ("no value | —" if diff is None else f"{diff:.3g} | {at}")
                     + f" | {both} of {len(compare.POINTS)} |")
    return lines


def probe_tables(after: dict, paths: list[Path]) -> list[str]:
    """Kickback of other netlists at the points they ran, beside the after campaign."""
    lines = ["", "## Kickback of the wider-mirror copies", "",
             "Kickback diagnostics only, with the same output screen. The copies change total width and are not a netlist "
             "of this repo.", "",
             "| Corner | Netlist | Charge, worse side (fC) | Residue (µV) | Residue window "
             "| Peak at 1 kΩ (mV) |",
             "|---|---|---|---|---|---|"]
    rows, notes = {}, []
    for path in paths:
        env = json.loads(path.read_text())
        name = path.name.split(".")[0]
        body = path.with_name(f"{name}.body.spice")
        deck = body.read_bytes()
        if hashlib.sha256(deck).hexdigest() != env["environment"]["netlist_sha256"]:
            raise SystemExit(f"{name}: the envelope ran another deck than {body.name}")
        text = deck.decode()
        compare.deck_operating_point(name, text)
        dut = compare.bench_dut(name, text, "kickback")
        compare.check_applied(name, env, [])
        window = compare.residue_window(compare.probe_request(path.parent, name, env))
        data = compare.values(env)
        unqualified = qualification(data)
        compare.screen_outputs(data)
        notes.append(f"- `{dut['id']}` SHA-256 `{dut['sha256']}`, envelope `{path.name}` "
                     f"`{sha(path)}`" + (f"; unqualified: {', '.join(unqualified)}"
                                         if unqualified else ""))
        for k, m in data.items():
            rows.setdefault(k, []).append((dut["id"], window, m))
    for k, entries in rows.items():
        ours = (after["dut"]["id"], after["windows"]["kickback"], after["data"]["kickback"][k])
        for netlist, window, m in [ours, *entries]:
            lines.append(f"| {k} | `{netlist}` | {number(m.get('qkick_fc'))} | "
                         f"{number(m.get('kick_sigdep_uv'))} | {window} | "
                         f"{number(m.get('kick_1k_peak_mv'))} |")
    return lines + ["", *notes]


def noise_tables(path: Path, before_record: Path, expected: dict) -> list[str]:
    binding = replace(dut.load(), dut_id=expected["id"], netlist_bytes=expected["netlist"].encode(),
                      netlist_sha256=expected["sha256"])
    if "\n".join(binding.param_lines()) != expected["params"]:
        raise ValueError("noise operating point differs from the timing campaign")
    envs, hashes, body = evidence.noise_runs(path, binding)
    after = noise_report.reduce_noise(envs["noise"], noise_report.PAIRS_MV, noise_report.N_PILOT)
    zero = noise_report.reduce_zero(envs["noise_zero"])
    activity = noise_report.reduce_activity(envs["noise_activity"])
    seed = noise_report.seed_note(envs["noise"])
    record = json.loads(before_record.read_text())["circuits"]["baseline"]
    lines = ["", "## Noise, three points", "",
             f"- Before: `{before_record.name}` SHA-256 `{sha(before_record)}`, circuit `baseline`, "
             f"DUT `{record['dut_id']}` SHA-256 `{record['dut_netlist_sha256']}`",
             f"- After: campaign `{path.name}`, deck line `{body.removeprefix('* ')}`; envelopes "
             + ", ".join(f"{run} `{hashes[run]}`" for run in envs),
             f"- {noise_report.N_PILOT} pilot trials choose the pair of rungs and "
             f"{noise_report.N_GRADE} grading trials give σ, at every point. Seed {seed['seed']} is "
             f"recorded; {seed['unseeded_sources']} `trnoise` sources do not follow it on ngspice "
             f"{seed['engine_version']}, so a rerun draws other values.",
             "- σ is the white-noise part only. ± is one standard error of the two-rung estimate.",
             "", "| Corner | Before: σ (mV) | Pair (mV) | After: σ (mV) | Pair (mV) | Change (mV) "
             "| Change / its standard error | After: unresolved at 0 / ±0.2 / ±0.5 / ±1 mV |",
             "|---|---|---|---|---|---|---|---|"]
    for pt, a in after.items():
        b = record["noise"].get(pt)
        be = b["estimate"] if b and b.get("valid") else None
        ae = a["estimate"] if a.get("valid") else None
        cell = lambda e: ("no value | —" if e is None else
                          f"{e['sigma_mv']:.3f} ± {e['se_mv']:.3f} | ±{e['pair_mv']:g}")
        if be and ae:
            d = ae["sigma_mv"] - be["sigma_mv"]
            change = f"{d:+.3f} | {d / math.hypot(ae['se_mv'], be['se_mv']):+.1f}"
        else:
            change = "no value | —"
        lost = [a["rungs"]["+0"]["grade_unresolved"]] + [
            a["rungs"][f"{mv:+g}"]["grade_unresolved"] + a["rungs"][f"{-mv:+g}"]["grade_unresolved"]
            for mv in noise_report.PAIRS_MV]
        lines.append(f"| {pt} | {cell(be)} | {cell(ae)} | {change} | "
                     + " / ".join(str(n) for n in lost) + f" of {a['grade_samples']} each |")
    bad = {pt: a["invalid_causes"] for pt, a in after.items() if not a.get("valid")}
    for pt, causes in bad.items():
        lines += ["", f"No value after at {pt}: " + "; ".join(causes) + "."]
    lines += ["", "| Corner | Trials | Distinct draws | Zero-noise control: samples, same decision "
              "in each, sources at zero | Unresolved with no noise | Sources active of listed |",
              "|---|---|---|---|---|---|"]
    for pt, a in after.items():
        z, act = zero.get(pt, {}), activity.get(pt, {})
        lines.append(
            f"| {pt} | {a['samples']} | {a['distinct_draws']} | {z.get('samples')}, "
            f"{z.get('identical_decisions')}, {z.get('sources_zero')} | "
            f"{', '.join(z.get('unresolved', [])) or 'none'} | "
            f"{act.get('sources', 0) - act.get('silent', 0)} of {act.get('sources')} |")
    return lines


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--noise", type=Path)
    parser.add_argument("--noise-before", type=Path)
    parser.add_argument("--kick-probe", type=Path, action="append", default=[])
    args = parser.parse_args(argv)
    if bool(args.noise) != bool(args.noise_before):
        raise SystemExit("--noise and --noise-before go together")
    after = campaign(args.after.resolve())
    lines = ["# Cost of the netlist change", "",
             "GENERATED by `sim/latchgeom/cost.py`. Mismatch is off in every run here, "
             "so nothing on this page is an offset result.", "",
             *latch_tables(campaign(args.before.resolve()), after)]
    lines += control_tables(after)
    if args.kick_probe:
        lines += probe_tables(after, [p.resolve() for p in args.kick_probe])
    if args.noise:
        lines += noise_tables(args.noise.resolve(), args.noise_before.resolve(), after["dut"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
