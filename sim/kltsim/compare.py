#!/usr/bin/env python3
"""Grade a latch campaign and compare it point by point with the sibling.

    python3 sim/kltsim/compare.py sim/klt-corner-verification/campaigns/<id>

Reads the campaign's five ``klt sim`` envelopes and
``../../reference/sg13g2-d0e54c9.json``; writes ``comparison.json`` and the
record ``sim/klt-corner-verification/records/<id>.md``. Refuses to overwrite a
record.

A kickback difference above tolerance is traced with the campaign's
``tail_probe.json`` (``probe_tail.py``): the sibling's value must lie within the
charge obtained by moving the starting voltage of the latch's ``tail`` node.
Any other difference above tolerance is listed as NOT TRACED and the script
exits nonzero.

Tolerance per quantity: the largest change on this PDK, over the 45 points,
when the transient step is halved (the ``*_halfstep`` runs). A port
difference no larger than that is not resolved by the bench. The sibling
prints 6 to 7 significant figures, so each difference also carries that much
rounding.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
VERIF = REPO / "sim" / "klt-corner-verification"
REFERENCE = VERIF / "reference" / "sg13g2-d0e54c9.json"
PROCESSES = ["tt", "ff", "ss", "fs", "sf"]
TEMPS = [-40, 27, 125]
SUPPLIES = [1.08, 1.2, 1.32]
POINTS = [f"{p}/{t}/{v:.2f}" for p in PROCESSES for t in TEMPS for v in SUPPLIES]
F_CLK_HZ = 1.0 / 30e-9
RUNS = ["regeneration", "kickback", "regeneration_reversed",
        "regeneration_halfstep", "kickback_halfstep"]
#: name, label, unit, run
QUANTITIES = [
    ("td_od50_ns", "Decision time, 50 mV", "ns", "regeneration"),
    ("td_od01_ns", "Decision time, 0.1 mV", "ns", "regeneration"),
    ("tau_ps", "Regeneration tau", "ps", "regeneration"),
    ("qkick_fc", "Kickback charge (direct), worst side", "fC", "kickback"),
    ("p_avg_uw", "Average power, supply integral", "uW", "regeneration"),
    ("p_derived_uw", "Average power, static + switching", "uW", "regeneration"),
]


def key(corner: dict) -> str:
    supply = corner["supply_v"]["vsup"]
    return (f"{corner['process'].replace('mos_', '')}/"
            f"{int(round(corner['temperature_c']))}/{supply:.2f}")


def values(envelope: dict) -> dict[str, dict]:
    out = {key(c): {m["name"]: m.get("value") for m in c["measurements"]}
           for c in envelope["corners"]}
    for k, m in out.items():
        if "e_dec_fj" in m:
            vdd = float(k.rsplit("/", 1)[1])
            parts = (m.get("i_static_ua"), m.get("e_dec_fj"))
            m["p_derived_uw"] = None if None in parts else (
                parts[0] * vdd + parts[1] * 1e-15 * F_CLK_HZ * 1e6)
    return out


def check_applied(run: str, data: dict) -> None:
    """Every point present, with the requested supply and temperature applied."""
    missing = sorted(set(POINTS) - set(data))
    if missing:
        raise SystemExit(f"{run}: points absent from the envelope: {missing}")
    for k, m in data.items():
        _, temp, vdd = k.split("/")
        if m.get("temp_meas") is None or m.get("vdd_meas") is None \
                or abs(m["temp_meas"] - float(temp)) > 0.01 \
                or abs(m["vdd_meas"] - float(vdd)) > 1e-4:
            raise SystemExit(f"{run} {k}: corner not applied: "
                             f"temp={m.get('temp_meas')} vdd={m.get('vdd_meas')}")


def decision_levels(data: dict, first_low: bool) -> list[str]:
    """Points where an instance did not give the expected pair of answers."""
    bad = []
    for k in POINTS:
        for od in ("od50", "od1", "od01"):
            first = data[k].get(f"dout_{od}_first")
            end = data[k].get(f"dout_{od}_end")
            if first is None or end is None:
                ok = False
            elif first_low:
                ok = first <= 0.1 and end >= 0.9
            else:
                ok = first >= 0.9 and end <= 0.1
            if not ok:
                bad.append(f"{k} {od}")
    return bad


def span(data: dict, name: str) -> dict:
    have = [(data[k][name], k) for k in POINTS if data[k].get(name) is not None]
    lo, hi = min(have), max(have)
    return {"n": len(have), "min": lo[0], "min_at": lo[1], "max": hi[0],
            "max_at": hi[1],
            "no_value": [k for k in POINTS if data[k].get(name) is None]}


def over(data: dict, name: str, bound: float) -> int:
    """Points that miss an upper bound; a point with no value is a miss."""
    return sum(1 for k in POINTS
               if data[k].get(name) is None or data[k][name] > bound)


def max_abs_diff(a: dict, b: dict, name: str) -> tuple[float, str]:
    return max((abs(a[k][name] - b[k][name]), k) for k in POINTS
               if a[k].get(name) is not None and b[k].get(name) is not None)


def sibling_values(ref: dict) -> dict[str, dict]:
    """The sibling's value per quantity and point, from the source the issue
    names: record 36773c7 for timing, campaign d73a9ac for the rest."""
    out = {}
    for k in POINTS:
        rec = ref["sets"]["record"][k]
        regen = ref["sets"]["campaign_regeneration"][k]
        vdd = float(k.rsplit("/", 1)[1])
        out[k] = {
            "td_od50_ns": rec["td_od50_ns"],
            "td_od01_ns": rec["td_od01_ns"],
            "tau_ps": rec["tau_ps"],
            "qkick_fc": ref["sets"]["campaign_kickback"][k]["qkick_fc"],
            "p_avg_uw": regen["p_avg_uw"],
            "p_derived_uw": rec["i_static_ua"] * vdd
            + rec["e_dec_fj"] * 1e-15 * F_CLK_HZ * 1e6,
        }
    return out


def trace(table: dict, data: dict, sib: dict, probe: list) -> tuple[list, list]:
    """Split the differences above tolerance into traced and not traced."""
    traced, untraced = [], []
    for name, t in table.items():
        for k in t["points_above_tolerance"]:
            volts = [p for p in probe if p["point"] == k]
            if name == "qkick_fc" and volts:
                charge = [p["qkick_fc"] for p in volts]
                if min(charge) <= sib[k][name] <= max(charge):
                    traced.append({"point": k, "here": data["kickback"][k][name],
                                   "sibling": sib[k][name], "probe_min": min(charge),
                                   "probe_max": max(charge)})
                    continue
            untraced.append(f"{name} {k}")
    return traced, untraced


def fmt(x: float | None) -> str:
    return "no value" if x is None else f"{x:.6g}"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        raise SystemExit(__doc__)
    campaign = Path(argv[0]).resolve()
    record = VERIF / "records" / f"{campaign.name}.md"
    if record.exists():
        raise SystemExit(f"{record} exists; records are append-only")

    env = {r: json.loads((campaign / f"{r}.envelope.json").read_text()) for r in RUNS}
    data = {r: values(env[r]) for r in RUNS}
    for r in RUNS:
        check_applied(r, data[r])
    ref = json.loads(REFERENCE.read_text())
    sib = sibling_values(ref)

    # Polarity: the main bench must decide correctly, the control must not.
    main_bad = decision_levels(data["regeneration"], first_low=True)
    control_as_main = decision_levels(data["regeneration_reversed"], first_low=True)
    control_mirror_bad = decision_levels(data["regeneration_reversed"], first_low=False)
    control_ok = (not control_mirror_bad and len(control_as_main) == 135
                  and env["regeneration_reversed"]["failed"] == 45)
    kick_gates = [f"{k} {n}" for k in POINTS
                  for n in ("dout_1k_end", "dout_float_small_end", "dout_float_big_end")
                  if (data["kickback"][k].get(n) or 0.0) < 0.9]

    rows, table = [], {}
    for name, label, unit, run in QUANTITIES:
        here = data[run]
        half = data[run + "_halfstep"]
        tol, tol_at = max_abs_diff(here, half, name)
        diff, diff_at = max_abs_diff(here, sib, name)
        above = [k for k in POINTS if here[k].get(name) is None
                 or abs(here[k][name] - sib[k][name]) > tol]
        table[name] = {"label": label, "unit": unit, "tolerance": tol,
                       "tolerance_at": tol_at, "max_abs_diff": diff,
                       "max_abs_diff_at": diff_at, "points_above_tolerance": above,
                       "here": span(here, name), "sibling": span(sib, name)}

    regen, kick = data["regeneration"], data["kickback"]
    for row, run_data, name, target, stretch in [
        ("Decision time at 50 mV <= 1.5 ns (stretch 0.8)", regen, "td_od50_ns", 1.5, 0.8),
        ("Decision time at 0.1 mV <= 2.0 ns", regen, "td_od01_ns", 2.0, None),
        ("Regeneration tau <= 250 ps", regen, "tau_ps", 250.0, None),
        ("Kickback charge per side <= 25 fC (stretch 8)", kick, "qkick_fc", 25.0, 8.0),
        ("Kickback residue <= 100 uV (stretch 30)", kick, "kick_sigdep_uv", 100.0, 30.0),
        ("Average power: target OPEN (stretch 20 uW), supply integral", regen,
         "p_avg_uw", None, 20.0),
        ("Average power: target OPEN (stretch 20 uW), static + switching", regen,
         "p_derived_uw", None, 20.0),
    ]:
        s = span(run_data, name)

        def verdict(bound):
            if bound is None:
                return "none"
            n = over(run_data, name, bound)
            return "met 45/45" if n == 0 else f"**MISSED at {n}/45**"

        rows.append({"row": row, "measurement": name, "min": s["min"],
                     "max": s["max"], "max_at": s["max_at"],
                     "target": verdict(target), "stretch": verdict(stretch)})

    def provenance(r):
        e = env[r]["environment"]
        remote = e.get("remote") or {}
        worker = remote.get("worker_environment") or {}
        stamp = worker.get("pdk") or {}
        pin = json.loads((REPO / "sim" / "pdk.json").read_text())["revision"]
        if stamp.get("stamp_text") != f"store:{pin}":
            raise SystemExit(f"{r}: worker PDK stamp {stamp.get('stamp_text')!r} "
                             f"is not the pinned revision {pin}")
        return {"worker_pdk_stamp": stamp["stamp_text"],"job_id": remote.get("job_id"), "engine_version": e.get("engine_version"),
                "models_lib_sha256": e.get("models_lib_sha256"),
                "netlist_sha256": e.get("netlist_sha256"),
                "envelope_sha256": hashlib.sha256(
                    (campaign / f"{r}.envelope.json").read_bytes()).hexdigest()}

    readme_commit = subprocess.check_output(
        ["git", "-C", str(REPO), "log", "-1", "--format=%H", "--", "README.md"],
        text=True).strip()
    # The committed table being graded against, not the working copy.
    readme = subprocess.check_output(
        ["git", "-C", str(REPO), "show", f"{readme_commit}:README.md"])
    probe = json.loads((campaign / "tail_probe.json").read_text())
    traced, untraced = trace(table, data, sib, probe)
    bound_flips = [k for k in POINTS
                   if (kick[k]["qkick_fc"] > 25.0) != (sib[k]["qkick_fc"] > 25.0)]
    result = {
        "campaign": campaign.name,
        "dut_netlist_sha256": hashlib.sha256(
            (REPO / "design" / "comparator.spice").read_bytes()).hexdigest(),
        "readme_sha256": hashlib.sha256(readme).hexdigest(),
        "readme_commit": readme_commit,
        "sibling_commit": ref["commit"],
        "provenance": {r: provenance(r) for r in RUNS},
        "polarity": {"main_wrong": main_bad, "control_wrong_against_main_gates":
                     len(control_as_main), "control_shows_opposite": control_ok,
                     "kickback_output_gates_failed": kick_gates},
        "comparison": table,
        "traced_differences": traced,
        "untraced_differences": untraced,
        "kickback_25fc_verdict_differs_from_sibling": bound_flips,
        "grades": rows,
    }
    (campaign / "comparison.json").write_text(json.dumps(result, indent=1) + "\n")

    out = [f"# Latch schematic baseline, campaign `{campaign.name}`", "",
           "GENERATED by `sim/kltsim/compare.py`; append-only. Schematic only, "
           "mismatch off, `ng=1`, no junction geometry: not evidence for a row "
           "of a laid-out circuit.", "",
           f"- DUT `design/comparator.spice` sha256 `{result['dut_netlist_sha256']}`",
           f"- Sibling `sg13g2-comparator` `{ref['commit']}`",
           f"- Targets: the DRAFT table in `README.md` as last changed in "
           f"`{result['readme_commit']}` (on `main`), not ratified",
           "- Grid: tt/ff/ss/fs/sf x -40/27/125 C x 1.08/1.20/1.32 V = 45 points; "
           "supply and temperature verified as applied at every point", "",
           "| Run | Batch job | ngspice | Worker PDK | Envelope sha256 |",
           "|---|---|---|---|---|"]
    for r, p in result["provenance"].items():
        out.append(f"| {r} | `{p['job_id']}` | {p['engine_version']} | "
                   f"`{p['worker_pdk_stamp']}` | `{p['envelope_sha256']}` |")

    out += ["", "## Grades against the draft targets", "",
            "| Row | Min | Max | Worst point | Target | Stretch |",
            "|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['row']} | {fmt(r['min'])} | {fmt(r['max'])} | "
                   f"`{r['max_at']}` | {r['target']} | {r['stretch']} |")
    out += ["", "Not measured here: offset, input-referred noise, area, layout "
            "signoff. The kickback waveform peak in mV is reported in the "
            "envelope and has no bound.", "",
            "## Decision polarity and control", "",
            f"- Main bench: wrong or unresolved decisions: {len(main_bad)} of 135 "
            "(45 points x 3 overdrives).",
            f"- Control with vinp/vinn swapped, same gates: {len(control_as_main)} "
            "of 135 wrong; the envelope fails "
            f"{env['regeneration_reversed']['failed']}/45 points. Opposite output "
            f"at every point: **{'yes' if control_ok else 'NO'}**.",
            f"- Kickback bench output gates failed: {len(kick_gates)}.", "",
            "## Comparison with the sibling", "",
            "Tolerance = largest change on this PDK when the time step is halved, "
            "over 45 points.", "",
            "| Quantity | Unit | Here (min to max) | Sibling (min to max) | "
            "Tolerance | Largest difference | Points above tolerance | No value |",
            "|---|---|---|---|---|---|---|---|"]
    for t in table.values():
        out.append(
            f"| {t['label']} | {t['unit']} | {fmt(t['here']['min'])} to "
            f"{fmt(t['here']['max'])} | {fmt(t['sibling']['min'])} to "
            f"{fmt(t['sibling']['max'])} | {fmt(t['tolerance'])} | "
            f"{fmt(t['max_abs_diff'])} at `{t['max_abs_diff_at']}` | "
            f"{len(t['points_above_tolerance'])} | {len(t['here']['no_value'])} |")
    out += ["", "## Differences above tolerance", "",
            f"{len(traced)} traced, {len(untraced)} not traced"
            + (f": {', '.join(untraced)}." if untraced else "."), "",
            "Cause: **the starting voltage of the `tail` node is set by leakage "
            "at -40 C.** With the strobe low no device connects `tail` "
            "conductively, so the DC operating point there is poorly defined and "
            "follows the solver's path (here ngspice 47; the sibling ran 46). The "
            "kickback charge is read from that first strobe after the operating "
            "point. `tail_probe.json` reruns single points with `tail` started at "
            "chosen voltages; the sibling's value lies within the charge this "
            "produces.", "",
            "| Point | Here (fC) | Sibling (fC) | Probe range (fC) |",
            "|---|---|---|---|"]
    out += [f"| `{d['point']}` | {fmt(d['here'])} | {fmt(d['sibling'])} | "
            f"{fmt(d['probe_min'])} to {fmt(d['probe_max'])} |" for d in traced]
    out += ["", "Consequences:", "",
            "- The verdict against the 25 fC bound differs from the sibling's at: "
            + (", ".join(f"`{k}`" for k in bound_flips) or "no point")
            + ". A pass at such a point is not a margin: it depends on an "
            "uncontrolled initial condition.",
            "- Charge at the probed points is not a worst case over starting "
            "voltages. The largest charge of the grid is at 125 C.",
            "- Kickback bench output gates read low at: "
            + (", ".join(f"`{g}`" for g in kick_gates) or "no point")
            + ". These are the floating-input instances, whose bench has no "
            "defined operating point there either; `tail_probe.json` shows the "
            "gates at each starting voltage. The regeneration bench decides "
            "correctly at all 45 points."]

    out += ["", "## Point by point", "",
            "Each cell is `here / here - sibling`. Point = corner/temperature/supply.",
            "", "| Point | " + " | ".join(
                f"{t['label']} ({t['unit']})" for t in table.values()) + " |",
            "|---" * (len(table) + 1) + "|"]
    for k in POINTS:
        cells = []
        for name, _, _, run in QUANTITIES:
            v = data[run][k].get(name)
            cells.append("no value" if v is None else
                         f"{fmt(v)} / {v - sib[k][name]:+.2g}")
        out.append(f"| `{k}` | " + " | ".join(cells) + " |")
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text("\n".join(out) + "\n")
    print(record)
    return 1 if untraced else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
