#!/usr/bin/env python3
"""Tabulate the sizing steps of ``steps.py``: timing, kickback, power, noise, offset.

    python3 sim/latchgeom/stepcost.py <step campaign> <45-point campaign of the bound DUT> \
        <output.md> --noise-dr0005 <noise campaign of the DR-0005 netlist>

The step campaign holds the envelopes of ``steps.py`` (``steps``, ``more``,
``kick_<leg>``, ``regen_<leg>``), of ``offset.py`` and, under ``noise-<leg>/``,
of ``kltsim/topology.py build``. The bound leg takes its kickback and power
from its own 45-point campaign of ``kltsim/build.py``, at the same corners.
The DR-0005 leg takes its noise from the run already recorded on that netlist.

Every envelope is tied to the deck beside it by hash, and every deck to the
leg's netlist. A value that fails its output gate is printed as no value.
All interpretation belongs in a separate record.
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
from kltsim import build, compare
from kltsim import topology_report as noise_report

from latchgeom import cost, evidence, offset, record, steps, timing

KICK = ("qkick_fc", "kick_sigdep_uv", "kick_1k_peak_mv")
CORNERS = ["ss/-40/1.32", "ss/-40/1.08", "tt/27/1.20"]


def envelope(path: Path) -> tuple[dict, str, str]:
    """Hash the exact deck and result bytes used by the report. The caller checks the legs."""
    raw = path.read_bytes()
    env = json.loads(raw)
    body = path.with_name(path.name.split(".")[0] + ".body.spice").read_bytes()
    if hashlib.sha256(body).hexdigest() != env["environment"]["netlist_sha256"]:
        raise SystemExit(f"{path.name}: the envelope ran another deck")
    text = body.decode()
    compare.deck_operating_point(path.name, text)
    return env, text, hashlib.sha256(raw).hexdigest()


def describe(leg: str) -> str:
    changed = steps.ALL[leg]
    return ", ".join(f"{k} {steps.DR0005[k]}→{v}" for k, v in changed.items()) or "none"


def leg_table(texts: dict[str, str]) -> list[str]:
    lines = ["## Legs", "",
             "Finger counts that differ from DR-0005. MT and MSW fingers are 10 µm wide, so "
             "their count is their width. The other devices keep their width.", "",
             "| Leg | Fingers changed | Cards | Netlist SHA-256 |", "|---|---|---|---|"]
    for leg, text in texts.items():
        cards = sum(1 for s in text.splitlines() if "_F" in s.split(" ")[0] and s.startswith("X"))
        mark = " (bound)" if leg == steps.BOUND else " (step)" if leg in steps.TAKEN else ""
        lines.append(f"| `{leg}`{mark} | {describe(leg)} | {cards} | `{steps.sha256(text)}` |")
    return lines


def timing_table(campaign: Path, texts: dict[str, str]) -> list[str]:
    lines = ["", "## Decision time at three corners", "",
             "Schematic, one card per finger, no wires. Slower of rising and falling `dout`. "
             "The tail current is a DC replica of XMB and MT at 0.4 V drain bias."]
    rows: dict[str, dict[str, str]] = {}
    for name, legs in (("steps", steps.STEPS), ("more", steps.MORE)):
        path = campaign / f"{name}.envelope.json"
        env, deck, digest = envelope(path)
        timing.check_deck(name, deck, {leg: texts[leg] for leg in legs}, with_mirror=True)
        request = timing.request_for(name, legs, with_mirror=True)
        request["options"]["timeout_s"] = steps.TIMING_TIMEOUT_S
        build.check_identity(name, env, request)
        remote = env["environment"].get("remote") or {}
        lines += ["", f"- `{path.name}` SHA-256 `{digest}`, job `{remote.get('job_id')}`, "
                  f"ngspice {env['environment']['engine_version']}"]
        for c in env["corners"]:
            m = record.applied(c)
            for leg in steps.ALL:
                if f"{leg}_ids" not in m:
                    continue
                (td50, td01, tau), problems = record.graded(m, leg)
                cells = [f"{-m[f'{leg}_ids'] * 1e6:.2f}",
                         record.result(td50, 1.5e-9), record.result(td01, 2e-9),
                         record.result(tau, 250, scale=1)]
                rows.setdefault(leg, {})[record.point(c)] = " | ".join(cells) + (
                    f" | {'; '.join(problems)}" if problems else " | ")
    lines += ["", "| Leg | Corner | Tail replica (µA) | 50 mV (ns) | 0.1 mV (ns) | τ (ps) | Flips without a value |",
              "|---|---|---|---|---|---|---|"]
    for leg in steps.ALL:
        for corner in CORNERS:
            lines.append(f"| `{leg}` | {corner} | {rows[leg][corner]} |")
    return lines


def kick_values(path: Path, leg: str, texts: dict[str, str]) -> tuple[dict, list[str], str | None]:
    env, deck, digest = envelope(path)
    name = path.name.split(".")[0]
    bench = "regeneration" if name.startswith("regen") else "kickback"
    held = compare.bench_dut(name, deck, bench)
    if held["sha256"] != steps.sha256(texts[leg]):
        raise SystemExit(f"{path.name}: not the {leg} netlist")
    compare.check_applied(name, env, CORNERS)
    expected = (build.request_for(name, bench, False, build.STEP) if leg == steps.BOUND
                else steps.leg_request(name, bench))
    request = compare.check_request(path.parent, name, env, expected)
    window = compare.residue_window(request) if bench == "kickback" else None
    # The 45-point campaign of the bound leg is read at the same three corners.
    data = compare.values(env)
    data = {c: data[c] for c in CORNERS}
    return data, [(env["environment"].get("remote") or {}).get("job_id"), digest], window


def cost_table(campaign: Path, bound: Path, texts: dict[str, str]) -> list[str]:
    lines = ["", "## Kickback and power at three corners", "",
             "Schematic kickback diagnostics only. The legacy 55 ns output screen cannot "
             "establish a fresh decision or a 60 ns residue. "
             "Power is the supply integral of one instance with its 20 µA reference, over one "
             "30 ns cycle at 50 mV.", "",
             "| Leg | Corner | Charge diagnostic (fC) | Residue diagnostic (µV) | Residue window "
             "| Peak at 1 kΩ (mV) | Average power (µW) |",
             "|---|---|---|---|---|---|---|"]
    notes = []
    for leg in (*steps.KICKED, steps.BOUND):
        if leg == steps.BOUND:
            kick_path, regen_path = bound / "kickback.envelope.json", bound / "regeneration.envelope.json"
        else:
            kick_path = campaign / f"kick_{leg}.envelope.json"
            regen_path = campaign / f"regen_{leg}.envelope.json"
        # A request that never ran has no envelope. Its cells say so; nothing is filled in.
        kick, kick_id, window = (kick_values(kick_path, leg, texts) if kick_path.is_file()
                                 else (None, None, "not run"))
        regen, regen_id, _ = (kick_values(regen_path, leg, texts) if regen_path.is_file()
                              else (None, None, None))
        if kick:
            notes.extend(f"- `{leg}` {note}" for note in cost.qualification(kick))
            compare.screen_outputs(kick)
        for corner in CORNERS:
            cells = [record_number(kick[corner].get(q)) if kick else "not run" for q in KICK]
            cells.insert(2, window)
            cells.append(record_number(regen[corner].get("p_avg_uw")) if regen else "not run")
            lines.append(f"| `{leg}` | {corner} | " + " | ".join(cells) + " |")
        said = [f"{name} job `{ident[0]}` envelope `{ident[1]}`" if ident else f"{name}: no envelope, not run"
                for name, ident in (("kickback", kick_id), ("regeneration", regen_id))]
        notes.append(f"- `{leg}` " + ". ".join(said))
    return lines + ["", *notes]


def record_number(x, digits=2):
    return "no value" if x is None or not math.isfinite(x) else f"{x:.{digits}f}"


def noise_runs(path: Path, leg: str) -> tuple[dict, dict, str]:
    """Rebuild all three decks, including the sources allocated to this netlist."""
    text = steps.legs(only=[leg])[leg]
    binding = steps.binding_for(leg, text)
    if leg == "dr0005":
        binding = replace(binding, dut_id=steps.DR0005_ID)
    elif leg == steps.BOUND:
        binding = replace(binding, dut_id=dut.load().dut_id)
    return evidence.noise_runs(path, binding)


def noise_table(campaign: Path, dr0005: Path) -> list[str]:
    lines = ["", "## Noise at three points", "",
             f"Transient-noise bench of `sim/kltsim/topology.py`: {noise_report.N_PILOT} pilot trials "
             f"choose the pair of rungs and {noise_report.N_GRADE} grading trials give σ, at every "
             "point. σ is the white-noise part only. ± is one standard error of the two-rung "
             "estimate. Each leg has its own source allocation, calibrated on its netlist at "
             "tt/27/1.20. `trnoise` sources do not follow the recorded seed, so a rerun draws "
             "other values. The next column adds the flicker bound of the topology study, "
             f"√(σ² + {noise_report.SIGMA_FLICKER_MV:.3f}²), as that study does. Three points are not "
             "a grade of row 5.", "",
             "| Leg | Point | σ (mV) | With flicker bound (mV) | Pair (mV) | Change in σ from the leg above (mV) "
             "| Change / its standard error | Unresolved at 0 / ±0.2 / ±0.5 / ±1 mV |",
             "|---|---|---|---|---|---|---|---|"]
    controls = ["", "| Leg | Point | Trials | Distinct draws | Zero-noise control: samples, same decision "
                "in each, sources at zero | Unresolved with no noise | Sources active of listed |",
                "|---|---|---|---|---|---|---|"]
    notes, previous = [], {}
    for leg in steps.TAKEN:
        path = dr0005 if leg == "dr0005" else campaign / f"noise-{leg}"
        envs, hashes, deck = noise_runs(path, leg)
        after = noise_report.reduce_noise(envs["noise"], noise_report.PAIRS_MV, noise_report.N_PILOT)
        zero = noise_report.reduce_zero(envs["noise_zero"])
        activity = noise_report.reduce_activity(envs["noise_activity"])
        seed = noise_report.seed_note(envs["noise"])
        for pt, a in after.items():
            e = a["estimate"] if a.get("valid") else None
            b = previous.get(pt)
            cell = "no value | — | —" if e is None else (
                f"{e['sigma_mv']:.3f} ± {e['se_mv']:.3f} | {a['u_mv']:.3f} | ±{e['pair_mv']:g}")
            if e and b:
                d = e["sigma_mv"] - b["sigma_mv"]
                change = f"{d:+.3f} | {d / math.hypot(e['se_mv'], b['se_mv']):+.1f}"
            else:
                change = "— | —"
            lost = [a["rungs"]["+0"]["grade_unresolved"]] + [
                a["rungs"][f"{mv:+g}"]["grade_unresolved"] + a["rungs"][f"{-mv:+g}"]["grade_unresolved"]
                for mv in noise_report.PAIRS_MV]
            lines.append(f"| `{leg}` | {pt} | {cell} | {change} | "
                         + " / ".join(str(n) for n in lost) + f" of {a['grade_samples']} each |")
            previous[pt] = e
            z, act = zero.get(pt, {}), activity.get(pt, {})
            controls.append(
                f"| `{leg}` | {pt} | {a['samples']} | {a['distinct_draws']} | {z.get('samples')}, "
                f"{z.get('identical_decisions')}, {z.get('sources_zero')} | "
                f"{', '.join(z.get('unresolved', [])) or 'none'} | "
                f"{act.get('sources', 0) - act.get('silent', 0)} of {act.get('sources')} |")
            if not a.get("valid"):
                notes.append(f"No value for `{leg}` at {pt}: " + "; ".join(a["invalid_causes"]) + ".")
        notes.append(f"- `{leg}`: campaign `{path.name}`, deck line `{deck}`, seed "
                     f"{seed['seed']} recorded; jobs " + ", ".join(
                         f"{run} `{noise_report.job(envs[run])}`" for run in envs)
                     + "; envelopes " + ", ".join(f"{run} `{hashes[run]}`" for run in envs))
    return lines + controls + ["", *notes]


def offset_table(campaign: Path) -> list[str]:
    lines = ["", "## Whole-latch offset at three points", ""]
    corrected = campaign / "offset-30ns"
    if corrected.is_dir():
        lines += ["The archived 6 ns runs lack the required clock and per-level readings. "
                  "All offsets from those runs are excluded. First crossings after the "
                  "falling ramp ended, by draw index", ""]
        for leg in steps.TAKEN:
            for point, indices in offset.late_crossings(campaign, leg).items():
                lines.append(f"- `{leg}` {point} — " + ", ".join(map(str, indices)))
        lines += ["", "### Corrected 30 ns pilot", ""]
        return lines + offset.table([offset.reduce_leg(corrected, leg, pilot=True) for leg in steps.TAKEN])
    return lines + offset.table([offset.reduce_leg(campaign, leg) for leg in steps.TAKEN])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("bound", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--noise-dr0005", type=Path, required=True)
    args = parser.parse_args(argv)
    campaign = args.campaign.resolve()
    texts = steps.legs(only=list(steps.ALL))
    lines = ["# Sizing steps from the DR-0005 netlist", "",
             "GENERATED by `sim/latchgeom/stepcost.py`. Schematic runs with one card per finger. "
             "Mismatch is on only in the offset section.", "",
             *leg_table(texts), *timing_table(campaign, texts),
             *cost_table(campaign, args.bound.resolve(), texts),
             *noise_table(campaign, args.noise_dr0005.resolve()),
             *offset_table(campaign)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
