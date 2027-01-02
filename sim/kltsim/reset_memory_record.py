"""Write the campaign record of a reset-memory (R7) campaign from results.json."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from kltsim import reset_memory as rm

REPO = Path(__file__).resolve().parents[2]
LIMIT_R8_UV = {10.15: 80.0, 12.0: 70.0}   # the R8 sum, graded in #26
HISTORY_TITLE = {"ref": "reference", "neg": "negative", "pos": "positive",
                 "dis": "disturbed", "lneg": "long reset, negative",
                 "lpos": "long reset, positive"}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "missing"


def f(x: float | None, digits: int = 3) -> str:
    return "–" if x is None else f"{x:.{digits}f}"


def span(values: list[float]) -> str:
    return "none" if not values else f"{min(values):.3f} to {max(values):.3f}"


def value_of(unit: dict) -> str:
    """The value column: yes, yes on a wide disturbed interval, or withheld."""
    if unit["U_uv"] is None:
        return "withheld"
    return "yes*" if unit.get("disturbed_wide") else "yes"


def br(history: dict | None) -> str:
    if history is None:
        return "not run"
    if not history["valid"]:
        if history.get("low") is not None and history.get("high") is not None:
            return f"({history['low']:.3f}, {history['high']:.3f}) ✗"
        return "none"
    return f"({history['low']:.3f}, {history['high']:.3f})"


def jobs_of(envelope: dict | None) -> list[dict]:
    remote = ((envelope or {}).get("environment") or {}).get("remote") or {}
    jobs = remote.get("jobs") or remote.get("shards") or remote.get("fleet") or []
    if not jobs and remote.get("job_id"):
        jobs = [remote]
    seen = {j.get("job_id") for j in jobs}
    # a resumed request reports its last pass's jobs and the fleet rows it saw
    jobs += [{"job_id": j} for j in remote.get("job_ids") or [] if j not in seen]
    return jobs


def provenance(campaign: Path, run: str, envelope: dict | None) -> dict:
    env = (envelope or {}).get("environment") or {}
    prov = (envelope or {}).get("provenance") or {}
    stamps = sorted({str(j.get("worker_pdk_stamp") or j.get("pdk_stamp")
                         or (j.get("record") or {}).get("worker_pdk_stamp"))
                     for j in jobs_of(envelope)})
    return {
        "request_sha256": sha(campaign / f"{run}.request.json"),
        "body_sha256": sha(campaign / f"{run}.body.spice"),
        "ran_netlist_sha256": env.get("netlist_sha256"),
        "engine": f"{env.get('engine')} {env.get('engine_version')}",
        "klt": prov.get("klt_version"),
        "pdk": (prov.get("pdk") or {}).get("version"),
        "jobs": [j.get("job_id") for j in jobs_of(envelope)],
        "worker_pdk_stamps": stamps,
        "corners": (envelope or {}).get("corner_count"),
        "errored": (envelope or {}).get("errored"),
    }


def write(campaign: Path, envelopes: dict, results: dict) -> int:
    records = rm.EXPERIMENT / "records"
    record = records / f"{campaign.name}.md"
    if record.exists():
        raise SystemExit(f"{record} exists. Records are append-only: grade a new campaign.")
    records.mkdir(parents=True, exist_ok=True)
    units = results["units"]
    dut = json.loads((REPO / "sim" / "dut.json").read_text())
    pdk = json.loads((REPO / "sim" / "pdk.json").read_text())
    body = (campaign / "memory.body.spice").read_text().splitlines()[1]
    valued = {k: u for k, u in units.items() if u["U_uv"] is not None}
    withheld = {k: u for k, u in units.items() if u["U_uv"] is None}
    prov = {run: provenance(campaign, run, envelopes[run]) for run in rm.RUNS}
    rel = campaign.relative_to(REPO)
    out: list[str] = []
    add = out.append

    add(f"# Reset memory at the SAR ADC strobe (R7): campaign {campaign.name}")
    add("")
    add("Definitions: [DR-0007](../../../spec/decision-records/0007-reset-memory-definitions.md), "
        "`Status: proposed`. The consumer was asked about the reference history in "
        "[sg13cmos5l-sar-adc#34](https://github.com/2AMLogic/sg13cmos5l-sar-adc/issues/34) "
        "before the run. Its answer, [PR #35]"
        "(https://github.com/2AMLogic/sg13cmos5l-sar-adc/pull/35), merged after the campaign "
        "was submitted and before any unit of it was read: one reference at `−V_FO` without "
        "the pulse for both signs, `S1` at `−V_FO` in every history, the level read at the "
        "pins at `t0`, capture at the end of the evaluation half, and a shift that survives a "
        "long reset counted in R7. DR-0007 takes each reading and lists what it changed.")
    add("")
    add("**Scope.** Schematic netlist, noise and mismatch off, at the sampled supplies, "
        "temperatures, corners, common modes (0.500, 0.600, 0.700 V) and source sizes "
        "(10.15, 12 pF) only. R7 has no limit of its own: the bounds below are terms for "
        "the R8 sum of #26, against the consumer's proposed 80 µV (10.15 pF) and 70 µV "
        "(12 pF). Nothing here is a verdict on R7 or R8, and nothing describes a laid-out "
        "circuit.")
    add("")
    add("## Result")
    add("")
    add(f"- **{len(valued)} of {len(units)} units have an R7 value.** "
        f"{len(withheld)} are withheld and listed with the reason under "
        "[Withheld units](#withheld-units). A withheld unit is not a pass.")
    if withheld:
        close = ("bracket", "no probe decided")
        unclosed = [k for k, u in withheld.items()
                    if u["withheld"] and all(w.split(": ")[-1].startswith(close)
                                             or "run missing" in w for w in u["withheld"])]
        others = [k for k in withheld if k not in unclosed]
        add(f"- Of the withheld units, {len(unclosed)} have no bracket that closes and no "
            "other reason: probes within 2 µV of the threshold had not reached the rails at "
            "capture, or the finders at ±20 µV both lie on one side of it. That is decision "
            "time, which R3 grades; such a unit says nothing about a threshold change. "
            + (f"The other {len(others)} fail a qualification or control check: "
               f"{', '.join(f'`{k}`' for k in others)}." if others else
               "No unit fails a qualification or control check."))
    if valued:
        ls, us = [u["L_uv"] for u in valued.values()], [u["U_uv"] for u in valued.values()]
        worst = max(valued, key=lambda k: valued[k]["U_uv"])
        add(f"- Over the valued units the lower bound `L` of |R7| is {span(ls)} µV and the "
            f"upper bound `U` is {span(us)} µV. The largest `U` is at `{worst}`.")
        for cs, limit in LIMIT_R8_UV.items():
            sub = [u["U_uv"] for u in valued.values() if u["cs_pf"] == cs]
            total = sum(1 for u in units.values() if u["cs_pf"] == cs)
            if sub:
                add(f"- {cs:g} pF: {len(sub)} of {total} units valued, largest `U` "
                    f"{max(sub):.3f} µV, {100 * max(sub) / limit:.1f} % of the {limit:g} µV "
                    "R8 limit.")
            else:
                add(f"- {cs:g} pF: no unit of {total} has a value.")
        widths = [h["high"] - h["low"] for u in valued.values()
                  for h in (u["memory"]["ref"], u["memory"]["neg"], u["memory"]["pos"])]
        add(f"- Bracket widths of the graded histories: {span(widths)} µV "
            f"(limit {results['max_width_uv']:g} µV).")
        spread = [u["spread"] for u in valued.values() if u.get("spread")]
        if spread:
            add(f"- The spread `T₊ − T₋` between the two conditioned thresholds lies in "
                f"[{min(s['signed'][0] for s in spread):.3f}, "
                f"{max(s['signed'][1] for s in spread):.3f}] µV over its outermost units "
                f"(largest `U` {max(s['U'] for s in spread):.3f} µV). It is reported beside "
                "R7 and left out of it, as the consumer asks.")
    add("")
    add("`L` = 0 with `U` above zero means that the brackets overlap: the change is at "
        "most `U`. It does not mean that the change is zero.")
    add("")

    add("## Controls")
    add("")
    dis = [u["controls"]["disturbed"] for u in units.values()
           if u["controls"].get("disturbed")]
    excess = [u["controls"]["disturbed_excess_uv"] for u in units.values()
              if u["controls"].get("disturbed_excess_uv") is not None]
    imb = [v for u in units.values() if u["memory"]
           for v in (u["memory"]["dis"].get("imbalance_mv") or []) if v is not None]
    passed_dis = sum(1 for e in excess if e > results["resolution_uv"])
    wide = [k for k, u in valued.items() if u.get("disturbed_wide")]
    add(f"- **Disturbance** ({rm.DISTURB_A * 1e9:g} nA drawn from `np` from the end of the "
        "preceding strobe's fall, without switching again): "
        f"an interval at {len(dis)} of {len(units)} units. `np − nn` at `t0` is "
        f"{span(imb)} mV. `L` of the disturbed history against the reference is "
        f"{span([d['L'] for d in dis])} µV, and it exceeds `U` of the undisturbed "
        f"positive history by {span(excess)} µV. The control passes "
        f"(excess above {results['resolution_uv']:g} µV) at {passed_dis} units.")
    if wide:
        widths = [valued[k]["memory"]["dis"]["width_uv"] for k in wide]
        add(f"- {len(wide)} valued units pass the disturbance control on an interval wider "
            f"than {results['max_width_uv']:g} µV ({span(widths)} µV), marked `yes*` below and "
            "`disturbed_wide` in `results.json`. Every probe of such an interval resolved, "
            "with one low-to-high transition; its `L` is a bound whatever its width. The "
            "width limit is for the three graded brackets, whose uncertainty enters R8. "
            "Under DR-0007 as first written these units would be withheld.")
    for key, title in (("long_neg", "negative"), ("long_pos", "positive")):
        got = [u["controls"][key] for u in units.values() if u["controls"].get(key)]
        zero = sum(1 for g in got if g["L"] == 0)
        add(f"- **Long reset, {title}** ({3.125 + 6.25 * rm.LONG_PERIODS:g} ns of reset; a "
            f"diagnostic, not a gate): bracketed at {len(got)} units. `L` = 0 at {zero} of "
            f"them, so the shift is within bracket uncertainty of zero there; `L` is "
            f"{span([g['L'] for g in got])} µV and `U` is {span([g['U'] for g in got])} µV. "
            "The signed change against the long-reset reference is in `results.json`.")
    for sign, title in (("neg", "negative"), ("pos", "positive")):
        removed = [r for u in units.values() for r in [u.get("long_removed", {}).get(sign)] if r]
        if not removed:
            continue
        above = sum(1 for r in removed if r[0] > 0)
        below = sum(1 for r in removed if r[1] < 0)
        add(f"- **Removed by the long reset, {title}** (the nominal change minus the "
            f"long-reset change): compared at {len(removed)} units. The interval lies above "
            f"zero at {above} of them (the extra reset took part of the shift away), below "
            f"zero at {below}, and holds zero at {len(removed) - above - below}.")
    rep = [u["controls"]["repeat"] for u in units.values() if u["controls"].get("repeat")]
    add(f"- **Repeat** (the reference in both runs, a check on the fixture): compared at "
        f"{len(rep)} units. The brackets overlap at {sum(1 for r in rep if r['L'] == 0)}; "
        f"`U` is {span([r['U'] for r in rep])} µV.")
    add("")

    add("## Fixture checks")
    add("")
    probes = [(u, h, p) for u in units.values() for run in ("memory", "long") if u[run]
              for h, hist in u[run].items() for p in hist["probes"]]
    failed = [p for _, _, p in probes if p["failed"]]
    resolved = [p for _, _, p in probes if p["decision"] in ("high", "low")]
    kept = [p for p in resolved if p["decision"] == p["dout_before"]]
    offs = [abs(p["level_uv"] - p["programmed_uv"]) for _, _, p in probes
            if p["level_uv"] is not None and p["programmed_uv"] is not None]
    times = [p["resolve_ns"] - (rm.times(h, 0 if p["arm"][-2] == "f" else 1)["t0"])
             for _, h, p in probes if p["resolve_ns"] is not None]
    add(f"- {len(probes)} probes ran. {len(failed)} failed a qualification check "
        "(clock, initialisation, preceding pin level and decision, outputs holding that "
        "decision before the next rise, sources still, pins, reset). The checks are those "
        "of DR-0007, read from each probe's own waveforms.")
    add(f"- {len(resolved)} probes resolved high or low by capture; "
        f"{len(probes) - len(resolved) - len(failed)} did not. {len(kept)} of the resolved "
        "probes left `dout` at the polarity it already had: they count as resolved because "
        "`lp` and `ln` inside the latch reached opposite rails in that strobe.")
    if offs:
        add(f"- The pin differential at `t0` is within {max(offs):.4f} µV of its programme "
            "at every probe. The bracket uses the measured value.")
    if times:
        add(f"- `|lp − ln|` passes half the supply {min(times):.3f} to {max(times):.3f} ns "
            "after the start of the probed ramp, at the probes where it does.")
    add("")

    add("## Per-point data")
    add("")
    add("Levels in µV at the pins at `t0`. A bracket is (highest level deciding low, "
        "lowest deciding high). ✗ marks a bracket that is not valid. `dis L` is the "
        "disturbed history against the reference. `long L` is negative / positive. "
        "Every probe of every history is in "
        f"[`results.json`](../../../{rel}/results.json).")
    for cs, vcm in rm.CASES:
        add("")
        add(f"### {cs:g} pF source, common mode {vcm:.3f} V")
        add("")
        add("| corner | °C | VDD | V_FO | reference | negative | positive | L₋ | U₋ | L₊ | U₊ "
            "| **L** | **U** | dis L | long L | value |")
        add("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for key, u in units.items():
            if u["cs_pf"] != cs or u["vcm"] != vcm:
                continue
            m, c = u["memory"] or {}, u["controls"]
            neg, pos = u.get("neg") or {}, u.get("pos") or {}
            long_l = "/".join(f(c[k]["L"]) if c.get(k) else "–" for k in ("long_neg", "long_pos"))
            add(f"| {u['process']} | {u['temp_c']:g} | {u['vdd']:.2f} | {u['vfo']:.4f} "
                f"| {br(m.get('ref'))} | {br(m.get('neg'))} | {br(m.get('pos'))} "
                f"| {f(neg.get('L'))} | {f(neg.get('U'))} | {f(pos.get('L'))} | {f(pos.get('U'))} "
                f"| **{f(u['L_uv'])}** | **{f(u['U_uv'])}** "
                f"| {f(c['disturbed']['L']) if c.get('disturbed') else '–'} | {long_l} "
                f"| {value_of(u)} |")
    add("")
    add("`*`: the disturbance control passed on an interval wider than 4 µV (see Controls).")
    add("")

    add("## Withheld units")
    add("")
    if not withheld:
        add("None.")
    else:
        reasons: dict[str, list[str]] = {}
        for key, u in withheld.items():
            for why in u["withheld"]:
                # group by the rule that failed, not by the instance or the number in it
                head = why.split(":")[0] if why.count(":") else why
                reasons.setdefault(head, []).append(key)
        add("Units are named `corner/°C/VDD/C_s/V_CM`. A unit can appear under more than "
            "one reason.")
        add("")
        add("| unit | reasons |")
        add("|---|---|")
        for key, u in withheld.items():
            add(f"| `{key}` | {'<br>'.join(u['withheld'])} |")
    add("")

    add("## Reproduce")
    add("")
    add("```sh")
    add("source sim/env.sh")
    add("C=sim/reset-memory/campaigns/<new id>")
    add("python3 sim/kltsim/reset_memory.py build $C")
    add("(cd $C && klt sim --batch-set memory.request.json long.request.json \\")
    add("    -o artifacts --wait-for-capacity 600)")
    add("for r in memory long; do")
    add("  PYTHONPATH=sim python3 sim/kltsim/reset_memory.py reduce \\")
    add("      $C/artifacts/$r/report.json $C/$r.envelope.json.gz")
    add("done")
    add("PYTHONPATH=sim python3 sim/kltsim/reset_memory.py grade $C")
    add("```")
    add("")
    add("The grader refuses to overwrite a record. To re-read this campaign, copy its "
        "directory without `results.json` and grade the copy.")
    add("")
    add("## Provenance")
    add("")
    add(f"- DUT: `{dut['id']}`, `design/{Path(dut['netlist']).name}`, netlist sha256 "
        f"`{body.rsplit('sha256=', 1)[-1]}` as embedded in both decks.")
    add(f"- Bias: {dut['params']['dut_ib'] * 1e6:g} µA into `ibias`. Output load "
        f"{rm.COUT_F * 1e15:g} fF on each of `dout` and `doutb`. `R_s` {rm.RS_OHM:g} Ω.")
    add(f"- PDK: `{pdk['pdk']}` at `{pdk['revision']}`. Each request requires the worker's "
        "PDK stamp to match it.")
    add(f"- Solver: `reltol={rm.RELTOL:g}`, `vntol=1e-10`, `abstol=1e-15`, `chgtol=1e-18`, "
        f"largest time step {rm.TMAX_PS:g} ps.")
    add("")
    add("| run | units | errored | simulator | klt | PDK seen | ran netlist sha256 | jobs |")
    add("|---|---|---|---|---|---|---|---|")
    for run, p in prov.items():
        add(f"| `{run}` | {p['corners']} | {p['errored']} | {p['engine']} | {p['klt']} "
            f"| `{p['pdk']}` | `{p['ran_netlist_sha256']}` | {len(p['jobs'])} |")
    add("")
    add("| file | sha256 |")
    add("|---|---|")
    for run, p in prov.items():
        add(f"| `{run}.request.json` | `{p['request_sha256']}` |")
        add(f"| `{run}.body.spice` | `{p['body_sha256']}` |")
        add(f"| `{run}` envelope | `{results['envelope_sha256'][run]}` |")
    add("")
    add("## Not established")
    add("")
    add("- Nothing about a laid-out circuit, and nothing with mismatch or noise on.")
    add("- No value between or outside the three common modes.")
    add("- That a source stood still during a strobe more finely than its printed six "
        "digits show (about 1.5 µV for a source near 0.5 V). Below that it rests on the "
        "trim being measured off.")
    add("- The mirrored initialisation (`dout` high before the preceding strobe) was not run.")
    add("- The latch nodes at the end of `S1`: the deck reads the outputs there, and the "
        "latch nodes from the rise of `S2` or `S3` on. The chain the consumer asks for, a "
        "low node that rises in reset and falls again in the next evaluation, is read for "
        "`S2` to `S3`; for `S1` to `S3` in the reference its first link is the outputs.")
    add("- No verdict for R7 or R8. #26 forms the sum.")
    record.write_text("\n".join(out) + "\n")
    print(record)
    return 0
