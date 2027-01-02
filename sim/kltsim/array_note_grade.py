"""Grade the array-source campaign built by ``array_note.py``.

Everything here works on the ``{measurement name: value}`` map of one unit, so
the rules can be tested without a simulator. The rules are those of
``spec/decision-records/0007-array-source-bench-note.md``. The first campaign
keeps ``array_grade.py``; the helpers that do not depend on the bench are
taken from there.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from kltsim import array_grade as g0
from kltsim import array_note as an
from kltsim import compare

have, moved, peak = g0.have, g0.moved, g0.peak
split_key, grid_keys, values, unit_errors = g0.split_key, g0.grid_keys, g0.values, g0.unit_errors
STILL_V, EVAL_NS, CAPTURE_NS, ARMS_AGREE_V = g0.STILL_V, g0.EVAL_NS, g0.CAPTURE_NS, g0.ARMS_AGREE_V
HELD_V = 1e-6             # the R5 reference must sit on its pin at t0
R9_SETTLING_FF = 0.01 * an.LIMIT_R9_FF
#: common mode -> the spans that are graded there
R9_ELIGIBLE = {0.5: ("antiphase", "same_upper"), 0.6: ("antiphase", "same"),
               0.7: ("antiphase", "same_lower")}
R9_SPAN_LABEL = {"antiphase": "opposite directions", "same": "same direction, whole",
                 "same_upper": "same direction, c to c + 50 mV",
                 "same_lower": "same direction, c − 50 mV to c"}
NOT_GRADED = "not graded"


# ---- qualification ---------------------------------------------------------

def applied(m: dict, key: str) -> list[str]:
    _, temp, vdd, cs, vcm = split_key(key)
    if not have(m, "temp_meas", "vdd_meas", "vcm_meas", "cs_pf"):
        return ["corner read-back missing"]
    bad = []
    if abs(m["temp_meas"] - temp) > 0.01:
        bad.append(f"temperature {m['temp_meas']}")
    if abs(m["vdd_meas"] - vdd) > 1e-4:
        bad.append(f"supply {m['vdd_meas']}")
    if abs(m["vcm_meas"] - vcm) > 1e-6:
        bad.append(f"common mode {m['vcm_meas']}")
    if abs(m["cs_pf"] - cs) > 1e-4:
        bad.append(f"C_s {m['cs_pf']} pF")
    for h, name in ((0, "vh0"), (1, "vh1")):
        if not have(m, name) or abs(m[name] - an.history(h, vdd, vcm)) > 1e-5:
            bad.append(f"{an.HIST[h]} {m.get(name)} V")
    return bad


def latch_sign(m: dict, arm: str, when: str) -> int | None:
    """+1, -1 or 0 (undecided) from the latch nodes; None without a reading.
    ``ln`` low is a positive decision, ``lp`` low a negative one."""
    names = (f"{arm}_lp_{when}", f"{arm}_ln_{when}", "vdd_meas")
    if not have(m, *names):
        return None
    lp, ln, vdd = (m[n] for n in names)
    if ln <= 0.1 * vdd and lp >= 0.9 * vdd:
        return 1
    if lp <= 0.1 * vdd and ln >= 0.9 * vdd:
        return -1
    return 0


def qualify(m: dict, arm: str, pin_check: bool = True, decision: bool = True) -> list[str]:
    """Failed or missing checks of one run; empty means qualified.

    ``pin_check=False`` and ``decision=False`` are the R6 arm with the earlier
    strobe: its departure from the programme is the residue being measured,
    and a next decision that differs is reported, not dropped."""
    cfg = an.ARMS[arm]
    src, sign = cfg["src"], cfg["sign"]
    bad = []

    def need(*names: str) -> bool:
        missing = [n for n in names if not have(m, n)]
        if missing:
            bad.append("no value: " + ", ".join(missing))
        return not missing

    # applied stimulus
    if need(f"{src}_prog", f"{arm}_err_t0"):
        prog, want = m[f"{src}_prog"], sign * an.X[cfg["lvl"]]
        if abs(prog - want) > 1e-9:
            bad.append(f"programme {prog} V is not {want} V")
        elif pin_check and abs(m[f"{arm}_err_t0"]) > 0.02 * abs(prog):
            bad.append(f"pin differential off by {m[f'{arm}_err_t0'] / prog:+.2%} at t0")
    # fresh: the output that the next decision raises is low before it
    if need(f"{arm}_yp_m1", f"{arm}_yp_t0", f"{arm}_ym_t0"):
        if not (m[f"{arm}_yp_m1"] <= 0.1 and m[f"{arm}_yp_t0"] <= 0.1
                and m[f"{arm}_ym_t0"] >= 0.9):
            bad.append("output not fresh before t0")
    # correct decision, inside the evaluation phase
    if decision:
        if m.get(f"{arm}_td") is None or m.get(f"{arm}_tdb") is None:
            bad.append("output did not cross 50 %")
        elif not (0 < m[f"{arm}_td"] * 1e9 <= EVAL_NS and 0 < m[f"{arm}_tdb"] * 1e9 <= EVAL_NS):
            bad.append("output crossed after the clock fell")
        if need(f"{arm}_yp_end", f"{arm}_ym_end"):
            if not (m[f"{arm}_yp_end"] >= 0.9 and m[f"{arm}_ym_end"] <= 0.1):
                bad.append("output not decided at the end of evaluation")
    # drive off: trim control low, trim state and programme still
    still = ["cal_hold_max", f"{src}_prog_max", f"{src}_prog_min"]
    still += [f"{src}_trim{p}_{b}" for p in "pn" for b in ("max", "min")]
    if need(*still):
        if abs(m["cal_hold_max"]) > STILL_V:
            bad.append("trim control not off")
        if moved(m[f"{src}_prog_max"], m[f"{src}_prog_min"]):
            bad.append("programme moved")
        for p in "pn":
            if moved(m[f"{src}_trim{p}_max"], m[f"{src}_trim{p}_min"]):
                bad.append(f"source {p} moved")
    # initialisation
    if need(f"{arm}_yp_s1") and m[f"{arm}_yp_s1"] > 0.1:
        bad.append("S1 did not leave the output ready")
    # the strobe one period earlier: a fresh decision of the other sign
    if cfg["s2"]:
        hist = f"vh{cfg['hist']}"
        if need(f"{src}_prog_pre", f"{arm}_err_pre", hist, f"{arm}_yp_pre"):
            pre = m[f"{src}_prog_pre"]
            if abs(pre + sign * m[hist]) > 1e-6:
                bad.append(f"preceding programme {pre} V is not the {an.HIST[cfg['hist']]}")
            elif abs(m[f"{arm}_err_pre"]) > 0.02 * abs(pre):
                bad.append("preceding pin differential off by more than 2 %")
            if m[f"{arm}_yp_pre"] > 0.1:
                bad.append("output not ready after the preceding strobe")
        if need(f"{arm}_lp_fresh", f"{arm}_ln_fresh", f"{arm}_lp_pre", f"{arm}_ln_pre",
                "vdd_meas"):
            vdd = m["vdd_meas"]
            if min(m[f"{arm}_lp_fresh"], m[f"{arm}_ln_fresh"]) < 0.9 * vdd:
                bad.append("latch not reset before the preceding strobe")
            if latch_sign(m, arm, "pre") != -sign:
                bad.append("latch nodes do not show the preceding decision")
    return bad


def decision_ns(m: dict, arm: str) -> float | None:
    if m.get(f"{arm}_td") is None or m.get(f"{arm}_tdb") is None:
        return None
    return max(m[f"{arm}_td"], m[f"{arm}_tdb"]) * 1e9


# ---- R5 --------------------------------------------------------------------

def r5(m: dict, arm: str) -> dict:
    """Peak change of each pin from its own voltage at the start of the ramp."""
    out: dict = {"unqualified": qualify(m, arm), "decision_ns": decision_ns(m, arm)}
    worst = None
    for pin in "pn":
        dep, chg = peak(m, f"{arm}_gdep{pin}"), peak(m, f"{arm}_gq{pin}")
        whole, chg_whole = peak(m, f"{arm}_udep{pin}"), peak(m, f"{arm}_uq{pin}")
        reset = peak(m, f"{arm}_rdep{pin}")
        held = m.get(f"{arm}_own{pin}_t0")
        if dep is None or chg is None or held is None:
            out["unqualified"].append(f"no peak on pin {pin}")
            continue
        if abs(held) > HELD_V:
            out["unqualified"].append(f"reference of pin {pin} is {held * 1e6:+.2f} uV off at t0")
        signed_q = chg[1] if abs(chg[1]) >= abs(chg[2]) else chg[2]
        setting = m.get(f"{arm}_set{pin}_t0")
        out[pin] = {
            "peak_mv": dep[0] * 1e3, "pos_mv": dep[1] * 1e3, "neg_mv": dep[2] * 1e3,
            "peak_fc": chg[0] * 1e3, "signed_fc": signed_q * 1e3,
            "from_programme_t0_uv": None if setting is None else setting * 1e6,
            "evaluation_peak_mv": None if whole is None else whole[0] * 1e3,
            "evaluation_peak_fc": None if chg_whole is None else chg_whole[0] * 1e3,
            "reset_edge_peak_mv": None if reset is None else reset[0] * 1e3,
        }
        worst = dep[0] * 1e3 if worst is None else max(worst, dep[0] * 1e3)
    out["graded_mv"] = worst if "p" in out and "n" in out else None
    out["verdict"] = r5_verdict(arm, out)
    return out


def r5_verdict(arm: str, block: dict) -> str:
    if an.ARMS[arm]["hist"]:
        return NOT_GRADED            # the first step is a diagnostic
    return g0.verdict_max(block["graded_mv"], an.LIMIT_R5_MV, block["unqualified"])


# ---- R6 --------------------------------------------------------------------

def r6(m: dict, pair: str) -> dict:
    w, n, _, sign, _ = an.R6_PAIRS[pair]
    bad = [f"with: {b}" for b in qualify(m, w, pin_check=False, decision=False)]
    bad += [f"without: {b}" for b in qualify(m, n)]
    # A setting error must not be read as residue: up to the earlier strobe
    # the two arms have the same sources and the same history.
    pre = f"r6_{pair}_pre"
    if not have(m, pre):
        bad.append(f"no value: {pre}")
    elif abs(m[pre]) > ARMS_AGREE_V:
        bad.append(f"arms differ before the earlier strobe by {m[pre] * 1e6:+.3f} uV")
    decided = latch_sign(m, w, "end")
    if decided is None:
        bad.append("with: next decision not read")
    out: dict = {"unqualified": bad,
                 "decision_with_ns": decision_ns(m, w),
                 "decision_without_ns": decision_ns(m, n),
                 "with_decision": {None: None, sign: "expected", -sign: "changed",
                                   0: "none"}[decided]}
    out["changed_decision"] = out["with_decision"] in ("changed", "none")
    names = (f"{n}_prog", f"{w}_err_cap", f"{n}_err_cap", f"{w}_err_t0",
             f"r6_{pair}_cap", f"r6_{pair}_t0")
    if not have(m, *names):
        out["unqualified"].append("no reading")
        out.update(with_v=None, without_v=None, diff_uv=None, diff_t0_uv=None)
        return out
    prog = m[f"{n}_prog"]
    out.update(
        with_departure_t0_uv=m[f"{w}_err_t0"] * 1e6,        # reported, not disqualifying
        with_outside_2pct=abs(m[f"{w}_err_t0"]) > 0.02 * abs(prog),
        with_v=prog + m[f"{w}_err_cap"],
        without_v=prog + m[f"{n}_err_cap"],
        diff_uv=m[f"r6_{pair}_cap"] * 1e6,
        diff_t0_uv=m[f"r6_{pair}_t0"] * 1e6,
        diff_pre_uv=None if m.get(pre) is None else m[pre] * 1e6,
    )
    later = [d for d in (out["decision_with_ns"], out["decision_without_ns"]) if d is not None]
    out["read_before_decision"] = bool(later) and max(later) > CAPTURE_NS
    return out


def r8_input(pairs: dict[str, dict]) -> float | None:
    """The signed R6 value offered to the R8 sum: the larger magnitude of the
    two signs at 0.1 mV after full overdrive, and nothing unless both qualify."""
    both = [pairs.get("sp0"), pairs.get("sm0")]
    if any(p is None or p["unqualified"] or p["diff_uv"] is None for p in both):
        return None
    return max((p["diff_uv"] for p in both), key=abs)


def larger_100mv(pairs: dict[str, dict], term: float | None) -> dict | None:
    """A qualified 100 mV reading after full overdrive above the R8 input."""
    if term is None:
        return None
    found = [(abs(pairs[p]["diff_uv"]), p) for p in ("bp0", "bm0")
             if p in pairs and not pairs[p]["unqualified"] and pairs[p]["diff_uv"] is not None
             and abs(pairs[p]["diff_uv"]) > abs(term)]
    if not found:
        return None
    _, pair = max(found)
    return {"pair": pair, "diff_uv": pairs[pair]["diff_uv"]}


# ---- R9 --------------------------------------------------------------------

def r9(m: dict, vcm: float, arm: str = "c") -> dict:
    """Every span of both pins, and a verdict from the spans eligible at vcm."""
    bad: list[str] = []
    out: dict = {"unqualified": bad, "graded_ff": None, "graded_at": None, "margin_ff": None,
                 "verdict": "no verdict"}
    count = len(an.T_R9)
    names = [f"{arm}_{q}{pin}_{k}" for q in "vq" for pin in "pn" for k in range(count)]
    if not have(m, *names, f"{arm}_yp_end"):
        bad.append("no R9 reading or decision")
        return out
    if m[f"{arm}_yp_end"] < 0.9:
        bad.append("the R9 arm did not decide at S3")
    eligible = R9_ELIGIBLE[round(vcm, 3)]
    graded = []
    for pin in "pn":
        v = [m[f"{arm}_v{pin}_{k}"] for k in range(count)]
        q = [-m[f"{arm}_q{pin}_{k}"] * 1e3 for k in range(count)]   # fC into the pin
        idle = [q[1] - q[0], q[count - 1] - q[count - 2]]
        block: dict = {"v": v, "idle_fc_per_ns": idle, "spans": {}}
        for span, passes in an.R9_SPANS.items():
            dirs, faults = [], []
            for i, j in passes[pin]:
                dv, dq, interval = v[j] - v[i], q[j] - q[i], j - i
                one: dict = {"from": f"E{i}", "to": f"E{j}", "interval_ns": interval,
                             "dv_mv": dv * 1e3, "dq_fc": dq, "ff": None,
                             "dwell_change_ff": None, "endpoint_ff": None}
                dirs.append(one)
                if not dv:
                    faults.append("zero span")
                    continue
                one["ff"] = dq / dv
                early = [f"{arm}_{x}{pin}_early_{k}" for x in "vq" for k in (i, j)]
                current = [f"{arm}_i{pin}_{k}" for k in (i, j)]
                if not have(m, *early, *current):
                    faults.append("settling unverified (missing endpoint current or "
                                  "shorter dwell)")
                    continue
                edv = m[f"{arm}_v{pin}_early_{j}"] - m[f"{arm}_v{pin}_early_{i}"]
                edq = -(m[f"{arm}_q{pin}_early_{j}"] - m[f"{arm}_q{pin}_early_{i}"]) * 1e3
                if not edv:
                    faults.append("zero span at the shorter dwell")
                    continue
                amps = [m[c] for c in current]
                one.update(dwell_change_ff=abs(one["ff"] - edq / edv),
                           # A x 1 ns is 1e6 fC; over the span in V that is fF
                           endpoint_ff=max(map(abs, amps)) * 1e6 * interval / abs(dv),
                           endpoint_current_na=[a * 1e9 for a in amps])
            caps = [d["ff"] for d in dirs]
            figures = [d[f] for d in dirs for f in ("dwell_change_ff", "endpoint_ff")]
            value = None if None in caps else sum(caps) / len(caps)
            spans = [abs(d["dv_mv"]) * 1e-3 for d in dirs if d["dv_mv"]]
            drift = (max(map(abs, idle)) * dirs[0]["interval_ns"] / min(spans)
                     if len(spans) == len(dirs) else None)
            settling = None if None in figures else max(figures)
            if settling is not None and settling > R9_SETTLING_FF:
                worst = max(dirs, key=lambda d: max(d["dwell_change_ff"], d["endpoint_ff"]))
                faults.append(f"settling failed (dwell change {worst['dwell_change_ff']:.3g} fF, "
                              f"endpoint {worst['endpoint_ff']:.3g} fF)")
            block["spans"][span] = {
                "ff": value, "drift_ff": drift, "settling_ff": settling,
                "margin_ff": None if None in (drift, settling) else drift + settling,
                "eligible": span in eligible, "faults": faults, "directions": dirs}
            if span in eligible:
                bad += [f"R9 {fault} on {pin}, {span}" for fault in faults]
                graded.append((value, block["spans"][span]["margin_ff"], f"{pin} {span}"))
        out[pin] = block
    known = [(v, mg, at) for v, mg, at in graded if v is not None]
    if known:
        out["graded_ff"], _, out["graded_at"] = max(known, key=lambda x: x[0])
    margins = [mg for _, mg, _ in graded if mg is not None]
    out["margin_ff"] = max(margins) if margins else None
    if not bad:
        if all(v + mg <= an.LIMIT_R9_FF for v, mg, _ in graded):
            out["verdict"] = "pass"
        elif any(v - mg > an.LIMIT_R9_FF for v, mg, _ in graded):
            out["verdict"] = "miss"
        else:
            bad.append("R9 uncertainty overlaps the limit")
    return out


# ---- control ---------------------------------------------------------------

def control_expected(cs_pf: float) -> dict[str, float]:
    """What the stand-in must make the R5 and R6 cards read, in volts."""
    cs = cs_pf * 1e-12
    at_fall = 0.9995e-9           # charge delivered when the 1 ps fall starts
    exp: dict[str, float] = {}
    for arm, cfg in an.ARMS.items():
        scale = cfg["sign"] * an.CTL_HIST_SCALE[cfg["hist"]]
        left = scale * (an.CTL_IP - an.CTL_IN) * 1e-9 / cs
        with_arm = cfg["s2"] and not cfg["trim"]
        exp[f"{arm}_err_cap"] = left * (1 + an.CTL_S2) if with_arm else left
        if arm in an.R5_ARMS:
            exp[f"{arm}_gdepp"] = scale * (an.CTL_IP * an.RS_OHM + an.CTL_IP * at_fall / cs)
            exp[f"{arm}_gdepn"] = scale * (an.CTL_IN * an.RS_OHM + an.CTL_IN * at_fall / cs)
            exp[f"{arm}_gqp"] = scale * an.CTL_IP * 1e-9 / 1e-12
            exp[f"{arm}_gqn"] = scale * an.CTL_IN * 1e-9 / 1e-12
    for pair, (_, _, _, sign, h) in an.R6_PAIRS.items():
        residue = sign * an.CTL_HIST_SCALE[h] * an.CTL_S2 * (an.CTL_IP - an.CTL_IN) * 1e-9 / cs
        exp[f"r6_{pair}_t0"] = residue
        exp[f"r6_{pair}_cap"] = residue
    return exp


def split_expected(cs_pf: float, vcm: float) -> dict[str, dict[str, float]]:
    """pin -> span -> fF for the split stand-in, by charge conservation.

    The pin floats between C_s and its own load, so C_s*(v - source) + Q(v)
    stays what the initial condition made it. The pin is therefore not
    exactly at the common mode when its source is."""
    cs, base, extra, d9 = cs_pf * 1e-12, an.CTL_SPLIT_BASE, an.CTL_SPLIT_EXTRA, 0.05
    out = {}
    for pin, above in (("p", True), ("n", False)):
        def charge(v: float) -> float:
            over = max(v - vcm, 0.0) if above else min(v - vcm, 0.0)
            return base * v + extra * over
        v0 = vcm + d9 * an.R9_LEVELS[pin][0]
        held = charge(v0)               # the source starts on the pin
        volts = []
        for level in an.R9_LEVELS[pin]:
            src = vcm + d9 * level
            lo, hi = vcm - 1.0, vcm + 1.0
            for _ in range(80):         # cs*(v - src) + charge(v) rises with v
                mid = 0.5 * (lo + hi)
                if cs * (mid - src) + charge(mid) > held:
                    hi = mid
                else:
                    lo = mid
            volts.append(0.5 * (lo + hi))
        out[pin] = {}
        for span, passes in an.R9_SPANS.items():
            caps = [(charge(volts[j]) - charge(volts[i])) / (volts[j] - volts[i])
                    for i, j in passes[pin]]
            out[pin][span] = sum(caps) / len(caps) * 1e15
    return out


def _lines():
    lines: list[dict] = []

    def compare(row: str, what: str, exp: float, got: float | None) -> None:
        ok = got is not None and abs(got - exp) <= an.CTL_TOLERANCE * abs(exp)
        lines.append({"row": row, "what": what, "expected": exp, "measured": got, "ok": ok})

    def check(row: str, what: str, bad: list[str]) -> None:
        lines.append({"row": row, "what": what, "expected": "qualified",
                      "measured": "; ".join(bad) or "qualified", "ok": not bad})

    def outcome(row: str, what: str, want: str, got: str) -> None:
        lines.append({"row": row, "what": what, "expected": want, "measured": got,
                      "ok": want == got})
    return lines, compare, check, outcome


def check_control(m: dict, key: str) -> list[dict]:
    """The R5 and R6 control: the reductions and checks used on the DUT."""
    _, _, _, cs_pf, _ = split_key(key)
    expected = control_expected(cs_pf)
    lines, compare, check, outcome = _lines()
    check("all", "corner applied", applied(m, key))
    for arm in an.R5_ARMS:
        block = r5(m, arm)
        check("R5", f"{arm} qualifies", block["unqualified"])
        for pin in "pn":
            # A larger excursion of the other polarity must win, as on the DUT.
            p = block.get(pin)
            mv = max(p["pos_mv"], p["neg_mv"], key=abs) if p else None
            compare("R5", f"{arm}_gdep{pin}", expected[f"{arm}_gdep{pin}"],
                    None if mv is None else mv / 1e3)
            compare("R5", f"{arm}_gq{pin}", expected[f"{arm}_gq{pin}"],
                    None if p is None else p["signed_fc"] / 1e3)
        compare("R5", f"{arm}_err_cap", expected[f"{arm}_err_cap"], m.get(f"{arm}_err_cap"))
    for pair, (w, n, lvl, _, _) in an.R6_PAIRS.items():
        block = r6(m, pair)
        check("R6", f"{pair} pair qualifies", block["unqualified"])
        outcome("R6", f"{pair} next decision of the with arm", "expected",
                str(block["with_decision"]))
        for phase, field in (("t0", "diff_t0_uv"), ("cap", "diff_uv")):
            uv = block[field]
            compare("R6", f"r6_{pair}_{phase}", expected[f"r6_{pair}_{phase}"],
                    None if uv is None else uv / 1e6)
        for arm in (w, n):
            compare("R6", f"{arm}_err_cap", expected[f"{arm}_err_cap"], m.get(f"{arm}_err_cap"))
        # Exercise the ±2 % rule on the arm that is exempt from it on the DUT.
        bad = qualify(m, w)
        if lvl == "s":
            flagged = len(bad) == 1 and "pin differential off" in bad[0]
            outcome("R6", f"{w} is flagged for its pin differential only", "flagged",
                    "flagged" if flagged else "; ".join(bad) or "not flagged")
        else:
            check("R6", f"{w} within 2 %", bad)
    return lines


def check_control_r9(m: dict, key: str) -> list[dict]:
    """The R9 control: a linear load, a split load and a slow one."""
    _, _, _, cs_pf, vcm = split_key(key)
    lines, compare, check, outcome = _lines()
    check("all", "corner applied", applied(m, key))
    linear = r9(m, vcm, "c")
    check("R9", "linear load qualifies", linear["unqualified"])
    outcome("R9", "linear load verdict", "pass", linear["verdict"])
    split = r9(m, vcm, "k")
    model = split_expected(cs_pf, vcm)
    check("R9", "split load qualifies", split["unqualified"])
    outcome("R9", "split load verdict", "pass" if round(vcm, 3) == 0.6 else "miss",
            split["verdict"])
    for pin, cap in (("p", an.CTL_CKP), ("n", an.CTL_CKN)):
        for span in an.R9_SPANS:
            compare("R9", f"c {pin} {span}", cap * 1e15,
                    linear.get(pin, {}).get("spans", {}).get(span, {}).get("ff"))
            compare("R9", f"k {pin} {span}", model[pin][span],
                    split.get(pin, {}).get("spans", {}).get(span, {}).get("ff"))
    slow = r9(m, vcm, "u")
    failed = any("settling failed" in why for why in slow["unqualified"])
    outcome("R9", "slow load verdict", "no verdict", slow["verdict"])
    outcome("R9", "slow load fails a settling check", "failed",
            "failed" if failed else "; ".join(slow["unqualified"]) or "settled")
    reading = slow.get("graded_ff")
    below = reading is not None and reading < an.LIMIT_R9_FF
    outcome("R9", "slow load reads below the limit at the readings", "below",
            "below" if below else f"{reading}")
    return lines


def control_failures(r56: dict[str, dict], r9c: dict[str, dict]) -> dict:
    """(C_s, V_CM) case -> rows whose control failed or is missing there."""
    failed: dict[tuple[float, float], set[str]] = {}
    for key in grid_keys(control=True):
        _, _, _, cs, vcm = split_key(key)
        rows = failed.setdefault((cs, vcm), set())
        for data, checker, all_rows in ((r56, check_control, {"R5", "R6"}),
                                        (r9c, check_control_r9, {"R9"})):
            if key not in data:
                rows.update(all_rows)
                continue
            for line in checker(data[key], key):
                if not line["ok"]:
                    rows.update(all_rows if line["row"] == "all" else {line["row"]})
    return failed


# ---- one unit, one campaign ------------------------------------------------

def missing_r56(reason: str) -> dict:
    none5 = {"unqualified": [reason], "graded_mv": None, "decision_ns": None}
    none6 = {"unqualified": [reason], "with_v": None, "without_v": None, "diff_uv": None,
             "diff_t0_uv": None, "decision_with_ns": None, "decision_without_ns": None,
             "with_decision": None, "changed_decision": False}
    return {"r5": {arm: {**none5, "unqualified": [reason],
                         "verdict": NOT_GRADED if an.ARMS[arm]["hist"] else "no verdict"}
                   for arm in an.R5_ARMS},
            "r6": {pair: {**none6, "unqualified": [reason]} for pair in an.R6_PAIRS}}


def missing_r9(reason: str) -> dict:
    return {"unqualified": [reason], "graded_ff": None, "graded_at": None, "margin_ff": None,
            "verdict": "no verdict"}


def grade_r56(m: dict, key: str, invalid_rows: set[str]) -> dict:
    wrong = [f"corner not applied: {w}" for w in applied(m, key)]
    unit = {"r5": {arm: r5(m, arm) for arm in an.R5_ARMS},
            "r6": {pair: r6(m, pair) for pair in an.R6_PAIRS}}
    for row, blocks in (("R5", unit["r5"]), ("R6", unit["r6"])):
        for block in blocks.values():
            block["unqualified"] = wrong + block["unqualified"]
            if row in invalid_rows:
                block["unqualified"].append("control failed for this source and common mode")
    for arm, block in unit["r5"].items():
        block["verdict"] = r5_verdict(arm, block)
    return unit


def grade_r9(m: dict, key: str, invalid_rows: set[str]) -> dict:
    block = r9(m, split_key(key)[4])
    block["unqualified"] = ([f"corner not applied: {w}" for w in applied(m, key)]
                            + block["unqualified"])
    if "R9" in invalid_rows:
        block["unqualified"].append("control failed for this source and common mode")
    if block["unqualified"]:
        block["verdict"] = "no verdict"
    return block


def grade_run(r56: dict, r56_errors: dict, r9d: dict, r9_errors: dict,
              invalid: dict[tuple[float, float], set[str]]) -> dict[str, dict]:
    out = {}
    for key in grid_keys():
        _, _, _, cs, vcm = split_key(key)
        rows = invalid.get((cs, vcm), set())
        if key not in r56:
            unit = missing_r56("unit missing from the envelope")
        elif key in r56_errors:
            unit = missing_r56(f"unit did not complete: {r56_errors[key]}")
        else:
            unit = grade_r56(r56[key], key, rows)
        if key not in r9d:
            unit["r9"] = missing_r9("unit missing from the envelope")
        elif key in r9_errors:
            unit["r9"] = missing_r9(f"unit did not complete: {r9_errors[key]}")
        else:
            unit["r9"] = grade_r9(r9d[key], key, rows)
        unit["r8_input_uv"] = r8_input(unit["r6"])
        unit["r8_100mv_larger"] = larger_100mv(unit["r6"], unit["r8_input_uv"])
        out[key] = unit
    return out


def _r5q(arm):
    return lambda u: u["r5"][arm]["graded_mv"]


def _r6q(pair):
    return lambda u: u["r6"][pair]["diff_uv"]


def _r8_magnitude(unit: dict) -> float | None:
    # Rounding can switch which of two mirrored trials supplies the signed term.
    term = unit["r8_input_uv"]
    return None if term is None else abs(term)


#: quantity -> (deck that produces it, how to read it from a graded unit)
QUANTITIES = {
    **{f"R5 +{an.LEVEL[lvl]} {an.AFTER[h]}, larger pin (mV)": ("r56", _r5q(arm))
       for arm, (lvl, h) in an.R5_ARMS.items()},
    **{f"R6 {'+' if sign > 0 else '-'}{an.LEVEL[lvl]} {an.AFTER[h]}, with - without (uV)":
       ("r56", _r6q(pair)) for pair, (_, _, lvl, sign, h) in an.R6_PAIRS.items()},
    "R8 input (uV)": ("r56", _r8_magnitude),
    "R9, largest eligible value (fF)": ("r9", lambda u: u["r9"]["graded_ff"]),
}
VERDICTS = {
    "R5 0.1 mV": ("r56", lambda u: u["r5"]["a0"]["verdict"]),
    "R5 100 mV": ("r56", lambda u: u["r5"]["b0"]["verdict"]),
    "R9": ("r9", lambda u: u["r9"]["verdict"]),
}


def step_check(main: dict, half: dict, ran: dict[str, list[str]]) -> dict:
    """Numerical tolerance per quantity and the verdicts the half-step run
    changes, over the units that the half-step run of each deck completed."""
    tol = {}
    for name, (deck, read) in QUANTITIES.items():
        diffs = [(abs(read(main[k]) - read(half[k])), k) for k in ran[deck]
                 if read(main[k]) is not None and read(half[k]) is not None]
        worst = max(diffs, default=(None, None))
        tol[name] = {"max_abs_change": worst[0], "at": worst[1], "compared": len(diffs)}
    changed = [{"point": k, "row": row, "main": read(main[k]), "halfstep": read(half[k])}
               for row, (deck, read) in VERDICTS.items() for k in ran[deck]
               if read(main[k]) != read(half[k])]
    decisions = [{"point": k, "pair": pair, "main": main[k]["r6"][pair]["with_decision"],
                  "halfstep": half[k]["r6"][pair]["with_decision"]}
                 for k in ran["r56"] for pair in an.R6_PAIRS
                 if main[k]["r6"][pair]["with_decision"] != half[k]["r6"][pair]["with_decision"]]
    terms = [{"point": k, "main": main[k]["r8_input_uv"], "halfstep": half[k]["r8_input_uv"]}
             for k in ran["r56"]
             if (main[k]["r8_input_uv"] is None) != (half[k]["r8_input_uv"] is None)]
    return {"tolerance": tol, "verdict_changes": changed, "decision_changes": decisions,
            "r8_input_changes": terms,
            "units_compared": {deck: len(keys) for deck, keys in ran.items()},
            "units_not_run": {deck: [k for k in grid_keys() if k not in keys]
                              for deck, keys in ran.items()}}


def withdraw(main: dict[str, dict], changes: list[dict]) -> None:
    for change in changes:
        point = main[change["point"]]
        block = {"R5 0.1 mV": point["r5"]["a0"], "R5 100 mV": point["r5"]["b0"],
                 "R9": point["r9"]}[change["row"]]
        block["unqualified"].append(
            f"verdict depends on the time step ({change['main']} / {change['halfstep']})")
        block["verdict"] = "no verdict"


def not_obtained(campaign: Path, run: str, envelope: dict) -> dict | None:
    """A run the fleet never accepted. ``klt sim`` then writes an error report
    with no unit in it: no job ran, so there is no worker to check, and every
    unit of the run is missing. The deck and the request are still checked, so
    the run that did not happen is the one this campaign asked for."""
    err = envelope.get("error")
    if not isinstance(err, dict) or "corners" in envelope:
        return None
    body = (campaign / f"{run}.body.spice").read_bytes()
    if body != an.body_for(run, g0.campaign_dut(campaign)).encode():
        raise SystemExit(f"{run}: netlist does not match the bench and the graded DUT")
    raw_request = (campaign / f"{run}.request.json").read_bytes()
    g0.validate_request(run, json.loads(raw_request), an)
    return {
        "not_obtained": {"code": str(err.get("code") or "error"),
                         "message": str(err.get("message") or "")},
        "job_ids": [], "unlaunched_shards": 0, "instance_types": [],
        "runner_klt_versions": [], "client_klt_version": None, "worker_pdk_stamps": [],
        "engine_version": None, "models_lib_sha256": None,
        "netlist_sha256": hashlib.sha256(body).hexdigest(),
        "request_sha256": hashlib.sha256(raw_request).hexdigest(),
        "request_identity": None, "units": 0, "errored": 0,
    }


def evaluate(campaign: Path) -> dict:
    """Grade a campaign in memory from its envelopes, requests and decks."""
    evidence, data, errors = {}, {}, {}
    for run in an.RUNS:
        raw = g0.envelope_bytes(campaign, run)
        envelope = json.loads(raw)
        evidence[run] = (not_obtained(campaign, run, envelope)
                         or g0.provenance(campaign, run, envelope, bench=an))
        evidence[run]["envelope_sha256"] = hashlib.sha256(raw).hexdigest()
        data[run] = values(envelope)
        errors[run] = unit_errors(envelope)
    for run in ("array_control", "array_r9_control"):
        for key in errors[run]:
            data[run].pop(key, None)
    invalid = control_failures(data["array_control"], data["array_r9_control"])
    main = grade_run(data["array"], errors["array"], data["array_r9"], errors["array_r9"],
                     invalid)
    half = grade_run(data["array_halfstep"], errors["array_halfstep"],
                     data["array_r9_halfstep"], errors["array_r9_halfstep"], invalid)
    ran = {deck: [k for k in grid_keys() if k in data[run] and k not in errors[run]]
           for deck, run in (("r56", "array_halfstep"), ("r9", "array_r9_halfstep"))}
    steps = step_check(main, half, ran)
    withdraw(main, steps["verdict_changes"])
    dut = g0.campaign_dut(campaign)
    result = {
        "campaign": campaign.name,
        "decision_record": an.RECORD,
        "dut": {"id": dut.dut_id, "deck": dut.netlist.name,
                "netlist_sha256": dut.netlist_sha256, "params": dut.params,
                "core": compare.describe_core(dut.netlist_bytes.decode())},
        "pdk_revision": json.loads((an.REPO / "sim" / "pdk.json").read_text())["revision"],
        "commit": subprocess.check_output(
            ["git", "-C", str(an.REPO), "rev-parse", "HEAD"], text=True).strip(),
        "limits": {"r5_mv": an.LIMIT_R5_MV, "r9_ff": an.LIMIT_R9_FF,
                   "r9_settling_ff": R9_SETTLING_FF,
                   "r8_sum_uv": {f"{k:.2f}": v for k, v in an.LIMIT_R8_UV.items()}},
        "r9_times_ns": {"last_fall_ends": an.T_FALL_END, "readings": an.T_R9,
                        "shorter_dwell_earlier_by": an.R9_EARLY_NS},
        "provenance": evidence,
        "control": {key: check_control(data["array_control"][key], key)
                    for key in grid_keys(control=True) if key in data["array_control"]},
        "control_r9": {key: check_control_r9(data["array_r9_control"][key], key)
                       for key in grid_keys(control=True) if key in data["array_r9_control"]},
        "control_invalidates": {f"{cs:.2f}/{vcm:.3f}": sorted(rows)
                                for (cs, vcm), rows in invalid.items() if rows},
        "step_check": steps,
        "points": main,
        "halfstep_points": {k: {"r5": {a: {f: b.get(f) for f in ("graded_mv", "verdict")}
                                       for a, b in u["r5"].items()},
                                "r6": {p: {f: b.get(f) for f in ("diff_uv", "diff_t0_uv",
                                                                 "with_decision")}
                                       for p, b in u["r6"].items()},
                                "r8_input_uv": u["r8_input_uv"],
                                "r9": {f: u["r9"].get(f) for f in ("graded_ff", "margin_ff",
                                                                   "verdict")}}
                            for k, u in half.items()},
    }
    notes = campaign / "notes.md"
    if notes.exists():
        result["notes"] = notes.read_text()
    return result


def grade(campaign: Path) -> int:
    from kltsim import array_note_record
    record = an.EXPERIMENT / "records" / f"{campaign.name}.md"
    if record.exists():
        raise SystemExit(f"{record} exists; records are append-only")
    result = evaluate(campaign)
    (campaign / "results.json").write_text(json.dumps(result, indent=1) + "\n")
    (campaign / "r9_directions.csv").write_text(array_note_record.directions_csv(result))
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(array_note_record.render(result))
    print(record)
    return 0
