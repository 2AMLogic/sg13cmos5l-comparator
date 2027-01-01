"""Grade the array-source kickback campaign (``array_kickback.py grade``).

Everything here works on the ``{measurement name: value}`` map of one unit, so
the rules can be tested without a simulator. The rules are those of
``spec/decision-records/0004-array-source-kickback-definitions.md``.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
from pathlib import Path

from kltsim import array_kickback as ak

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
    return {unit_key(c): {m["name"]: m.get("value") for m in c["measurements"]}
            for c in envelope.get("corners", [])}


def have(m: dict, *names: str) -> bool:
    return all(m.get(n) is not None for n in names)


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
    if m.get("vfs") is None or abs(m["vfs"] - ak.full_overdrive(vdd, vcm)) > 1e-5:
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
        missing = [n for n in names if m.get(n) is None]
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
    if hi is None or lo is None:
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


def r9(m: dict) -> dict:
    names = [f"c_{q}{pin}_{k}" for q in "vq" for pin in "pn" for k in range(len(ak.T_R9))]
    out: dict = {"unqualified": []}
    if not have(m, *names, "c_dout_end"):
        out["unqualified"].append("no value")
        out.update(graded_ff=None, drift_bound_ff=None, verdict="no verdict")
        return out
    if m["c_dout_end"] < 0.9:
        out["unqualified"].append("the R9 arm did not decide at S3")
    worst, bound = 0.0, 0.0
    for pin in "pn":
        v = [m[f"c_v{pin}_{k}"] for k in range(8)]
        q_in = [-m[f"c_q{pin}_{k}"] * 1e3 for k in range(8)]   # fC into the pin

        def cap(i: int) -> float:
            return (q_in[i + 1] - q_in[i]) / (v[i + 1] - v[i])

        # intervals: 0 none, 1 and 2 antiphase, 3 n alone, 4 and 5 common, 6 none
        span = abs(v[2] - v[1])
        drift = max(abs(q_in[1] - q_in[0]), abs(q_in[7] - q_in[6]))
        out[pin] = {
            "antiphase_ff": (cap(1) + cap(2)) / 2,
            "common_ff": (cap(4) + cap(5)) / 2,
            "antiphase_dq_fc": [q_in[2] - q_in[1], q_in[3] - q_in[2]],
            "antiphase_dv_mv": [(v[2] - v[1]) * 1e3, (v[3] - v[2]) * 1e3],
            "common_dq_fc": [q_in[5] - q_in[4], q_in[6] - q_in[5]],
            "common_dv_mv": [(v[5] - v[4]) * 1e3, (v[6] - v[5]) * 1e3],
            "span_v": [min(v), max(v)],
            "drift_fc_per_ns": [q_in[1] - q_in[0], q_in[7] - q_in[6]],
        }
        worst = max(worst, out[pin]["antiphase_ff"], out[pin]["common_ff"])
        bound = max(bound, drift / span)
    out["graded_ff"], out["drift_bound_ff"] = worst, bound
    if out["unqualified"]:
        out["verdict"] = "no verdict"
    elif worst + bound <= ak.LIMIT_R9_FF:
        out["verdict"] = "pass"
    elif worst - bound > ak.LIMIT_R9_FF:
        out["verdict"] = "miss"
    else:
        out["verdict"] = "no verdict"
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


#: which row each control quantity vouches for
def control_row(name: str) -> str:
    return "R6" if name.startswith("r6") else "R5"


def check_control(m: dict, key: str) -> list[dict]:
    """One line per control check of a unit: row, what, expected, measured, ok."""
    _, _, _, cs_pf, _ = split_key(key)
    lines = []
    for reason in applied(m, key):
        lines.append({"row": "all", "what": "corner applied", "expected": None,
                      "measured": reason, "ok": False})
    for name, exp in control_expected(cs_pf).items():
        got = m.get(name)
        ok = got is not None and abs(got - exp) <= ak.CTL_TOLERANCE * abs(exp)
        lines.append({"row": control_row(name), "what": name, "expected": exp,
                      "measured": got, "ok": ok})
    for arm in ("a", "b", "ns", "nb", "wb"):
        bad = qualify(m, arm, control=True)
        lines.append({"row": "R5" if arm in ak.R5_ARMS else "R6",
                      "what": f"{arm} qualifies", "expected": "qualified",
                      "measured": "; ".join(bad) or "qualified", "ok": not bad})
    bad = qualify(m, "ws", control=True)
    refused = len(bad) == 1 and "pin differential off" in bad[0]
    lines.append({"row": "R6", "what": "ws is flagged for its pin differential only",
                  "expected": "flagged", "measured": "; ".join(bad) or "not flagged",
                  "ok": refused})
    cap = r9(m)
    for pin, exp in (("p", ak.CTL_CKP), ("n", ak.CTL_CKN)):
        for move in ("antiphase_ff", "common_ff"):
            got = cap.get(pin, {}).get(move)
            ok = got is not None and abs(got - exp * 1e15) <= ak.CTL_TOLERANCE * exp * 1e15
            lines.append({"row": "R9", "what": f"c {pin} {move}", "expected": exp * 1e15,
                          "measured": got, "ok": ok})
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
                   "verdict": "no verdict"},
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
        if c.get("status") in ("error", "inconclusive"):
            codes = [d.get("code", "?") for d in c.get("diagnostics", [])
                     if d.get("severity") != "info"]
            out[unit_key(c)] = ", ".join(codes) or c["status"]
    return out


def envelope_bytes(campaign: Path, run: str) -> bytes:
    """The envelope as ``klt sim`` wrote it. A 270-unit envelope is about
    28 MB of JSON, so campaigns keep them gzipped; hashes are of the JSON."""
    packed = campaign / f"{run}.envelope.json.gz"
    if packed.exists():
        return gzip.decompress(packed.read_bytes())
    return (campaign / f"{run}.envelope.json").read_bytes()


def provenance(campaign: Path, run: str, envelope: dict) -> dict:
    env = envelope.get("environment", {})
    remote = env.get("remote") or {}
    blocks = [b for b in (remote.get("fleet") or [remote]) if b]
    pin = json.loads((ak.REPO / "sim" / "pdk.json").read_text())["revision"]
    # A shard that never launched has no worker, so it carries no stamp; its
    # units are reported as not run. Any worker that did run must be on the pin.
    ran = [b for b in blocks if b.get("worker_environment")]
    stamps = sorted({(b["worker_environment"].get("pdk") or {}).get("stamp_text") or "none"
                     for b in ran})
    if ran and stamps != [f"store:{pin}"]:
        raise SystemExit(f"{run}: worker PDK stamp {stamps} is not the pinned revision {pin}")
    blocks = ran
    return {
        "job_ids": [b.get("job_id") for b in blocks],
        "unlaunched_shards": remote.get("unlaunched_shards", 0),
        "instance_types": sorted({str(b.get("instance_type")) for b in blocks}),
        "runner_klt_versions": sorted({str(b.get("runner_klt_version")) for b in blocks}),
        "client_klt_version": blocks[0].get("client_klt_version") if blocks else None,
        "worker_pdk_stamps": stamps,
        "engine_version": env.get("engine_version"),
        "models_lib_sha256": env.get("models_lib_sha256"),
        "netlist_sha256": env.get("netlist_sha256"),
        "request_sha256": hashlib.sha256(
            (campaign / f"{run}.request.json").read_bytes()).hexdigest(),
        "envelope_sha256": hashlib.sha256(envelope_bytes(campaign, run)).hexdigest(),
        "units": envelope.get("corner_count"),
        "errored": envelope.get("errored"),
    }


def grade(campaign: Path) -> int:
    from kltsim import array_record
    record = ak.EXPERIMENT / "records" / f"{campaign.name}.md"
    if record.exists():
        raise SystemExit(f"{record} exists; records are append-only")
    env = {run: json.loads(envelope_bytes(campaign, run)) for run in ak.RUNS}
    data = {run: values(env[run]) for run in ak.RUNS}
    errors = {run: unit_errors(env[run]) for run in ak.RUNS}
    for key in errors["array_control"]:
        data["array_control"].pop(key, None)
    invalid = control_failures(data["array_control"])
    main = grade_run(data["array"], errors["array"], invalid)
    half = grade_run(data["array_halfstep"], errors["array_halfstep"], invalid)
    ran = [k for k in grid_keys()
           if k in data["array_halfstep"] and k not in errors["array_halfstep"]]
    steps = step_check(main, half, ran)
    withdraw(main, steps["verdict_changes"])
    dut = ak.dut_mod.load()
    result = {
        "campaign": campaign.name,
        "decision_record": "spec/decision-records/0004-array-source-kickback-definitions.md",
        "dut": {"id": dut.dut_id, "netlist": "design/comparator.spice",
                "netlist_sha256": dut.netlist_sha256, "params": dut.params},
        "pdk_revision": json.loads((ak.REPO / "sim" / "pdk.json").read_text())["revision"],
        "commit": subprocess.check_output(
            ["git", "-C", str(ak.REPO), "rev-parse", "HEAD"], text=True).strip(),
        "limits": {"r5_mv": ak.LIMIT_R5_MV, "r9_ff": ak.LIMIT_R9_FF,
                   "r8_sum_uv": {f"{k:.2f}": v for k, v in ak.LIMIT_R8_UV.items()}},
        "provenance": {run: provenance(campaign, run, env[run]) for run in ak.RUNS},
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
    (campaign / "results.json").write_text(json.dumps(result, indent=1) + "\n")
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(array_record.render(result))
    print(record)
    return 0
