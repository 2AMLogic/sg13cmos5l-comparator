"""Grade a reset-memory (R7) campaign: brackets, bounds and controls.

Rules: ``spec/decision-records/0008-reset-memory-definitions.md``. The pure
functions here (``decide``, ``bracket``, ``change``, ``grade_unit``) take
plain numbers, so ``sim/tests/test_reset_memory.py`` exercises them without a
simulator.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from kltsim import reset_memory as rm
from kltsim import reset_memory_evidence as evidence

UV = 1e6
HIGH_FRACTION, LOW_FRACTION = 0.9, 0.1
PIN_TOLERANCE = 0.02            # conditioning and initialising pin level
STILL_V = 1e-9 + 1e-15          # a held source may move by this much
PIN_CM_V = 1e-3                 # pin mean at S1/S2, each pin at t0
RAIL_TOL_V = 10e-6              # S1/S2 trim settling and upper-rail print precision (DR-0008)
RESOLUTION_UV = rm.MAX_WIDTH_UV
MEAS_DIGITS = 1e-5              # relative resolution of a printed .meas value
SINK_TOL = 1e-6                 # disturbance gate, fraction of its full level
CLOCK_NS = 0.002                # measured clock times from their nominal values


def finite(value) -> bool:
    return type(value) in (float, int) and math.isfinite(value)


def at_rails(arm: dict, stage: str, vdd: float, high: bool, *, outputs_only=False) -> bool:
    """The same polarity table applies at all three captures and during hold."""
    up, down = ("do",), ("dob",)
    if not outputs_only:
        up, down = ("do", "lp"), ("dob", "ln")
    if not high:
        up, down = down, up
    return (all(arm[f"{node}_{stage}"] >= HIGH_FRACTION * vdd for node in up)
            and all(arm[f"{node}_{stage}"] <= LOW_FRACTION * vdd for node in down))


def decide(arm: dict, vdd: float) -> str:
    """After qualification, classify finite readings at capture and hold."""
    for high, decision in ((True, "high"), (False, "low")):
        if (at_rails(arm, "cap", vdd, high)
                and at_rails(arm, "hold", vdd, high, outputs_only=True)):
            return decision
    return "unresolved"


def bracket(probes: list[tuple[float, str]], max_width: float | None = rm.MAX_WIDTH_UV) -> dict:
    """Highest level that decides low and lowest that decides high.

    ``probes`` holds (measured pin differential, decision). The bracket is
    valid only for one low-to-high transition: every low below every high,
    every unresolved probe strictly between them, and a width within
    ``max_width``. ``max_width`` of ``None`` leaves the width open, for a
    history whose interval only has to bound a shift. Otherwise ``reason``
    says why there is none.
    """
    lows = [v for v, d in probes if d == "low"]
    highs = [v for v, d in probes if d == "high"]
    out = {"low": max(lows) if lows else None, "high": min(highs) if highs else None,
           "valid": False, "reason": None,
           "unresolved": sorted(v for v, d in probes if d == "unresolved")}
    if not lows or not highs:
        out["reason"] = "no probe decided " + ("low" if not lows else "high")
        return out
    a, b = out["low"], out["high"]
    if a >= b:
        out["reason"] = "transitions repeat: a low probe lies at or above a high one"
        return out
    if any(not a < v < b for v in out["unresolved"]):
        out["reason"] = "an unresolved probe lies outside the bracket"
        return out
    if max_width is not None and b - a > max_width:
        out["reason"] = f"bracket {b - a:.3g} uV wider than {max_width:g} uV"
        return out
    out["valid"] = True
    return out


def change(reference: tuple[float, float], after: tuple[float, float]) -> dict:
    """Signed interval and magnitude bounds of a threshold change (spec R7)."""
    (a, b), (c, d) = reference, after
    return {"signed": [c - b, d - a], "L": max(0.0, c - b, a - d), "U": max(d - a, b - c)}


def printed_step(value: float) -> float:
    """One unit of the sixth significant digit of a printed ``.meas`` value."""
    return 0.0 if value == 0 else 10.0 ** (math.floor(math.log10(abs(value))) - 5)


def pins_agree(vp: float, vn: float, diff: float) -> bool:
    """Allow one last printed digit in each of the three simultaneous readings."""
    return abs(vp - vn - diff) <= sum(printed_step(v) for v in (vp, vn, diff))


def moved(high: float, low: float) -> bool:
    """Whether a held level moved, as far as its two printed extremes can show.

    A ``.meas`` value carries six digits, so two readings of one level can differ
    by one unit of the last digit. Movement below that step is not visible here.
    """
    return high - low > STILL_V + 1.5 * max(printed_step(high), printed_step(low))


def level_stage(history: str) -> str:
    """When a probe's input level is read.

    ``t0``, except in the disturbed history. Releasing its sink drives current
    through ``R_s`` and moves the pins by mV at ``t0`` itself. That level is read
    after the trim stops and before the sink starts, so the pin transient cannot
    pass for a threshold shift.
    """
    return "still" if rm.HISTORIES[history]["idis"] else "t0"


def arm_checks(arm: dict, history: str, vdd: float, vfo: float, vcm: float) -> list[str]:
    """Why a probe does not qualify. Empty when it does."""
    cfg, bad = rm.HISTORIES[history], []

    required = ["d_t0", "vp_t0", "vn_t0", "lp_t0", "ln_t0", "do_t0", "dob_t0",
                "lp_s1", "ln_s1", "do_s1", "dob_s1", "d_s1", "vp_s1", "vn_s1",
                "lp_cap", "ln_cap", "do_cap", "dob_cap", "do_hold", "dob_hold",
                "cal_max", "sp_max", "sp_min", "sn_max", "sn_min"]
    if cfg["s2"]:
        required += ["lp_pre_s2", "ln_pre_s2", "do_pre_s2", "dob_pre_s2",
                     "d_s2", "vp_s2", "vn_s2", "lp_s2", "ln_s2", "do_s2", "dob_s2", "cal_s2_max",
                     "sp_s2_max", "sp_s2_min", "sn_s2_max", "sn_s2_min"]
    if cfg["idis"]:
        required += ["sink_reset", "sink_s3", "vp_still", "vn_still", "d_still",
                     "np_on", "nn_on", "np_t0", "nn_t0"]
    missing = [f"{name} missing or non-finite" for name in required if not finite(arm.get(name))]
    if missing:
        return missing
    for stage, sign, label in (("s1", -1, "initialising"), ("s2", cfg["s2"], "preceding")):
        if not sign:
            continue  # no S2 rise in a reference history
        vp, vn, diff = (arm[f"{node}_{stage}"] for node in ("vp", "vn", "d"))
        if abs(diff - sign * vfo) > PIN_TOLERANCE * vfo:
            bad.append(f"{label} pin level outside 2 % of the signed full overdrive")
        if not pins_agree(vp, vn, diff):
            bad.append(f"{stage.upper()} pin readings disagree with the differential")
        if abs((vp + vn) / 2 - vcm) > PIN_CM_V + 1e-15:
            bad.append(f"{stage.upper()} pin common mode more than 1 mV from target")
        if min(vp, vn) < -RAIL_TOL_V or max(vp, vn) > vdd + RAIL_TOL_V:
            bad.append(f"{stage.upper()} pin outside the supply rails")
    if not at_rails(arm, "s1", vdd, False):
        bad.append("initialising decision did not leave dout low with matching latch nodes")
    if not at_rails(arm, "t0", vdd, cfg["s2"] > 0, outputs_only=True):
        bad.append("outputs did not hold the preceding decision before the probed strobe")
    if arm["cal_max"] != 0:
        bad.append("trim on during the probed strobe")
    if moved(arm["sp_max"], arm["sp_min"]) or moved(arm["sn_max"], arm["sn_min"]):
        bad.append("a source moved during the probed strobe")
    vp, vn, diff = (arm[f"{node}_{level_stage(history)}"] for node in ("vp", "vn", "d"))
    if max(abs(vp - vcm), abs(vn - vcm)) > PIN_CM_V:
        bad.append("a pin is more than 1 mV from the common mode at "
                   + ("t0" if level_stage(history) == "t0" else "t0 - 1 ns"))
    if not pins_agree(vp, vn, diff):
        bad.append("S3 pin readings disagree with the differential")
    if min(arm["lp_t0"], arm["ln_t0"]) < HIGH_FRACTION * vdd:
        bad.append("latch nodes not reset at t0")
    if cfg["s2"]:
        if min(arm["lp_pre_s2"], arm["ln_pre_s2"]) < HIGH_FRACTION * vdd:
            bad.append("latch nodes not reset before S2")
        if not at_rails(arm, "pre_s2", vdd, False, outputs_only=True):
            bad.append("outputs did not hold the initialising decision before S2")
        if not at_rails(arm, "s2", vdd, cfg["s2"] > 0):
            bad.append("preceding decision missing or of the wrong sign")
        if arm["cal_s2_max"] != 0:
            bad.append("trim on during the preceding strobe")
        if (moved(arm["sp_s2_max"], arm["sp_s2_min"])
                or moved(arm["sn_s2_max"], arm["sn_s2_min"])):
            bad.append("a source moved during the preceding strobe")
    if cfg["idis"]:
        if abs(arm["sink_reset"] - 1) > SINK_TOL:
            bad.append("disturbance not fully on during reset")
        if abs(arm["sink_s3"]) > SINK_TOL:
            bad.append("disturbance still on during the probed strobe")
        for stage, when in (("on", "during reset"), ("t0", "at t0")):
            np, nn = arm[f"np_{stage}"], arm[f"nn_{stage}"]
            if nn - np <= printed_step(np) + printed_step(nn):
                bad.append(f"disturbance left no readable imbalance {when}")
    return bad


def grade_history(values: dict, history: str, vdd: float, vfo: float, vcm: float) -> dict:
    probes, failed = [], []
    for spec in rm.arms(history):
        n = spec["name"]
        arm = {k[len(n) + 1:]: v for k, v in values.items() if k.startswith(n + "_")}
        bad = arm_checks(arm, history, vdd, vfo, vcm)
        decision = decide(arm, vdd) if not bad else "unqualified"
        level = arm.get(f"d_{level_stage(history)}")
        probes.append({"arm": n, "level_uv": None if level is None else level * UV,
                       "programmed_uv": None if arm.get("prog") is None else arm["prog"] * UV,
                       "decision": decision, "failed": bad,
                       "resolve_ns": None if arm.get("tres") is None else arm["tres"] * 1e9,
                       "dout_before": None if arm.get("do_t0") is None
                       else ("high" if arm["do_t0"] > 0.5 * vdd else "low")})
        failed += [f"{n}: {m}" for m in bad]
    est = values.get(f"{history}_est")
    out = {"probes": probes, "estimate_uv": None if est is None else est * UV}
    failed += clock_checks(values, history, vdd)
    if rm.HISTORIES[history]["idis"]:
        for key, stage in (("imbalance_reset_mv", "on"), ("imbalance_mv", "t0")):
            nodes = [(values.get(f"{p['arm']}_np_{stage}"), values.get(f"{p['arm']}_nn_{stage}"))
                     for p in probes]
            out[key] = [None if None in n else (n[0] - n[1]) * 1e3 for n in nodes]
    span = (values.get(f"{history}_est_max"), values.get(f"{history}_est_min"))
    if None in span or moved(span[0], span[1]):
        failed.append("the estimate moved while bracket probes were programmed from it")
    if failed:
        out.update({"low": None, "high": None, "valid": False, "unresolved": [],
                    "reason": "; ".join(failed)})
        return out
    # Both runs use "ref" for the nominal reference. Only graded histories
    # need a narrow bracket. All histories still need a single transition.
    limit = rm.MAX_WIDTH_UV if history in ("ref", "neg", "pos") else None
    out.update(bracket([(p["level_uv"], p["decision"]) for p in probes], limit))
    if out["low"] is not None and out["high"] is not None:
        out["width_uv"] = out["high"] - out["low"]
        out["wide"] = out["width_uv"] > rm.MAX_WIDTH_UV
    return out


def pair(ref: dict, after: dict) -> dict | None:
    if not (ref["valid"] and after["valid"]):
        return None
    return change((ref["low"], ref["high"]), (after["low"], after["high"]))


def clock_checks(values: dict, history: str, vdd: float) -> list[str]:
    """The clock of both schedules of a history, as measured in the run."""
    cfg, bad = rm.HISTORIES[history], []
    spacing = rm.PERIOD * (1 + cfg["long"]) if cfg["s2"] else rm.PERIOD * (2 + cfg["long"])
    for group in (0, 1):
        tag = f"{history}{group}"
        got = {k: values.get(f"ck{tag}_{k}") for k in
               ("max", "min", "rise", "fall", "high", "space", "low")}
        if None in got.values():
            bad.append(f"clock {tag}: a measurement is missing")
            continue
        want = {"rise": 0.8 * rm.EDGE, "fall": 0.8 * rm.EDGE, "high": rm.HIGH,
                "space": spacing, "low": spacing - rm.HIGH}
        if abs(got["max"] - vdd) > 1e-6 or abs(got["min"]) > 1e-6:
            bad.append(f"clock {tag}: does not swing from 0 to the supply")
        for name, ns in want.items():
            if abs(got[name] * 1e9 - ns) > CLOCK_NS:
                bad.append(f"clock {tag}: {name} is {got[name] * 1e9:.4f} ns, not {ns:g}")
    return bad


def grade_unit(memory: dict | None, long: dict | None) -> dict:
    """R7 bounds at one unit from its graded histories, or why there are none.

    The nominal run decides the value: its three brackets and the disturbance
    control. The long run repeats the nominal reference as a fixture check.
    Its three delayed histories are diagnostics. An unavailable diagnostic
    goes under ``notes`` and leaves the nominal measurement intact.
    """
    out = {"memory": memory, "long": long, "L_uv": None, "U_uv": None,
           "withheld": [], "notes": []}
    controls = out["controls"] = {}
    if memory is None:
        out["withheld"].append("memory run missing")
    else:
        for h in rm.RUNS["memory"]:
            if not memory[h]["valid"]:
                out["withheld"].append(f"{h}: {memory[h]['reason']}")
        out["neg"] = pair(memory["ref"], memory["neg"])
        out["pos"] = pair(memory["ref"], memory["pos"])
        # T(+) - T(-), reported beside R7 and left out of it (the consumer's reading)
        out["spread"] = pair(memory["neg"], memory["pos"])
        nominal, disturbed = out["pos"], pair(memory["ref"], memory["dis"])
        controls["disturbed"] = disturbed
        out["disturbed_wide"] = bool(memory["dis"].get("wide"))
        if nominal and disturbed:
            controls["disturbed_excess_uv"] = disturbed["L"] - nominal["U"]
            if not (disturbed["L"] > 0 and controls["disturbed_excess_uv"] > RESOLUTION_UV):
                out["withheld"].append(
                    "disturbance control: the imbalance left by reset did not move the threshold "
                    f"by more than the undisturbed change plus {RESOLUTION_UV:g} uV")
    if long is None:
        out["withheld"].append("long run missing")
    else:
        for h in rm.RUNS["long"]:
            if not long[h]["valid"]:
                where = out["withheld"] if h == "ref" else out["notes"]
                where.append(f"long run, {h}: {long[h]['reason']}")
        for key, h in (("long_neg", "lneg"), ("long_pos", "lpos")):
            controls[key] = pair(long["lref"], long[h])
        if memory is not None:
            controls["repeat"] = pair(memory["ref"], long["ref"])
            if controls["repeat"] and controls["repeat"]["L"] > 0:
                out["withheld"].append(
                    "repeat check: the reference brackets of the two runs are "
                    f"{controls['repeat']['L']:.3g} uV apart")
            differences = {}
            for sign, key in (("neg", "long_neg"), ("pos", "long_pos")):
                if out.get(sign) and controls.get(key):
                    n, g = out[sign]["signed"], controls[key]["signed"]
                    differences[sign] = [n[0] - g[1], n[1] - g[0]]
            # Preserve the schema key for nominal minus delayed signed shifts.
            out["long_removed"] = differences
    if not out["withheld"]:
        out["L_uv"] = max(out["neg"]["L"], out["pos"]["L"])
        out["U_uv"] = max(out["neg"]["U"], out["pos"]["U"])
    return out


# ---- envelopes --------------------------------------------------------------

def load_envelope(campaign: Path, run: str) -> tuple[dict | None, str | None]:
    """Parse and hash one snapshot. The digest covers the bytes as stored."""
    candidates = (campaign / f"{run}.envelope.json", campaign / f"{run}.envelope.json.gz")
    paths = [path for path in candidates if path.exists()]
    if len(paths) > 1:
        raise SystemExit(f"{run}: keep only one envelope, full or reduced")
    if not paths:
        return None, None
    path = paths[0]
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw), digest


def reduce_envelope(source: Path, target: Path) -> str:
    """Write the part of a ``klt sim`` report that grading reads, gzip-compressed.

    Kept: the counts, ``environment``, ``provenance`` and, for every corner, its
    identity, status, exit code, diagnostics, job id and each measurement's name,
    status and value. Dropped: the ``coverage`` section, the top-level measurement
    summary and the per-measurement limit fields, none of which holds a number
    that is not also in a kept field. Returns the SHA-256 of the full report.
    """
    raw = source.read_bytes()
    full = json.loads(raw)
    keep = {k: v for k, v in full.items() if k not in ("coverage", "measurements", "corners")}
    keep["corners"] = [
        {**{k: v for k, v in corner.items() if k not in ("measurements", "artifacts")},
         "measurements": [{k: m[k] for k in ("name", "value", "status") if k in m}
                          for m in corner.get("measurements") or []]}
        for corner in full.get("corners") or []]
    digest = hashlib.sha256(raw).hexdigest()
    keep["reduced_from"] = {"sha256": digest, "bytes": len(raw),
                            "dropped": ["coverage", "measurements",
                                        "corners[].artifacts",
                                        "corners[].measurements[] fields other than name, status and value"]}
    # Stage the complete gzip beside its destination. Only the rename needs
    # the campaign lock, so independent reports can be compressed in parallel.
    with TemporaryDirectory(dir=target.parent) as directory:
        staged = Path(directory) / target.name
        with staged.open("wb") as raw_out, gzip.GzipFile(
                filename="", fileobj=raw_out, mode="wb", compresslevel=9, mtime=0) as handle:
            handle.write(json.dumps(keep, separators=(",", ":")).encode())
        with rm.ungraded_campaign(target.parent):
            staged.replace(target)
    return digest


def unit_key(process: str, vdd: float, temp: float, cs_pf: float, vcm: float) -> str:
    return f"{process}/{temp:g}/{vdd:.2f}/{cs_pf:.2f}/{vcm:.3f}"


def units() -> list[tuple]:
    return [(p, v, tc, c, m) for p in rm.PROCESSES for v in rm.SUPPLIES
            for tc in rm.TEMPERATURES for c, m in rm.CASES]


def corner_values(envelope: dict) -> dict[str, dict]:
    """Keep failures alongside measurements, including errors without a code."""
    out = {}
    for corner in envelope.get("corners", []):
        params = corner.get("params") or {}
        supply = corner.get("supply_v") or {}
        if "cs" not in params or "vsup" not in supply:
            continue
        key = unit_key(corner["process"].removeprefix("mos_"), supply["vsup"],
                       corner["temperature_c"], params["cs"] * 1e12, params["dut_vcm"])
        codes = [d.get("code") or "error diagnostic" for d in corner.get("diagnostics") or []
                 if d.get("severity") == "error"]
        if corner.get("engine_killed_by_signal"):
            codes.append("engine killed by signal")
        values = {}
        for m in corner.get("measurements") or []:
            name = m.get("name")
            if not name or name in values:
                codes.append("missing or duplicate measurement name")
                continue
            status = m.get("status", "pass")
            if status != "pass" and not (status == "not_reached" and m.get("value") is None):
                codes.append(f"{name} status {status}")
            values[name] = m.get("value")
        out[key] = {"status": corner.get("status"), "values": values,
                    "exit": corner.get("engine_exit_code"), "codes": codes}
    return out


@lru_cache(None)
def measurement_schema(run: str) -> dict[str, bool]:
    """Which cards permit a null reading when a timing crossing is unreached."""
    return {card["name"]: card.get("on_unreached") == "null"
            for card in rm.measurement_cards(rm.RUNS[run])}


def grade_run(run: str, corner: dict | None, unit: tuple) -> tuple[dict | None, str | None]:
    """Graded histories of one run at one unit, or the reason it has none."""
    if corner is None:
        return None, "absent from the envelope"
    v = corner["values"]
    _, vdd, temp, cs_pf, vcm = unit
    if corner.get("status") != "pass" or corner.get("exit") != 0 or corner.get("codes"):
        why = ", ".join(corner.get("codes") or []) or (
            f"status {corner.get('status')}, exit {corner.get('exit')}")
        return None, f"no simulation result ({why})"
    invalid = [name for name, nullable in measurement_schema(run).items()
               if name not in v or not (finite(v[name]) or (nullable and v[name] is None))]
    if invalid:
        return None, "missing or non-finite measurements: " + ", ".join(invalid)
    applied = (abs(v["vdd_meas"] - vdd) < 1e-6 and abs(v["temp_meas"] - temp) < 1e-3
               and abs(v["vcm_meas"] - vcm) < 1e-6 and abs(v["cs_pf"] - cs_pf) < 1e-4)
    if not applied:
        return None, "corner not applied as requested"
    vfo = rm.full_overdrive(vdd, vcm)
    if abs(v["vfo"] - vfo) > MEAS_DIGITS * vfo:      # .meas prints six digits
        return None, "full overdrive differs from the formula"
    return {h: grade_history(v, h, vdd, vfo, vcm) for h in rm.RUNS[run]}, None


def evaluate(campaign: Path, envelopes: dict) -> dict:
    """Validate inputs and grade in memory. Missing units stay on the grid."""
    if envelopes["memory"] is None:
        raise SystemExit(f"{campaign}: memory envelope missing")
    jobs = {run: evidence.validate(campaign, run, env) if env is not None else []
            for run, env in envelopes.items()}
    data = {run: corner_values(env) if env else {} for run, env in envelopes.items()}
    results = {}
    for unit in units():
        key = unit_key(*unit)
        graded, missing = {}, []
        for run in rm.RUNS:
            graded[run], why = grade_run(run, data[run].get(key), unit)
            if why:
                missing.append(f"{run}: {why}")
        entry = grade_unit(graded["memory"], graded["long"])
        entry["withheld"] = missing + [w for w in entry["withheld"] if not w.endswith("run missing")]
        entry.update(zip(("process", "vdd", "temp_c", "cs_pf", "vcm"), unit))
        entry["vfo"] = rm.full_overdrive(unit[1], unit[4])
        results[key] = entry
    return {
        "schema": 2,
        "worker_jobs": jobs,
        "campaign": campaign.name,
        "max_width_uv": rm.MAX_WIDTH_UV,
        "resolution_uv": RESOLUTION_UV,
        "units": results,
    }


def publish(results: Path, data: str, record: Path, markdown: str) -> None:
    """Link complete files without replacing a concurrent grader's output."""
    record.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=results.parent) as a, TemporaryDirectory(dir=record.parent) as b:
        first, second = Path(a) / results.name, Path(b) / record.name
        first.write_text(data)
        second.write_text(markdown)
        os.link(first, results)
        try:
            os.link(second, record)
        except BaseException:
            # A competing record can appear after the initial check.
            if results.exists() and first.samefile(results):
                results.unlink()
            raise


def grade(campaign: Path) -> int:
    from kltsim import reset_memory_record

    results = campaign / "results.json"
    record = rm.EXPERIMENT / "records" / f"{campaign.name}.md"
    with rm.ungraded_campaign(campaign):
        if record.exists() or record.is_symlink():
            raise SystemExit(f"{record} exists. Grade a new campaign.")
        envelopes, digests = {}, {}
        for run in rm.RUNS:
            envelopes[run], digests[run] = load_envelope(campaign, run)
        out = evaluate(campaign, envelopes)
        out["envelope_sha256"] = digests
        markdown = reset_memory_record.render(campaign, envelopes, out)
        try:
            publish(results, json.dumps(out, indent=1, allow_nan=False) + "\n", record, markdown)
        except FileExistsError as exc:
            raise SystemExit(f"Grade refused, destination already exists ({exc})") from exc
    print(record)
    return 0
