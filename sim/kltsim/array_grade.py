"""Grade the array-source kickback campaign (``array_kickback.py grade``).

Everything here works on the ``{measurement name: value}`` map of one unit, so
the rules can be tested without a simulator. The rules are those of
``spec/decision-records/0006-array-source-kickback-definitions.md``.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import subprocess
from itertools import product
from pathlib import Path

from kltsim import array_kickback as ak
from kltsim import build, compare

STILL_V = 1e-9            # "does not change": maximum - minimum, volts
EVAL_NS = 3.125 - 0.05    # 50 % of the rise to the start of the falling ramp
CAPTURE_NS = 2.0          # R6 reading, after the 50 % point of the rise
ARMS_AGREE_V = 1e-6       # the two R6 arms' vinp - vinn before the preceding strobe


def unit_key(corner: dict) -> str:
    params = corner.get("params") or {}
    return (f"{corner['process'].replace('mos_', '')}/"
            f"{int(round(corner['temperature_c']))}/"
            f"{corner['supply_v']['vsup']:.2f}/"
            f"{params['cs'] * 1e12:.2f}/{params['dut_vcm']:.3f}")


def split_key(key: str) -> tuple[str, int, float, float, float]:
    proc, temp, vdd, cs, vcm = key.split("/")
    return proc, int(temp), float(vdd), float(cs), float(vcm)


def grid_keys(control: bool = False) -> list[str]:
    procs = ["tt"] if control else ak.PROCESSES
    temps = [27] if control else ak.TEMPERATURES
    return [f"{p}/{t}/{v:.2f}/{c:.2f}/{m:.3f}" for p in procs for t in temps
            for v in ak.SUPPLIES for c, m in ak.CASES]


def values(envelope: dict) -> dict[str, dict]:
    return {unit_key(c): {m["name"]: m.get("value") for m in c.get("measurements", [])
                          if m.get("status") == "pass"}
            for c in envelope.get("corners", [])}


def have(m: dict, *names: str) -> bool:
    return all(m.get(n) is not None and math.isfinite(m[n]) for n in names)


def moved(hi: float, lo: float) -> bool:
    """More than 1 nV between a maximum and a minimum. Values arrive with six
    significant digits, so two that differ by one in the last digit of a
    207 µV trim are exactly 1 nV apart and meet the limit. In binary floating
    point that difference lands a hair above or below 1e-9; the 1 fV of slack
    makes the answer the same either way."""
    return hi - lo > STILL_V + 1e-15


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
    if not have(m, "vfs") or abs(m["vfs"] - ak.full_overdrive(vdd, vcm)) > 1e-5:
        bad.append(f"full overdrive {m.get('vfs')} V")
    return bad


def qualify(m: dict, arm: str, control: bool = False, pin_check: bool = True) -> list[str]:
    """Failed or missing checks of one graded run; empty means qualified.

    ``pin_check=False`` is the R6 run with the preceding strobe: the profile
    reports its departure from the programmed differential and does not
    disqualify it, because that departure is the residue being measured."""
    cfg = ak.ARMS[arm]
    bad = []

    def need(*names: str) -> bool:
        missing = [n for n in names if not have(m, n)]
        if missing:
            bad.append("no value: " + ", ".join(missing))
        return not missing

    # applied stimulus
    if need(f"{arm}_prog", f"{arm}_err_t0"):
        prog = m[f"{arm}_prog"]
        if abs(prog - cfg["x"]) > 1e-9:
            bad.append(f"programme {prog} V is not {cfg['x']} V")
        elif pin_check and abs(m[f"{arm}_err_t0"]) > 0.02 * abs(prog):
            bad.append(f"pin differential off by {m[f'{arm}_err_t0'] / prog:+.2%} at t0")
    # fresh decision
    if need(f"{arm}_dout_m1", f"{arm}_dout_t0", f"{arm}_doutb_t0"):
        if not (m[f"{arm}_dout_m1"] <= 0.1 and m[f"{arm}_dout_t0"] <= 0.1
                and m[f"{arm}_doutb_t0"] >= 0.9):
            bad.append("output not low before t0")
    # correct decision, inside the evaluation phase
    if m.get(f"{arm}_td") is None or m.get(f"{arm}_tdb") is None:
        bad.append("output did not cross 50 %")
    elif not (0 < m[f"{arm}_td"] * 1e9 <= EVAL_NS and 0 < m[f"{arm}_tdb"] * 1e9 <= EVAL_NS):
        bad.append("output crossed after the clock fell")
    if need(f"{arm}_dout_end", f"{arm}_doutb_end"):
        if not (m[f"{arm}_dout_end"] >= 0.9 and m[f"{arm}_doutb_end"] <= 0.1):
            bad.append("output not high at the end of evaluation")
    # drive off: trim control low, trim state and programme still
    still = ["cal_hold_max", f"{arm}_prog_max", f"{arm}_prog_min"]
    source_arm = arm if cfg["trim"] else "n" + arm[1:]   # ws -> ns, wb -> nb
    still += [f"{source_arm}_trim{p}_{b}" for p in "pn" for b in ("max", "min")]
    if need(*still):
        if abs(m["cal_hold_max"]) > STILL_V:
            bad.append("trim control not off")
        if moved(m[f"{arm}_prog_max"], m[f"{arm}_prog_min"]):
            bad.append("programme moved")
        for p in "pn":
            if moved(m[f"{source_arm}_trim{p}_max"], m[f"{source_arm}_trim{p}_min"]):
                bad.append(f"source {p} moved")
    # initialisation
    if need(f"{arm}_dout_s1") and m[f"{arm}_dout_s1"] > 0.1:
        bad.append("S1 did not leave dout low")
    # preceding decision
    if cfg["s2"]:
        if need(f"{arm}_prog_pre", f"{arm}_err_pre", "vfs", f"{arm}_dout_pre"):
            pre = m[f"{arm}_prog_pre"]
            if abs(pre + m["vfs"]) > 1e-6:
                bad.append(f"preceding programme {pre} V is not -V_FS")
            elif abs(m[f"{arm}_err_pre"]) > 0.02 * abs(pre):
                bad.append("preceding pin differential off by more than 2 %")
            if m[f"{arm}_dout_pre"] > 0.1:
                bad.append("dout not low after the preceding strobe")
        if not control and need(f"{arm}_lp_pre", f"{arm}_ln_pre", "vdd_meas"):
            vdd = m["vdd_meas"]
            if not (m[f"{arm}_lp_pre"] <= 0.1 * vdd and m[f"{arm}_ln_pre"] >= 0.9 * vdd):
                bad.append("latch nodes do not show a negative preceding decision")
    return bad


def decision_ns(m: dict, arm: str) -> float | None:
    if m.get(f"{arm}_td") is None or m.get(f"{arm}_tdb") is None:
        return None
    return max(m[f"{arm}_td"], m[f"{arm}_tdb"]) * 1e9


# ---- the three quantities --------------------------------------------------

def peak(m: dict, stem: str) -> tuple[float, float, float] | None:
    """(largest magnitude, positive extreme, negative extreme) of a max/min pair."""
    hi, lo = m.get(f"{stem}_max"), m.get(f"{stem}_min")
    if not have(m, f"{stem}_max", f"{stem}_min") or hi < lo:
        return None
    return max(abs(hi), abs(lo)), hi, lo


def r5(m: dict, arm: str, control: bool = False) -> dict:
    out: dict = {"unqualified": qualify(m, arm, control), "decision_ns": decision_ns(m, arm)}
    worst = None
    for pin in "pn":
        dep, chg = peak(m, f"{arm}_gdep{pin}"), peak(m, f"{arm}_gq{pin}")
        whole, chg_whole = peak(m, f"{arm}_udep{pin}"), peak(m, f"{arm}_uq{pin}")
        reset = peak(m, f"{arm}_rdep{pin}")
        if dep is None or chg is None:
            out["unqualified"].append(f"no peak on pin {pin}")
            continue
        signed_q = chg[1] if abs(chg[1]) >= abs(chg[2]) else chg[2]
        out[pin] = {
            "peak_mv": dep[0] * 1e3, "pos_mv": dep[1] * 1e3, "neg_mv": dep[2] * 1e3,
            "peak_fc": chg[0] * 1e3, "signed_fc": signed_q * 1e3,
            "at_t0_uv": None if m.get(f"{arm}_dep{pin}_t0") is None
            else m[f"{arm}_dep{pin}_t0"] * 1e6,
            "evaluation_peak_mv": None if whole is None else whole[0] * 1e3,
            "evaluation_peak_fc": None if chg_whole is None else chg_whole[0] * 1e3,
            "reset_edge_peak_mv": None if reset is None else reset[0] * 1e3,
        }
        worst = dep[0] * 1e3 if worst is None else max(worst, dep[0] * 1e3)
    out["graded_mv"] = worst if "p" in out and "n" in out else None
    out["verdict"] = verdict_max(out["graded_mv"], ak.LIMIT_R5_MV, out["unqualified"])
    return out


def verdict_max(value: float | None, limit: float, unqualified: list[str]) -> str:
    if value is None or unqualified:
        return "no verdict"
    return "pass" if value <= limit else "miss"


def r6(m: dict, pair: str, control: bool = False) -> dict:
    with_arm, without_arm, _ = ak.R6_PAIRS[pair]
    bad = [f"with: {b}" for b in qualify(m, with_arm, control, pin_check=False)]
    bad += [f"without: {b}" for b in qualify(m, without_arm, control)]
    # A setting error must not be read as residue: up to the preceding strobe
    # the two arms have the same sources and the same history, so their pins
    # must agree there.
    pre = (f"{with_arm}_err_pre", f"{without_arm}_err_pre")
    if not have(m, *pre):
        bad.append("no value: " + ", ".join(pre))
    elif abs(m[pre[0]] - m[pre[1]]) > ARMS_AGREE_V:
        bad.append("arms differ before the preceding strobe by "
                   f"{(m[pre[0]] - m[pre[1]]) * 1e6:+.3f} uV")
    out: dict = {"unqualified": bad,
                 "decision_with_ns": decision_ns(m, with_arm),
                 "decision_without_ns": decision_ns(m, without_arm)}
    names = (f"{with_arm}_prog", f"{with_arm}_err_cap", f"{without_arm}_err_cap",
             f"r6{pair}_cap", f"r6{pair}_t0")
    if not have(m, *names):
        out["unqualified"].append("no reading")
        out.update(with_v=None, without_v=None, diff_uv=None, diff_t0_uv=None)
        return out
    prog = m[f"{with_arm}_prog"]
    if m.get(f"{with_arm}_err_t0") is not None:
        # reported, not disqualifying
        out["with_departure_t0_uv"] = m[f"{with_arm}_err_t0"] * 1e6
        out["with_outside_2pct"] = abs(m[f"{with_arm}_err_t0"]) > 0.02 * abs(prog)
    out.update(
        with_v=prog + m[f"{with_arm}_err_cap"],
        without_v=prog + m[f"{without_arm}_err_cap"],
        diff_uv=m[f"r6{pair}_cap"] * 1e6,
        diff_t0_uv=m[f"r6{pair}_t0"] * 1e6,
    )
    later = [d for d in (out["decision_with_ns"], out["decision_without_ns"]) if d is not None]
    out["read_before_decision"] = bool(later) and max(later) > CAPTURE_NS
    return out


def r6_term(pairs: dict[str, dict]) -> float | None:
    """The signed value proposed for the R8 sum: the larger magnitude of the
    two next-trial inputs, and nothing unless both pairs qualify."""
    if any(p["unqualified"] or p["diff_uv"] is None for p in pairs.values()):
        return None
    return max((p["diff_uv"] for p in pairs.values()), key=abs)


R9_MOVES = {"antiphase": (1, 2), "common": (4, 5)}
R9_SETTLING_FF = 0.01 * ak.LIMIT_R9_FF   # proposed resolution, per direction


def r9(m: dict) -> dict:
    """Keep finite-time readings even when the settled load is unknown."""
    bad = []
    out: dict = {"unqualified": bad, "graded_ff": None, "drift_bound_ff": None,
                 "settling_ff": None, "verdict": "no verdict"}
    names = [f"c_{q}{pin}_{k}" for q in "vq" for pin in "pn" for k in range(len(ak.T_R9))]
    if not have(m, *names, "c_dout_end"):
        bad.append("no R9 reading or decision")
        return out
    if m["c_dout_end"] < 0.9:
        bad.append("the R9 arm did not decide at S3")
    checks = [f"c_{probe}_{k}" for pin in "pn" for k in range(1, 7)
              for probe in (f"v{pin}_early", f"q{pin}_early", f"i{pin}")]
    evidence = have(m, *checks)
    if not evidence:
        bad.append("R9 settling unverified (missing endpoint current or shorter dwell)")

    worst = drift_bound = settling = 0.0
    for pin in "pn":
        v = [m[f"c_v{pin}_{k}"] for k in range(8)]
        q = [-m[f"c_q{pin}_{k}"] * 1e3 for k in range(8)]   # fC into the pin
        idle = [q[1] - q[0], q[7] - q[6]]
        readings = {"span_v": [min(v), max(v)], "drift_fc_per_ns": idle}
        if evidence:
            readings["endpoint_current_a"] = [m[f"c_i{pin}_{k}"] for k in range(1, 7)]
        for move, steps in R9_MOVES.items():
            caps, changes = [], []
            for i in steps:
                dv = v[i + 1] - v[i]
                if not dv:
                    bad.append(f"zero R9 span on {pin} {move} step {i}")
                    return out
                cap = (q[i + 1] - q[i]) / dv
                caps.append(cap)
                drift_bound = max(drift_bound, max(map(abs, idle)) / abs(dv))
                if not evidence:
                    continue

                # Compare the individual directions before averaging. An idle
                # interval on either side of the sweep cannot see a step tail.
                early_dv = m[f"c_v{pin}_early_{i+1}"] - m[f"c_v{pin}_early_{i}"]
                if not early_dv:
                    bad.append(f"zero early R9 span on {pin} {move} step {i}")
                    return out
                early_dq = (m[f"c_q{pin}_early_{i}"] - m[f"c_q{pin}_early_{i+1}"]) * 1e3
                change = abs(cap - early_dq / early_dv)
                changes.append(change)
                # Charge at the larger endpoint current for one step interval
                # (1 ns), referred to this step's own span in fF.
                current = max(abs(m[f"c_i{pin}_{k}"]) for k in (i, i + 1))
                tail = current * 1e6 / abs(dv)
                settling = max(settling, change, tail)
                if max(change, tail) > R9_SETTLING_FF:
                    bad.append(f"R9 settling failed on {pin} {move} step {i} "
                               f"(dwell change {change:.3g} fF, endpoint {tail:.3g} fF)")
            readings[f"{move}_ff"] = sum(caps) / 2
            readings[f"{move}_dq_fc"] = [q[i + 1] - q[i] for i in steps]
            readings[f"{move}_dv_mv"] = [(v[i + 1] - v[i]) * 1e3 for i in steps]
            if evidence:
                readings[f"{move}_dwell_change_ff"] = changes
            worst = max(worst, readings[f"{move}_ff"])
        out[pin] = readings
    out.update(graded_ff=worst, drift_bound_ff=drift_bound,
               settling_ff=settling if evidence else None)
    if not bad:
        margin = drift_bound + settling
        if worst + margin <= ak.LIMIT_R9_FF:
            out["verdict"] = "pass"
        elif worst - margin > ak.LIMIT_R9_FF:
            out["verdict"] = "miss"
        else:
            bad.append("R9 uncertainty overlaps the limit")
    return out


# ---- control ---------------------------------------------------------------

def control_expected(cs_pf: float) -> dict[str, float]:
    """What the stand-in must make the cards read (V, or F for the R9 arm)."""
    cs = cs_pf * 1e-12
    at_fall = 0.9995e-9           # charge delivered when the 1 ps fall starts
    exp: dict[str, float] = {}
    for arm in ak.R5_ARMS:
        exp[f"{arm}_gdepp_max"] = ak.CTL_IP * ak.RS_OHM + ak.CTL_IP * at_fall / cs
        exp[f"{arm}_gdepn_min"] = ak.CTL_IN * ak.RS_OHM + ak.CTL_IN * at_fall / cs
        exp[f"{arm}_gqp_max"] = ak.CTL_IP * 1e-9 / 1e-12
        exp[f"{arm}_gqn_min"] = ak.CTL_IN * 1e-9 / 1e-12
        exp[f"{arm}_err_cap"] = (ak.CTL_IP - ak.CTL_IN) * 1e-9 / cs
    for pair in ak.R6_PAIRS:
        residue = ak.CTL_S2 * (ak.CTL_IP - ak.CTL_IN) * 1e-9 / cs
        exp[f"r6{pair}_t0"] = residue
        exp[f"r6{pair}_cap"] = residue
    return exp


def check_control(m: dict, key: str) -> list[dict]:
    """Exercise the same reductions and qualifications used on the DUT."""
    _, _, _, cs_pf, _ = split_key(key)
    expected = control_expected(cs_pf)
    lines = []

    def compare(row: str, what: str, exp: float, got: float | None) -> None:
        ok = got is not None and abs(got - exp) <= ak.CTL_TOLERANCE * abs(exp)
        lines.append({"row": row, "what": what, "expected": exp, "measured": got, "ok": ok})

    def check(row: str, what: str, bad: list[str]) -> None:
        lines.append({"row": row, "what": what, "expected": "qualified",
                      "measured": "; ".join(bad) or "qualified", "ok": not bad})

    check("all", "corner applied", applied(m, key))
    for arm in ak.R5_ARMS:
        block = r5(m, arm, control=True)
        check("R5", f"{arm} qualifies", block["unqualified"])
        for pin, extreme in (("p", "max"), ("n", "min")):
            # The expected polarity names the card, but a larger opposite
            # excursion must win just as it would on the DUT.
            p = block.get(pin)
            mv = max(p["pos_mv"], p["neg_mv"], key=abs) if p else None
            for probe, value in (("gdep", mv), ("gq", p["signed_fc"] if p else None)):
                name = f"{arm}_{probe}{pin}_{extreme}"
                compare("R5", name, expected[name], None if value is None else value / 1e3)
        name = f"{arm}_err_cap"
        compare("R5", name, expected[name], m.get(name))

    for pair, (with_arm, without_arm, _) in ak.R6_PAIRS.items():
        block = r6(m, pair, control=True)
        check("R6", f"{pair} pair qualifies", block["unqualified"])
        for phase, field in (("t0", "diff_t0_uv"), ("cap", "diff_uv")):
            name = f"r6{pair}_{phase}"
            uv = block[field]
            compare("R6", name, expected[name], None if uv is None else uv / 1e6)
        for arm, scale in ((with_arm, 1 + ak.CTL_S2), (without_arm, 1)):
            name = f"{arm}_err_cap"
            compare("R6", name, scale * expected["a_err_cap"], m.get(name))

    # Separately exercise the ±2 % rule even on the two exempt arms.
    check("R6", "wb within 2 %", qualify(m, "wb", control=True))
    bad = qualify(m, "ws", control=True)
    refused = len(bad) == 1 and "pin differential off" in bad[0]
    lines.append({"row": "R6", "what": "ws is flagged for its pin differential only",
                  "expected": "flagged", "measured": "; ".join(bad) or "not flagged",
                  "ok": refused})
    cap = r9(m)
    check("R9", "R9 qualifies", cap["unqualified"])
    for pin, exp in (("p", ak.CTL_CKP), ("n", ak.CTL_CKN)):
        for move in R9_MOVES:
            name = f"{move}_ff"
            compare("R9", f"c {pin} {name}", exp * 1e15, cap.get(pin, {}).get(name))
    return lines


def control_failures(control: dict[str, dict]) -> dict[tuple[float, float], set[str]]:
    """(C_s, V_CM) case -> rows whose control failed or is missing there."""
    failed: dict[tuple[float, float], set[str]] = {}
    for key in grid_keys(control=True):
        _, _, _, cs, vcm = split_key(key)
        rows = failed.setdefault((cs, vcm), set())
        if key not in control:
            rows.update({"R5", "R6", "R9"})
            continue
        for line in check_control(control[key], key):
            if not line["ok"]:
                rows.update({"R5", "R6", "R9"} if line["row"] == "all" else {line["row"]})
    return failed


# ---- one unit, one campaign ------------------------------------------------

def grade_unit(m: dict, key: str, invalid_rows: set[str]) -> dict:
    wrong = applied(m, key)
    unit = {"r5": {arm: r5(m, arm) for arm in ak.R5_ARMS},
            "r6": {pair: r6(m, pair) for pair in ak.R6_PAIRS},
            "r9": r9(m)}
    for block in (*unit["r5"].values(), *unit["r6"].values(), unit["r9"]):
        block["unqualified"] = [f"corner not applied: {w}" for w in wrong] + block["unqualified"]
    for row, blocks in (("R5", unit["r5"].values()), ("R6", unit["r6"].values()),
                        ("R9", [unit["r9"]])):
        if row in invalid_rows:
            for block in blocks:
                block["unqualified"].append("control failed for this source and common mode")
    for block in unit["r5"].values():
        block["verdict"] = verdict_max(block["graded_mv"], ak.LIMIT_R5_MV, block["unqualified"])
    if unit["r9"]["unqualified"]:
        unit["r9"]["verdict"] = "no verdict"
    unit["r6_term_uv"] = r6_term(unit["r6"])
    return unit


def missing_unit(reason: str) -> dict:
    none5 = {"unqualified": [reason], "graded_mv": None, "verdict": "no verdict",
             "decision_ns": None}
    none6 = {"unqualified": [reason], "with_v": None, "without_v": None, "diff_uv": None,
             "diff_t0_uv": None, "decision_with_ns": None, "decision_without_ns": None}
    return {"r5": {arm: dict(none5) for arm in ak.R5_ARMS},
            "r6": {pair: dict(none6) for pair in ak.R6_PAIRS},
            "r9": {"unqualified": [reason], "graded_ff": None, "drift_bound_ff": None,
                   "settling_ff": None, "verdict": "no verdict"},
            "r6_term_uv": None}


def grade_run(data: dict[str, dict], errors: dict[str, str],
              invalid: dict[tuple[float, float], set[str]]) -> dict[str, dict]:
    out = {}
    for key in grid_keys():
        _, _, _, cs, vcm = split_key(key)
        if key not in data:
            out[key] = missing_unit("unit missing from the envelope")
        elif key in errors:
            out[key] = missing_unit(f"unit did not complete: {errors[key]}")
        else:
            out[key] = grade_unit(data[key], key, invalid.get((cs, vcm), set()))
    return out


#: quantity -> how to read it from a graded unit
QUANTITIES = {
    "R5 0.1 mV, larger pin (mV)": lambda u: u["r5"]["a"]["graded_mv"],
    "R5 100 mV, larger pin (mV)": lambda u: u["r5"]["b"]["graded_mv"],
    "R6 0.1 mV, with - without (uV)": lambda u: u["r6"]["s"]["diff_uv"],
    "R6 100 mV, with - without (uV)": lambda u: u["r6"]["b"]["diff_uv"],
    "R9, larger pin and movement (fF)": lambda u: u["r9"]["graded_ff"],
}
VERDICTS = {
    "R5 0.1 mV": lambda u: u["r5"]["a"]["verdict"],
    "R5 100 mV": lambda u: u["r5"]["b"]["verdict"],
    "R9": lambda u: u["r9"]["verdict"],
}


def step_check(main: dict[str, dict], half: dict[str, dict], ran: list[str]) -> dict:
    """Numerical tolerance per quantity and the verdicts the half-step run
    changes, over the units ``ran`` that the half-step run completed."""
    tol = {}
    for name, read in QUANTITIES.items():
        diffs = [(abs(read(main[k]) - read(half[k])), k) for k in ran
                 if read(main[k]) is not None and read(half[k]) is not None]
        worst = max(diffs, default=(None, None))
        tol[name] = {"max_abs_change": worst[0], "at": worst[1], "compared": len(diffs)}
    changed = [{"point": k, "row": row, "main": read(main[k]), "halfstep": read(half[k])}
               for k in ran for row, read in VERDICTS.items()
               if read(main[k]) != read(half[k])]
    return {"tolerance": tol, "verdict_changes": changed, "units_compared": len(ran),
            "units_not_run": [k for k in grid_keys() if k not in ran]}


def withdraw(main: dict[str, dict], changes: list[dict]) -> None:
    for change in changes:
        block = {"R5 0.1 mV": main[change["point"]]["r5"]["a"],
                 "R5 100 mV": main[change["point"]]["r5"]["b"],
                 "R9": main[change["point"]]["r9"]}[change["row"]]
        block["unqualified"].append(
            f"verdict depends on the time step ({change['main']} / {change['halfstep']})")
        block["verdict"] = "no verdict"


def unit_errors(envelope: dict) -> dict[str, str]:
    """Units that did not run to completion, with the first diagnostic."""
    out = {}
    for c in envelope.get("corners", []):
        if c.get("status") != "pass":
            codes = [d.get("code", "?") for d in c.get("diagnostics", [])
                     if d.get("severity") != "info"]
            out[unit_key(c)] = ", ".join(codes) or c.get("status") or "missing status"
    return out


def envelope_bytes(campaign: Path, run: str) -> bytes:
    """The envelope as ``klt sim`` wrote it. A 270-unit envelope is about
    28 MB of JSON, so campaigns keep them gzipped; hashes are of the JSON."""
    plain = campaign / f"{run}.envelope.json"
    packed = campaign / f"{run}.envelope.json.gz"
    if not packed.exists():
        return plain.read_bytes()
    raw = gzip.decompress(packed.read_bytes())
    # --resume can write a new report beside a compressed partial run.
    if plain.exists() and plain.read_bytes() != raw:
        raise SystemExit(f"{run}: conflicting {plain.name} and {packed.name}. "
                         "Keep only the final report before grading.")
    return raw


def request_identity(request: dict) -> str:
    """klt sim_netlist_identity.request_identity (e529ab2c), without a klt dependency.

    The envelope identifies the measurement definition. The full request,
    including the grid and execution options, is checked against the builder.
    """
    definition = {k: v for k, v in request.items()
                  if k not in ("corners", "exclude", "backend", "remote", "batch")}
    options = dict(definition.pop("options", {}))
    options.pop("require_pdk_match", None)
    if options:
        definition["options"] = options
    definition["measurements"] = [
        {k: v for k, v in m.items() if k != "on_unreached"} for m in request["measurements"]]
    canonical = json.dumps(definition, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode()).hexdigest()


def requested_corners(request: dict) -> dict[str, dict]:
    """Exact axes and klt worker ID for each (rounded) display key."""
    grid = request["corners"]
    cases = zip(grid["params"]["cs"], grid["params"]["dut_vcm"])
    expected = {}
    for proc, temp, vdd, (cs, vcm) in product(
            grid["process"], grid["temperature_c"], grid["supply_v"]["vsup"], cases):
        # klt uses three decimals for a single rail and round-trip parameter values.
        corner = {
            "corner_id": f"{proc}/{vdd:.3f}V/{temp:g}C/params:cs={cs},dut_vcm={vcm}",
            "process": proc, "temperature_c": temp, "supply_v": {"vsup": vdd},
            "params": {"cs": cs, "dut_vcm": vcm},
            # These requests name bare MOS sections. A klt bundle can keep
            # the same process name and ID while loading different sections.
            "process_sections": None, "process_section_lib_sha256": None,
        }
        expected[unit_key(corner)] = corner
    return expected


def campaign_dut(campaign: Path) -> ak.dut_mod.Dut:
    """The DUT in the graded run's deck, whatever ``sim/dut.json`` binds today."""
    path = campaign / "array.body.spice"
    try:
        found = build.embedded_dut("array", path.read_bytes().decode())
        params = {name: json.loads(value) for name, value in
                  re.findall(r"^\.param (\w+)=(\S+)$", found["params"], flags=re.M)}
    except ValueError as error:
        raise SystemExit(f"array: cannot read the DUT netlist from its deck ({error})") from error
    return ak.dut_mod.Dut(
        netlist=path, dut_id=found["id"], provenance="schematic", description="",
        params=params, netlist_bytes=found["netlist"].encode(),
        netlist_sha256=found["sha256"])


def validate_request(run: str, request: dict, bench=None) -> dict:
    """Check the request against the builder and return the required worker stamp.

    ``bench`` is the builder module of a later campaign (``array_note``). Its
    requests always pin the worker, so nothing of the original shape applies."""
    if bench is None:
        control, tran = ak.RUNS[run]
        expected = ak.request_for(run, control, tran)
    else:
        expected = bench.request_for(run)
    digest = expected["models"]["pdk_expect"]["stamp_sha256"]
    if bench is None and (request.get("options") or {}).get("require_pdk_match") is not True:
        # The original campaign predates both the explicit worker pin and
        # the R9 settling probes. Replay that exact request shape only.
        del expected["models"]["pdk_expect"]
        del expected["options"]["require_pdk_match"]
        expected["measurements"] = ak.measurement_cards(control, settling=False)
    if request != expected:
        raise SystemExit(f"{run}: request does not match the bench")

    pin = json.loads((ak.REPO / "sim" / "pdk.json").read_text())["revision"]
    return {
        "variant": expected["models"]["pdk"],
        "stamp_text": f"store:{pin}",
        "stamp_sha256": digest,
        "stamp_scheme": "store-version-sha256",
        "stamp_scope": "executed",
    }


def before_renumbering(deck: str) -> str:
    """``deck`` as built while DR-0006 was numbered 0004: two comments differ."""
    return deck.replace(
        "decision-records/0006-array-source-kickback-definitions.md",
        "decision-records/0004-array-source-kickback-definitions.md",
    ).replace("(DR-0006)", "(DR-0004)")


def provenance(campaign: Path, run: str, envelope: dict, bench=None) -> dict:
    env = envelope.get("environment", {})
    body = (campaign / f"{run}.body.spice").read_bytes()
    body_hash = hashlib.sha256(body).hexdigest()
    if body_hash != env.get("netlist_sha256"):
        raise SystemExit(f"{run}: netlist does not match the envelope")
    # The graded run's deck names the DUT, so its half-step and control decks
    # must be built from the same one.
    if bench is None:
        control, _ = ak.RUNS[run]
        expected = ak.body_for(run, control, campaign_dut(campaign))
        allowed = (expected.encode(), before_renumbering(expected).encode())
    else:
        allowed = (bench.body_for(run, campaign_dut(campaign)).encode(),)
    if body not in allowed:
        raise SystemExit(f"{run}: netlist does not match the bench and the graded DUT")

    raw_request = (campaign / f"{run}.request.json").read_bytes()
    request = json.loads(raw_request)
    required_pdk = validate_request(run, request, bench)
    if request_identity(request) != env.get("request_identity"):
        raise SystemExit(f"{run}: request identity does not match the envelope")

    remote = env.get("remote") or {}
    blocks = []
    jobs = {}
    stamps = set()
    # klt leaves null fleet entries for refused launches. A resumed job
    # can lack a launch timestamp, but must still carry its worker evidence.
    fleet = remote.get("fleet")
    if fleet is None:
        fleet = [] if remote.get("unlaunched_shards") and not remote.get("job_id") else [remote]
    for job in fleet:
        if job is None or job.get("state") in ("unlaunched", "submitted"):
            continue
        job_id = job.get("job_id")
        if not job_id or job_id in jobs:
            raise SystemExit(f"{run}: missing or duplicate worker job ID")
        worker = job.get("worker_environment") or {}
        pdk = worker.get("pdk") or {}
        for field, value in required_pdk.items():
            if pdk.get(field) != value:
                raise SystemExit(f"{run}: {job_id} worker PDK {field}={pdk.get(field)!r}, "
                                 f"expected {value!r}")
        if job.get("runner_netlist_closure") != [{"sha256": body_hash}]:
            raise SystemExit(f"{run}: {job_id} worker netlist does not match the body")
        jobs[job_id] = set(job.get("corner_ids", []))
        stamps.add(pdk["stamp_text"])
        blocks.append(job)

    remaining = requested_corners(request)
    cards = {m["name"] for m in request["measurements"]}
    for corner in envelope.get("corners", []):
        key = unit_key(corner)
        expected = remaining.pop(key, None)
        if expected is None:
            raise SystemExit(f"{run}: duplicate or unexpected corner {key}")
        if corner.get("status") != "pass":
            continue   # unit_errors withholds these, including unlaunched units
        assigned = jobs.get(corner.get("job_id"), set())
        corner_id = corner.get("corner_id")
        if not corner_id or corner_id not in assigned:
            raise SystemExit(f"{run}: {key} has no matching stamped worker job")
        for field, value in expected.items():
            if corner.get(field) != value:
                raise SystemExit(f"{run}: {key} corner ID or axes mismatch. "
                                 f"Expected {field}={value!r}, got {corner.get(field)!r}")
        assigned.remove(corner_id)  # a worker result can only be credited once
        names = [m["name"] for m in corner.get("measurements", [])]
        if len(set(names)) != len(names) or not set(names) <= cards:
            raise SystemExit(f"{run}: duplicate or unexpected measurements at {key}")
    return {
        "job_ids": list(jobs),
        "unlaunched_shards": remote.get("unlaunched_shards", 0),
        "instance_types": sorted({str(b.get("instance_type")) for b in blocks}),
        "runner_klt_versions": sorted({str(b.get("runner_klt_version")) for b in blocks}),
        "client_klt_version": blocks[0].get("client_klt_version") if blocks else None,
        "worker_pdk_stamps": sorted(stamps),
        "engine_version": env.get("engine_version"),
        "models_lib_sha256": env.get("models_lib_sha256"),
        "netlist_sha256": env.get("netlist_sha256"),
        "request_sha256": hashlib.sha256(raw_request).hexdigest(),
        "request_identity": env["request_identity"],
        "units": envelope.get("corner_count"),
        "errored": envelope.get("errored"),
    }


def evaluate(campaign: Path) -> dict:
    """Recheck a campaign in memory without overwriting its original record."""
    evidence, data, errors = {}, {}, {}
    for run in ak.RUNS:
        raw = envelope_bytes(campaign, run)
        envelope = json.loads(raw)
        evidence[run] = provenance(campaign, run, envelope)
        evidence[run]["envelope_sha256"] = hashlib.sha256(raw).hexdigest()
        data[run] = values(envelope)
        errors[run] = unit_errors(envelope)
    for key in errors["array_control"]:
        data["array_control"].pop(key, None)
    invalid = control_failures(data["array_control"])
    main = grade_run(data["array"], errors["array"], invalid)
    half = grade_run(data["array_halfstep"], errors["array_halfstep"], invalid)
    ran = [k for k in grid_keys()
           if k in data["array_halfstep"] and k not in errors["array_halfstep"]]
    steps = step_check(main, half, ran)
    withdraw(main, steps["verdict_changes"])
    dut = campaign_dut(campaign)
    result = {
        "campaign": campaign.name,
        "decision_record": "spec/decision-records/0006-array-source-kickback-definitions.md",
        "dut": {"id": dut.dut_id, "deck": dut.netlist.name,
                "netlist_sha256": dut.netlist_sha256, "params": dut.params,
                "core": compare.describe_core(dut.netlist_bytes.decode())},
        "pdk_revision": json.loads((ak.REPO / "sim" / "pdk.json").read_text())["revision"],
        "commit": subprocess.check_output(
            ["git", "-C", str(ak.REPO), "rev-parse", "HEAD"], text=True).strip(),
        "limits": {"r5_mv": ak.LIMIT_R5_MV, "r9_ff": ak.LIMIT_R9_FF,
                   "r9_settling_ff": R9_SETTLING_FF,
                   "r8_sum_uv": {f"{k:.2f}": v for k, v in ak.LIMIT_R8_UV.items()}},
        "provenance": evidence,
        "control": {key: check_control(data["array_control"][key], key)
                    for key in grid_keys(control=True) if key in data["array_control"]},
        "control_invalidates": {f"{cs:.2f}/{vcm:.3f}": sorted(rows)
                                for (cs, vcm), rows in invalid.items() if rows},
        "step_check": steps,
        "points": main,
    }
    notes = campaign / "notes.md"
    if notes.exists():
        result["notes"] = notes.read_text()
    return result


def grade(campaign: Path) -> int:
    from kltsim import array_record
    record = ak.EXPERIMENT / "records" / f"{campaign.name}.md"
    if record.exists():
        raise SystemExit(f"{record} exists; records are append-only")
    result = evaluate(campaign)
    (campaign / "results.json").write_text(json.dumps(result, indent=1) + "\n")
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(array_record.render(result))
    print(record)
    return 0
