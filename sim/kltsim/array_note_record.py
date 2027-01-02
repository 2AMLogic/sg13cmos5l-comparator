"""Render the record of an ``array_note.py`` campaign from ``results.json``."""

from __future__ import annotations

from kltsim import array_note as an
from kltsim import array_note_grade as g

REQ = ("https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/"
       "1d3a4500a5814abeda94577535379b8c8e37f38f/spec/comparator-requirement.md")
NOTE = ("https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/"
        "041685ba72e512307b0f416adcf9e4e83426d60f/spec/comparator-requirement-interpretation.md")
FIRST = "20270101-182110-83d5164"


def f(x, digits: int = 4) -> str:
    return "no value" if x is None else f"{x:.{digits}g}"


def at(key) -> str:
    return "none" if key is None else f"`{key}`"


def rng(vals: list, digits: int = 4) -> str:
    vals = [v for v in vals if v is not None]
    return "no value" if not vals else f"{f(min(vals), digits)} to {f(max(vals), digits)}"


def case_points(cs: float, vcm: float) -> list[str]:
    return [k for k in g.grid_keys() if g.split_key(k)[3:] == (cs, vcm)]


def sign_label(pair: str) -> str:
    _, _, lvl, sign, _ = an.R6_PAIRS[pair]
    return f"{'+' if sign > 0 else '−'}{an.LEVEL[lvl]}"


def tally(points: dict, keys: list[str], verdict, value) -> dict:
    counts = {"pass": 0, "miss": 0, "no verdict": 0}
    vals = []
    for k in keys:
        outcome = verdict(points[k])
        counts[outcome] += 1
        if outcome != "no verdict" and value(points[k]) is not None:
            vals.append((value(points[k]), k))
    lo, hi = min(vals, default=(None, None)), max(vals, default=(None, None))
    return {**counts, "min": lo[0], "max": hi[0], "max_at": hi[1], "n": len(keys)}


def row_result(t: dict) -> str:
    """One miss is a missed row, whatever the other points say. Without a
    miss, a point with no verdict leaves the row without a result."""
    if t["miss"]:
        return (f"**MISSED at {t['miss']}/{t['n']}**"
                + (f"; {t['no verdict']} without a verdict, {t['pass']} pass"
                   if t["miss"] < t["n"] else ""))
    if t["no verdict"]:
        return (f"**no result: {t['no verdict']} without a verdict**, "
                f"{t['pass']} pass")
    return f"met at the sampled values, {t['pass']}/{t['n']}"


def control_rows(lines_by_unit: dict, cs: float, labels: dict) -> list[str]:
    units = {k: v for k, v in lines_by_unit.items() if g.split_key(k)[3] == cs}
    out = []
    for what, (label, scale) in labels.items():
        lines = [ln for v in units.values() for ln in v if ln["what"] == what]
        got = [ln["measured"] for ln in lines if isinstance(ln["measured"], (int, float))]
        if not lines or len(got) != len(lines):
            out.append(f"| {cs:g} pF | {label} | | no value | | **FAILED** |")
            continue
        exp = [ln["expected"] for ln in lines]
        err = max(abs(v - e) / abs(e) for v, e in zip(got, exp))
        ok = all(ln["ok"] for ln in lines)
        out.append(f"| {cs:g} pF | {label} | {rng([e * scale for e in exp], 6)} | "
                   f"{rng([v * scale for v in got], 6)} | {err:.3%} | "
                   f"{'ok' if ok else '**FAILED**'} |")
    return out


def span_rows(block: dict, key: str) -> list[str]:
    """Every pin, span and direction of one R9 reading."""
    out = []
    for pin in "pn":
        for span, s in block.get(pin, {}).get("spans", {}).items():
            for d in s["directions"]:
                amps = d.get("endpoint_current_na")
                out.append(
                    f"| `{key}` | `vin{pin}` | {g.R9_SPAN_LABEL[span]} | "
                    f"{'graded' if s['eligible'] else 'reported'} | {d['from']}→{d['to']} | "
                    f"{d['dv_mv']:+.3f} | {d['dq_fc']:+.4f} | {f(d['ff'], 5)} | "
                    + ("no value" if not amps else f"{amps[0]:+.1f} / {amps[1]:+.1f}")
                    + f" | {f(d['endpoint_ff'], 3)} | {f(d['dwell_change_ff'], 3)} |")
    return out


SPAN_HEAD = ["| Point | Pin | Span | | Readings | ΔV (mV) | ΔQ (fC) | ΔQ/ΔV (fF) | "
             "Endpoint currents (nA) | Endpoint check (fF) | Dwell change (fF) |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]


def directions_csv(result: dict) -> str:
    rows = ["point,pin,span,eligible,from,to,interval_ns,dv_mv,dq_fc,ff,"
            "current_start_na,current_end_na,endpoint_ff,dwell_change_ff,span_ff,"
            "span_margin_ff,verdict"]
    for key, unit in result["points"].items():
        block = unit["r9"]
        for pin in "pn":
            for span, s in block.get(pin, {}).get("spans", {}).items():
                for d in s["directions"]:
                    amps = d.get("endpoint_current_na") or [None, None]
                    cells = [key, f"vin{pin}", span, "graded" if s["eligible"] else "reported",
                             d["from"], d["to"], d["interval_ns"], d["dv_mv"], d["dq_fc"],
                             d["ff"], amps[0], amps[1], d["endpoint_ff"], d["dwell_change_ff"],
                             s["ff"], s["margin_ff"], block["verdict"]]
                    rows.append(",".join("" if c is None else
                                         (f"{c:.6g}" if isinstance(c, float) else str(c))
                                         for c in cells))
    return "\n".join(rows) + "\n"


MISSING_RUN_NOTE = (
    "Every unit of a run that did not happen is a missing point below, not a pass. "
    "Without a control run, the rows it checks have no verdict at any point. Without a "
    "half-step run, no verdict of that deck has been checked against the time step, "
    "and none is final.")


def render(result: dict) -> str:
    points = result["points"]
    every = g.grid_keys()
    prov = result["provenance"]
    times = result["r9_times_ns"]
    out = [
        "# Array-source kickback under the consumer's bench note (R5, R6, R9), "
        f"campaign `{result['campaign']}`",
        "",
        "GENERATED by `sim/kltsim/array_note.py grade`; append-only.",
        "",
        f"**What this is.** The schematic netlist (core: {result['dut']['core']}; "
        "mismatch off) in the consumer's array source, at 160 MHz. Limits are those "
        f"of the consumer's [proposed requirement]({REQ}#L14-L57) at `1d3a450`, so "
        "every verdict is against a proposed limit. Definitions: "
        "[DR-0007](../../../spec/decision-records/0007-array-source-bench-note.md) "
        f"(proposed), committed before this run. It takes in the consumer's "
        f"[bench note]({NOTE}) at `041685b` and lists where it departs from it. "
        "Results hold for the sampled conditions and this DUT. A pass at 0.500, "
        "0.600 and 0.700 V is not a pass for the range between them. The first "
        f"campaign, [`{FIRST}`]({FIRST}.md), ran another DUT under DR-0006 and "
        "stands as recorded; its R9 verdicts stay withdrawn.",
        "",
        f"- DUT `{result['dut']['id']}` netlist sha256 "
        f"`{result['dut']['netlist_sha256']}`, read from `{result['dut']['deck']}`",
        f"- Bias: {result['dut']['params']['dut_ib'] * 1e6:g} µA into `ibias` of each "
        "instance; 200 Ω per source; 10 fF on each of `dout` and `doutb`",
        f"- PDK `IHP-Open-PDK` `{result['pdk_revision']}`; graded at commit "
        f"`{result['commit']}`",
        "- Grid: tt, ff, ss, sf, fs × −40, 27, 125 °C × 1.08, 1.20, 1.32 V × "
        "10.15, 12 pF × 0.500, 0.600, 0.700 V = 270 points. Point = "
        "corner/temperature/supply/C_s/common mode.",
        "- Histories: full overdrive `min(a·VDD, 2c, 2(VDD − c))` is graded; the first "
        "DAC step `a·VDD/2` is a diagnostic with no verdict (`a` = 0.851827).",
        "",
        "```sh",
        "source sim/env.sh",
        f"C=sim/array-source-kickback/campaigns/{result['campaign']}",
        'python3 sim/kltsim/array_note.py build "$C" &&',
        '(cd "$C" && for n in array_control array_r9_control array array_r9 \\',
        '    array_halfstep array_r9_halfstep; do',
        '  klt sim "$n.request.json" --backend batch --require-pdk-match \\',
        '    --wait-for-capacity 600 -o "artifacts/$n" --report-out "$n.envelope.json" || exit 1',
        'done) &&',
        'python3 sim/kltsim/array_note.py grade "$C" &&',
        '  (cd "$C" && gzip -9n array*.envelope.json)',
        "```",
        "",
        "| Run | Units | Errored | Batch jobs | ngspice | Worker PDK | Envelope sha256 (of the JSON) |",
        "|---|---|---|---|---|---|---|",
    ]
    for run, p in prov.items():
        if p.get("not_obtained"):
            out.append(f"| {run} | 0 of {18 if an.RUNS[run][1] else 270} | | **not run**: the "
                       f"fleet refused it (`{p['not_obtained']['code']}`) | | | "
                       f"`{p['envelope_sha256']}` |")
            continue
        jobs = ", ".join(f"`{j}`" for j in p["job_ids"]) or "none ran"
        if p.get("unlaunched_shards"):
            jobs += f"; {p['unlaunched_shards']} shard(s) never launched"
        out.append(f"| {run} | {p['units']} | {p['errored']} | {jobs} | "
                   f"{p['engine_version']} | `{', '.join(p['worker_pdk_stamps'])}` | "
                   f"`{p['envelope_sha256']}` |")
    absent = [run for run, p in prov.items() if p.get("not_obtained")]
    if absent:
        out += ["", "**This campaign is incomplete.** Not run: "
                + ", ".join(f"`{r}`" for r in absent) + ". "
                + MISSING_RUN_NOTE]
    if result.get("notes"):
        out += ["", "**How the runs went** (`notes.md` of the campaign, written by hand):",
                "", result["notes"].strip()]

    # ---- summary ----------------------------------------------------------
    t5 = {arm: tally(points, every, lambda u, a=arm: u["r5"][a]["verdict"],
                     lambda u, a=arm: u["r5"][a]["graded_mv"]) for arm in ("a0", "b0")}
    t9 = tally(points, every, lambda u: u["r9"]["verdict"], lambda u: u["r9"]["graded_ff"])
    terms = [(abs(points[k]["r8_input_uv"]), k) for k in every
             if points[k]["r8_input_uv"] is not None]
    out += ["", "## Summary", "",
            "| Row | Limit | Result over the 270 points |", "|---|---|---|",
            f"| R5, +0.1 mV after full overdrive | 2.4 mV | {row_result(t5['a0'])}; "
            f"{f(t5['a0']['min'])} to {f(t5['a0']['max'])} mV |",
            f"| R5, +100 mV after full overdrive | 2.4 mV | {row_result(t5['b0'])}; "
            f"{f(t5['b0']['min'])} to {f(t5['b0']['max'])} mV |",
            f"| R9, largest eligible value | 100 fF | {row_result(t9)}; "
            f"{f(t9['min'])} to {f(t9['max'])} fF |",
            f"| R6 as the R8 input (no limit of its own) | | a term at {len(terms)}/270 "
            f"points; largest magnitude {f(max(terms, default=(None,))[0])} µV |"]

    # ---- control ----------------------------------------------------------
    control, control9 = result["control"], result["control_r9"]
    out += ["", "## Control: known charge and known capacitance in place of the DUT", "",
            "The stand-in (`sim/kltsim/benches/array_note.control_dut.spice`) replaces "
            "every DUT and keeps every card. tt, 27 °C, three supplies, six cases: 18 "
            "units for each deck. Tolerance 1 %. An arm with next-trial sign `s` gets "
            "`+s·30 µA` into `vinp` and `−s·20 µA` into `vinn` for 1 ns from `t0`; an arm "
            "after the first step gets half; a \"with\" arm gets a tenth of its own pulse "
            "one period earlier.", "",
            "| C_s | Quantity | Expected | Measured, all 9 units | Largest error | Result |",
            "|---|---|---|---|---|---|"]
    labels = {}
    for arm, (lvl, h) in an.R5_ARMS.items():
        labels[f"{arm}_gdepp"] = (f"R5 +{an.LEVEL[lvl]} {an.AFTER[h]}: `vinp` peak "
                                  "change (mV)", 1e3)
        labels[f"{arm}_gdepn"] = (f"R5 +{an.LEVEL[lvl]} {an.AFTER[h]}: `vinn` peak "
                                  "change (mV)", 1e3)
        labels[f"{arm}_gqp"] = (f"R5 +{an.LEVEL[lvl]} {an.AFTER[h]}: `vinp` charge "
                                "out of the pin (fC)", 1e3)
    for pair, (_, _, _, _, h) in an.R6_PAIRS.items():
        labels[f"r6_{pair}_cap"] = (f"R6 {sign_label(pair)} {an.AFTER[h]}, with − "
                                    "without at 2.0 ns (µV)", 1e6)
    for cs in an.SOURCES_PF:
        out += control_rows(control, cs, labels)
    checks = [ln for v in control.values() for ln in v]
    failed = [(k, ln) for k, v in control.items() for ln in v if not ln["ok"]]
    flagged = [ln for ln in checks if "is flagged" in ln["what"]]
    within = [ln for ln in checks if ln["what"].endswith("within 2 %")]
    out += ["",
            f"{len(checks)} checks over {len(control)} of 18 units; {len(failed)} failed. "
            "The `vinn` charge, the value at `t0` and the differential left after the "
            "pulse are checked the same way and are in `results.json`. The peak changes "
            "contain the resistor: `I·R_s` is 6 / 4 mV of the full-overdrive figures.",
            "",
            f"The ±2 % check flagged the 0.1 mV \"with\" arm for its pin differential "
            f"alone in {sum(ln['ok'] for ln in flagged)} of {len(flagged)} cases (four "
            f"arms a unit), and passed the 100 mV \"with\" arm in "
            f"{sum(ln['ok'] for ln in within)} of {len(within)}.",
            "",
            "| C_s | R9 load | Quantity | Expected (fF) | Measured, all 9 units | "
            "Largest error | Result |", "|---|---|---|---|---|---|---|"]
    for cs in an.SOURCES_PF:
        for arm, name in (("c", "linear, 50 / 80 fF"), ("k", "split, 40 / 140 fF")):
            labels9 = {f"{arm} {pin} {span}": (f"`vin{pin}`, {g.R9_SPAN_LABEL[span]}", 1)
                       for pin in "pn" for span in an.R9_SPANS}
            for row in control_rows(control9, cs, labels9):
                out.append(row.replace(f"| {cs:g} pF | ", f"| {cs:g} pF | {name} | ", 1))
    checks9 = [ln for v in control9.values() for ln in v]
    failed9 = [(k, ln) for k, v in control9.items() for ln in v if not ln["ok"]]

    def outcomes(what: str) -> str:
        found = {}
        for key, lines in control9.items():
            for ln in lines:
                if ln["what"] == what:
                    vcm = g.split_key(key)[4]
                    found.setdefault(vcm, []).append(ln["measured"])
        return "; ".join(f"{vcm:.3f} V: " + ", ".join(
            f"{vals.count(v)} × {v}" for v in sorted(set(vals)))
            for vcm, vals in sorted(found.items()))
    out += ["",
            f"{len(checks9)} checks over {len(control9)} of 18 units; {len(failed9)} failed.",
            "",
            "- **Split load** (whole sweeps read 90 fF): verdicts " + outcomes("split load verdict")
            + ". Expected: miss at 0.500 V (`vinp`, 0.500 to 0.550 V reads 140 fF), pass at "
            "0.600 V, miss at 0.700 V (`vinn`, 0.650 to 0.700 V reads 140 fF).",
            "- **Slow load** (200 fF behind 50 kΩ beside 50 fF): verdicts "
            + outcomes("slow load verdict") + "; settling check "
            + outcomes("slow load fails a settling check") + "; reading at 0.8 ns "
            + outcomes("slow load reads below the limit at the readings")
            + " the limit. So a load that has not settled reads under 100 fF and still "
            "gets no verdict.",
            "- **Linear load**: verdicts " + outcomes("linear load verdict") + ".", ""]
    if result["control_invalidates"]:
        out += ["**Control failed.** Measurements invalidated (C_s/common mode: rows): "
                + "; ".join(f"`{k}`: {', '.join(v)}"
                            for k, v in result["control_invalidates"].items()) + ".", ""]
        for key, line in (failed + failed9)[:30]:
            out.append(f"- `{key}` {line['what']}: expected {line['expected']}, "
                       f"measured {line['measured']}")
        out.append("")
    else:
        out += ["Both controls passed in every case, so no measurement is invalidated.", ""]

    # ---- R5 ---------------------------------------------------------------
    out += ["## R5: peak disturbance of each pin, limit 2.4 mV", "",
            "Largest change of a pin from its own voltage at the start of the rising "
            "ramp, up to the later output crossing `VDD/2`. Read at the pin, so the drop "
            "across `R_s` is in it. The larger pin is graded, after full overdrive only.",
            "",
            "| C_s | V_CM | Input | After full overdrive: min (mV) | Max (mV) | Worst point | "
            "Result | After the first step, no verdict (mV) | Largest difference between "
            "the histories (mV) |", "|---|---|---|---|---|---|---|---|---|"]
    for cs, vcm in an.CASES:
        keys = case_points(cs, vcm)
        for lvl, graded, diag in (("s", "a0", "a1"), ("b", "b0", "b1")):
            t = tally(points, keys, lambda u, a=graded: u["r5"][a]["verdict"],
                      lambda u, a=graded: u["r5"][a]["graded_mv"])
            first = [points[k]["r5"][diag]["graded_mv"] for k in keys
                     if not points[k]["r5"][diag]["unqualified"]]
            gaps = [abs(points[k]["r5"][graded]["graded_mv"] - points[k]["r5"][diag]["graded_mv"])
                    for k in keys if points[k]["r5"][graded]["graded_mv"] is not None
                    and points[k]["r5"][diag]["graded_mv"] is not None]
            out.append(f"| {cs:g} pF | {vcm:.3f} V | +{an.LEVEL[lvl]} | {f(t['min'])} | "
                       f"{f(t['max'])} | {at(t['max_at'])} | {row_result(t)} | {rng(first)} | "
                       f"{f(max(gaps, default=None), 3)} |")
    parts: dict[str, list] = {"q": [], "qv": [], "set": [], "eval": [], "reset": []}
    for k in every:
        for arm in ("a0", "b0"):
            for pin in "pn":
                b = points[k]["r5"][arm].get(pin)
                if b:
                    parts["q"].append(b["signed_fc"])
                    parts["qv"].append(b["peak_fc"] / g.split_key(k)[3])
                    parts["set"].append(b["from_programme_t0_uv"])
                    parts["eval"].append(b["evaluation_peak_mv"])
                    parts["reset"].append(b["reset_edge_peak_mv"])
    out += ["",
            "After full overdrive, over all runs that returned a value: the signed peak "
            f"charge out of a pin in the window is {rng(parts['q'], 3)} fC. That charge over "
            f"the run's `C_s` is {rng(parts['qv'], 3)} mV, so the rest of a pin's peak is "
            "the drop across `R_s`. At the start of the ramp a pin is "
            f"{rng(parts['set'], 3)} µV from its programmed level; that distance is not "
            "counted. Reported, not graded: the peak over the whole evaluation phase is "
            f"{rng(parts['eval'], 3)} mV, and in the 1 ns after the falling ramp starts "
            f"{rng(parts['reset'], 3)} mV. R5 was run for a positive next trial only."]

    # ---- R6 ---------------------------------------------------------------
    out += ["", "## R6: residue at the next decision (no limit of its own)", "",
            "`vinp − vinn` of the arm with the strobe one period earlier minus that of "
            "the arm without it, 2.0 ns after the 50 % point of the next rise. Each "
            "next trial follows a history of the other sign. The ±2 % check at the "
            "next input applies to the arm without the earlier strobe only.", "",
            "| C_s | V_CM | Next trial | Qualified | After full overdrive: min (µV) | Max (µV) | "
            "Largest magnitude at | At `t0`, full overdrive (µV) | After the first step, "
            "no verdict (µV) | Changed decisions |", "|---|---|---|---|---|---|---|---|---|---|"]
    for cs, vcm in an.CASES:
        keys = case_points(cs, vcm)
        for lvl in an.X:
            for sg in an.SIGN:
                pair, diag = f"{lvl}{sg}0", f"{lvl}{sg}1"
                ok = [k for k in keys if not points[k]["r6"][pair]["unqualified"]]
                vals = [(points[k]["r6"][pair]["diff_uv"], k) for k in ok]
                big = max(vals, key=lambda v: abs(v[0]), default=(None, None))
                first = [points[k]["r6"][diag]["diff_uv"] for k in keys
                         if not points[k]["r6"][diag]["unqualified"]]
                changed = sum(bool(points[k]["r6"][pair].get("changed_decision")) for k in keys)
                out.append(
                    f"| {cs:g} pF | {vcm:.3f} V | {sign_label(pair)} | {len(ok)}/{len(keys)} | "
                    f"{f(min((v for v, _ in vals), default=None))} | "
                    f"{f(max((v for v, _ in vals), default=None))} | {at(big[1])} | "
                    f"{rng([points[k]['r6'][pair]['diff_t0_uv'] for k in ok], 3)} | "
                    f"{rng(first)} | {changed} |")
    mirror = {}
    for lvl in an.X:
        for h in an.HIST:
            sums = [(abs(points[k]["r6"][f"{lvl}p{h}"]["diff_uv"]
                         + points[k]["r6"][f"{lvl}m{h}"]["diff_uv"]), k) for k in every
                    if points[k]["r6"][f"{lvl}p{h}"]["diff_uv"] is not None
                    and points[k]["r6"][f"{lvl}m{h}"]["diff_uv"] is not None]
            mirror[(lvl, h)] = max(sums, default=(None, None))
    out += ["",
            "**Do the two signs mirror each other?** Mismatch is off. The largest "
            "`|r(+) + r(−)|` over the points with both readings is "
            + "; ".join(f"{f(v[0], 3)} µV at {an.LEVEL[lvl]} {an.AFTER[h]}"
                        for (lvl, h), v in mirror.items()) + "."]

    out += ["", "### The R8 input (for #26)", "",
            "At each point, the ±0.1 mV reading after full overdrive of larger "
            "magnitude, with its sign. A point has a term only if both signs qualify. "
            "No 100 mV reading and no first-step reading enters it.", "",
            "When the two readings mirror each other, the sign of the selected term "
            "carries no physical information. The +0.1 mV trial wins an exact tie, "
            "and rounding can tip the choice either way. We keep the signed reading "
            "in `r8_input_uv` and compare `|term|` between time steps.", "",
            "| C_s | R8 limit (µV) | Points with a term | Largest \\|term\\| (µV) | At | "
            "Smallest \\|term\\| (µV) | \\|term\\| alone above the R8 limit | Points where a "
            "±100 mV reading is larger |", "|---|---|---|---|---|---|---|---|"]
    for cs in an.SOURCES_PF:
        keys = [k for k in every if g.split_key(k)[3] == cs]
        got = [(abs(points[k]["r8_input_uv"]), k) for k in keys
               if points[k]["r8_input_uv"] is not None]
        big = max(got, default=(None, None))
        over = sum(v > an.LIMIT_R8_UV[cs] for v, _ in got)
        larger = [k for k in keys if points[k].get("r8_100mv_larger")]
        out.append(f"| {cs:g} pF | {an.LIMIT_R8_UV[cs]:g} | {len(got)}/{len(keys)} | "
                   f"{f(big[0])} | {at(big[1])} | {f(min(got, default=(None,))[0])} | {over} | "
                   f"{len(larger)} |")
    larger = [(k, points[k]["r8_100mv_larger"]) for k in every
              if points[k].get("r8_100mv_larger")]
    if larger:
        out += ["", "Points where a ±100 mV reading after full overdrive is larger than "
                "the term. It is reported and does not enter R8: "
                + ", ".join(f"`{k}` {sign_label(b['pair'])} {b['diff_uv']:.2f} µV "
                            f"(term {points[k]['r8_input_uv']:.2f})" for k, b in larger[:12])
                + (f" and {len(larger) - 12} more (`results.json`)." if len(larger) > 12 else ".")]
    gaps = {}
    for pair in an.R6_PAIRS:
        vals = [(points[k]["r6"][pair]["decision_without_ns"]
                 - points[k]["r6"][pair]["decision_with_ns"]) * 1e3 for k in every
                if points[k]["r6"][pair].get("decision_with_ns") is not None
                and points[k]["r6"][pair].get("decision_without_ns") is not None]
        gaps[pair] = vals
    early = {pair: sum(bool(points[k]["r6"][pair].get("read_before_decision")) for k in every)
             for pair in an.R6_PAIRS}
    out += ["", "**Decision times.** The reading is taken at a fixed 2.0 ns. The arm "
            "without the earlier strobe decides later than the arm with it by: "
            + "; ".join(f"{sign_label(p)} {an.AFTER[an.R6_PAIRS[p][4]]} "
                        f"{rng(v, 3)} ps" for p, v in gaps.items() if v)
            + ". A reading taken before the later arm has decided compares two latches "
            "at different stages of regeneration: "
            + "; ".join(f"{sign_label(p)} {an.AFTER[an.R6_PAIRS[p][4]]} at {n} points"
                        for p, n in early.items()) + "."]
    changed = [(k, pair) for k in every for pair in an.R6_PAIRS
               if points[k]["r6"][pair].get("changed_decision")]
    out += ["", f"**Changed decisions.** The arm with the earlier strobe decided the "
            f"other way, or not at all, in {len(changed)} runs"
            + (": " + ", ".join(
                f"`{k}` {sign_label(p)} {an.AFTER[an.R6_PAIRS[p][4]]} "
                f"({points[k]['r6'][p]['with_decision']})" for k, p in changed[:20])
               + (f" and {len(changed) - 20} more." if len(changed) > 20 else ".")
               if changed else ".")
            + " Such a reading is kept."]
    outside = sum(bool(points[k]["r6"][pair].get("with_outside_2pct"))
                  for k in every for pair in an.R6_PAIRS)
    out += ["", f"The arm with the earlier strobe is more than 2 % off its programme at "
            f"`t0` in {outside} runs. That departure is the residue. It is in "
            "`results.json` (`with_departure_t0_uv`) and removes no point."]

    # ---- R9 ---------------------------------------------------------------
    rel = [t - times["last_fall_ends"] for t in times["readings"]]
    out += ["", "## R9: input capacitance of each pin, limit 100 fF", "",
            f"Clock low after three strobes; the last falling ramp ends at "
            f"{times['last_fall_ends']:g} ns. Readings E0 to E9 are at "
            f"{times['readings'][0]:g} to {times['readings'][-1]:g} ns, which is "
            f"{rel[0]:.2f} to {rel[-1]:.2f} ns after that: E1 at {rel[1]:.2f} ns and E8 at "
            f"{rel[8]:.2f} ns. Each reading is 0.8 ns after its 0.1 ns ramp, and the "
            f"shorter dwell is read {times['shorter_dwell_earlier_by']:g} ns earlier. The "
            "value of a span is the mean of its two directions. Its margin is the drift "
            "allowance plus the largest settling figure. A settling figure above "
            f"{g.R9_SETTLING_FF:g} fF withholds the verdict.", "",
            "| C_s | V_CM | Graded spans | Min (fF) | Max (fF) | Largest margin (fF) | "
            "Largest settling figure (fF) | Worst point | Result |",
            "|---|---|---|---|---|---|---|---|---|"]
    for cs, vcm in an.CASES:
        keys = case_points(cs, vcm)
        t = tally(points, keys, lambda u: u["r9"]["verdict"], lambda u: u["r9"]["graded_ff"])
        margins = [points[k]["r9"]["margin_ff"] for k in keys]
        settle = [s["settling_ff"] for k in keys for pin in "pn"
                  for s in points[k]["r9"].get(pin, {}).get("spans", {}).values()
                  if s["eligible"]]
        spans = " and ".join(g.R9_SPAN_LABEL[s] for s in g.R9_ELIGIBLE[vcm])
        out.append(f"| {cs:g} pF | {vcm:.3f} V | {spans} | {f(t['min'])} | {f(t['max'])} | "
                   f"{f(max((x for x in margins if x is not None), default=None), 3)} | "
                   f"{f(max((x for x in settle if x is not None), default=None), 3)} | "
                   f"{at(t['max_at'])} | {row_result(t)} |")
    out += ["", "Every span, both pins, over the points that returned a value (fF). "
            "\"Reported\" spans have no verdict.", "",
            "| C_s | V_CM | Span | | Min | Max | Largest settling figure |",
            "|---|---|---|---|---|---|---|"]
    for cs, vcm in an.CASES:
        for span in an.R9_SPANS:
            blocks = [points[k]["r9"][pin]["spans"][span] for k in case_points(cs, vcm)
                      for pin in "pn" if pin in points[k]["r9"]]
            vals = [b["ff"] for b in blocks]
            settle = [b["settling_ff"] for b in blocks if b["settling_ff"] is not None]
            kind = "graded" if span in g.R9_ELIGIBLE[vcm] else "reported"
            out.append(f"| {cs:g} pF | {vcm:.3f} V | {g.R9_SPAN_LABEL[span]} | {kind} | "
                       f"{f(min((v for v in vals if v is not None), default=None))} | "
                       f"{f(max((v for v in vals if v is not None), default=None))} | "
                       f"{f(max(settle, default=None), 3)} |")
    nominal = "tt/27/1.20/10.15/0.600"
    out += ["", "At 0.500 V the same-direction sweep below the common mode covers 0.450 "
            "to 0.500 V, and at 0.700 V the one above covers 0.700 to 0.750 V. Neither "
            "has a verdict. Capacitance while the clock is high is not measured.",
            "", f"Every pin, span and direction at the nominal point. The same rows for "
            "all 270 points are in `r9_directions.csv` of the campaign.", "", *SPAN_HEAD,
            *span_rows(points[nominal]["r9"], nominal)]

    # ---- withheld ---------------------------------------------------------
    out += ["", "## Verdicts withheld and values missing", ""]
    reasons: dict[str, list[str]] = {}
    for k in every:
        u = points[k]
        blocks = [(f"R5 +{an.LEVEL[lvl]} {an.AFTER[h]}", u["r5"][arm])
                  for arm, (lvl, h) in an.R5_ARMS.items()]
        blocks += [(f"R6 {sign_label(pair)} {an.AFTER[an.R6_PAIRS[pair][4]]}",
                    u["r6"][pair]) for pair in an.R6_PAIRS]
        blocks.append(("R9", u["r9"]))
        for label, block in blocks:
            for why in block["unqualified"]:
                generic = why.split(" off by ")[0] if " off by " in why else why
                generic = generic.split(" (dwell change")[0]
                reasons.setdefault(f"{label}: {generic}", []).append(k)
    if not reasons:
        out.append("None: every run of every point qualified and returned a value.")
    for why, keys in sorted(reasons.items()):
        shown = ", ".join(f"`{k}`" for k in keys[:8])
        more = f" and {len(keys) - 8} more (all in `results.json`)" if len(keys) > 8 else ""
        out.append(f"- **{why}** at {len(keys)} points: {shown}{more}")
    noterm = [k for k in every if points[k]["r8_input_uv"] is None]
    out += ["", f"Points without an R8 input: {len(noterm)}"
            + (": " + ", ".join(f"`{k}`" for k in noterm[:12])
               + (f" and {len(noterm) - 12} more." if len(noterm) > 12 else ".")
               if noterm else ".")]

    # ---- numerical check --------------------------------------------------
    steps = result["step_check"]
    out += ["", "## Numerical check: the same 270 points at half the maximum time step", "",
            "The R6 rows compare signed readings for each trial. The R8 input row "
            "compares the magnitude of the selected term.", "",
            "| Quantity | Largest change | At | Points compared |", "|---|---|---|---|"]
    for name, t in steps["tolerance"].items():
        out.append(f"| {name} | {f(t['max_abs_change'], 3)} | {at(t['at'])} | {t['compared']} |")
    for deck, label in (("r56", "R5 and R6"), ("r9", "R9")):
        not_run = steps["units_not_run"][deck]
        out += ["", f"{label}: {steps['units_compared'][deck]} of 270 units compared."
                + ("" if not not_run else
                   f" **{len(not_run)} units of the half-step run did not complete**, so "
                   "their verdicts are not cross-checked: "
                   + ", ".join(f"`{k}`" for k in not_run[:6])
                   + (f" and {len(not_run) - 6} more (`results.json`)." if len(not_run) > 6
                      else "."))]
    changes = steps["verdict_changes"]
    out += ["", f"Verdicts that differ between the two runs: {len(changes)}."
            + ("" if not changes else " They are withdrawn above: "
               + ", ".join(f"`{c['point']}` {c['row']}" for c in changes) + ".")]
    dec = steps["decision_changes"]
    out += ["", f"Next decisions of a \"with\" arm that differ between the two runs: {len(dec)}"
            + ("." if not dec else ": " + ", ".join(
                f"`{c['point']}` {sign_label(c['pair'])} "
                f"{an.AFTER[an.R6_PAIRS[c['pair']][4]]} ({c['main']} / {c['halfstep']})"
                for c in dec[:12]) + (f" and {len(dec) - 12} more." if len(dec) > 12 else "."))]
    tc = steps["r8_input_changes"]
    out += ["", f"Points whose R8 input exists at one time step only: {len(tc)}"
            + ("." if not tc else ": " + ", ".join(f"`{c['point']}`" for c in tc[:12]) + ".")
            + " The R8 input has no verdict here. The change in `|term|` is for #26 to weigh."]

    # ---- per point --------------------------------------------------------
    out += ["", "## Point by point: R5", "",
            "Peak change to the decision (mV), `vinp` / `vinn`, and the signed peak charge "
            "out of the pin (fC). `d` is the decision time in ns from the 50 % point. "
            "FO is full overdrive, FS the first step (no verdict).", "",
            "| Point | FO +0.1 mV: mV | fC | d | verdict | FO +100 mV: mV | fC | d | verdict | "
            "FS +0.1 mV: mV | FS +100 mV: mV |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k in every:
        cells = []
        for arm in ("a0", "b0"):
            b = points[k]["r5"][arm]
            if "p" in b and "n" in b:
                cells += [f"{b['p']['peak_mv']:.3f} / {b['n']['peak_mv']:.3f}",
                          f"{b['p']['signed_fc']:.2f} / {b['n']['signed_fc']:.2f}",
                          f(b["decision_ns"], 4), b["verdict"]]
            else:
                cells += ["no value", "no value", "no value", b["verdict"]]
        for arm in ("a1", "b1"):
            b = points[k]["r5"][arm]
            mark = "*" if b["unqualified"] else ""
            cells.append(f"{b['p']['peak_mv']:.3f} / {b['n']['peak_mv']:.3f}{mark}"
                         if "p" in b and "n" in b else "no value")
        out.append(f"| `{k}` | " + " | ".join(cells) + " |")
    out += ["", "## Point by point: R6 and the R8 input", "",
            "With − without at 2.0 ns (µV); the value at `t0` in brackets. `*` marks an "
            "unqualified pair and `!` a changed decision. FO is full overdrive, FS the "
            "first step. The last column is the R8 input.", "",
            "| Point | FO +0.1 mV | FO −0.1 mV | FO +100 mV | FO −100 mV | FS +0.1 mV | "
            "FS −0.1 mV | FS +100 mV | FS −100 mV | R8 input |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for k in every:
        cells = []
        for pair in an.R6_PAIRS:
            b = points[k]["r6"][pair]
            mark = ("*" if b["unqualified"] else "") + ("!" if b.get("changed_decision") else "")
            cells.append("no value" if b["diff_uv"] is None else
                         f"{b['diff_uv']:.2f}{mark} ({b['diff_t0_uv']:.3f})")
        term = points[k]["r8_input_uv"]
        cells.append("none" if term is None else f"{term:.2f}")
        out.append(f"| `{k}` | " + " | ".join(cells) + " |")
    out += ["", "## Point by point: R6 arms at 2.0 ns, ±0.1 mV after full overdrive", "",
            "`vinp − vinn` of each arm (µV) and each arm's decision time (ns from the "
            "50 % point).", "",
            "| Point | +0.1 mV: with | without | decides with / without | −0.1 mV: with | "
            "without | decides with / without |", "|---|---|---|---|---|---|---|"]
    for k in every:
        cells = []
        for pair in ("sp0", "sm0"):
            b = points[k]["r6"][pair]
            if b["diff_uv"] is None:
                cells += ["no value"] * 3
            else:
                cells += [f"{b['with_v'] * 1e6:.2f}", f"{b['without_v'] * 1e6:.2f}",
                          f"{f(b['decision_with_ns'], 4)} / {f(b['decision_without_ns'], 4)}"]
        out.append(f"| `{k}` | " + " | ".join(cells) + " |")
    out += ["", "## Point by point: R9", "",
            "ΔQ/ΔV in fF, `vinp` / `vinn`, mean of the two directions. Columns without "
            "a verdict at a point's common mode are reported only.", "",
            "| Point | Opposite directions | Same, whole | Same, c to c + 50 mV | "
            "Same, c − 50 mV to c | Graded | Margin | Verdict |",
            "|---|---|---|---|---|---|---|---|"]
    for k in every:
        b = points[k]["r9"]
        if "p" in b and "n" in b:
            cells = [f"{f(b['p']['spans'][s]['ff'], 4)} / {f(b['n']['spans'][s]['ff'], 4)}"
                     for s in an.R9_SPANS]
            out.append(f"| `{k}` | " + " | ".join(cells) + f" | {f(b['graded_ff'], 4)} | "
                       f"{f(b['margin_ff'], 3)} | {b['verdict']} |")
        else:
            out.append(f"| `{k}` | no value | | | | | | {b['verdict']} |")
    return "\n".join(out) + "\n"
