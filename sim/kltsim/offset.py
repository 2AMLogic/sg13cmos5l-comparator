#!/usr/bin/env python3
"""Whole-latch offset Monte Carlo on ``klt sim`` (spec/target-spec.md row 4).

    python3 sim/kltsim/offset.py build  <campaign-dir> main controls
    python3 sim/kltsim/offset.py build  <campaign-dir> cm --points <id> ...
    python3 sim/kltsim/offset.py reduce <campaign-dir> [--tables <file.md>]
    python3 sim/kltsim/offset.py decks  <campaign-dir>

``build`` writes ``<part>.body.spice`` and ``<part>.request.json``. ``reduce``
reads ``<part>.envelope.json`` (or ``.json.gz``) and writes ``samples.csv``,
``summary.json`` and, with ``--tables``, the generated tables of the record.
``decks`` reads the per-draw decks the fleet returned (``artifacts/<part>/``)
and writes ``decks.json``: which model section, body, temperature and seed
each draw ran with. How the parts are submitted, and every rule applied here,
is in
``sim/comparator-offset-transient-mc/README.md``.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "sim"))

from harness import dut as dut_mod  # noqa: E402

CORNERS = ("tt", "ff", "ss", "fs", "sf")
SUPPLIES = (1.08, 1.2, 1.32)
TEMPERATURES = (-40, 27, 125)
SEED = 20260916
DRAWS = 200
CONTROL_DRAWS = 20
SPAN_UV = 30_000
STEP_UV = 500
#: Smallest step this bench is declared for (README, "Declared resolution").
RESOLUTION_UV = 500
SERIES_UV = 500
LIMITS_MV = {"target": 15.0, "stretch": 8.0}
NOMINAL = ("tt", 27, 1.2)
PERIOD_NS, READ_NS, RAMP_NS = 30.0, 27.0, 0.2
CHUNK = 16
#: How far a count read back from ngspice may sit from an integer.
COUNT_TOL = 0.02
RAIL_TOL = 0.05
SERIES_TOL_MV = 0.01
LAUNCH_TIMEOUT_S = 2400
MOS_MODELS = ("sg13_lv_nmos", "sg13_lv_pmos", "sg13_hv_nmos", "sg13_hv_pmos")


# ---- staircase and deck -------------------------------------------------

def levels_uv(span_uv: int, step_uv: int) -> list[int]:
    """Staircase levels in microvolts, lowest first."""
    if step_uv <= 0 or (2 * span_uv) % step_uv:
        raise ValueError(f"step {step_uv} uV does not divide the span {2 * span_uv} uV")
    return list(range(-span_uv, span_uv + 1, step_uv))


def _chunks(terms: list[str], prefix: str) -> tuple[list[str], list[str]]:
    cards, names = [], []
    for j in range(0, len(terms), CHUNK):
        name = f"{prefix}{j // CHUNK}"
        cards.append(f".meas tran {name} param='{'+'.join(terms[j:j + CHUNK])}'")
        names.append(name)
    return cards, names


def circuit(span_uv: int, step_uv: int, vcm_delta_uv: int = 0, series_uv: int = 0) -> tuple[str, dict]:
    """The bench circuit and the chunk names the request sums."""
    lv = levels_uv(span_uv, step_uv)
    pwl = []
    for k, uv in enumerate(lv):
        start = k * PERIOD_NS
        pwl.append(f"+ {start:.4f}n {uv}u {start + PERIOD_NS - RAMP_NS:.4f}n {uv}u")
    pwl.append(f"+ {len(lv) * PERIOD_NS:.4f}n {lv[-1]}u")
    reads = [f".meas tran d{k} find v(doutn) at={k * PERIOD_NS + READ_NS:.4f}n"
             for k in range(len(lv))]
    hs, hs_names = _chunks([f"d{k}" for k in range(len(lv))], "hs")
    ts, ts_names = _chunks([f"abs(d{k + 1}-d{k})" for k in range(len(lv) - 1)], "ts")
    rs, rs_names = _chunks([f"d{k}*(1-d{k})" for k in range(len(lv))], "rs")
    text = (HERE / "benches" / "offset_mc.circuit.spice").read_text()
    for key, value in {
        "@VCM_DELTA@": f"{vcm_delta_uv}u",
        "@V_SERIES@": f"{series_uv}u",
        "@STAIRCASE@": "\n".join(pwl),
        "@LEVEL_READS@": "\n".join(reads),
        "@LEVEL_SUMS@": "\n".join(hs + ts + rs),
    }.items():
        if text.count(key) != 1:
            raise SystemExit(f"template field {key} must appear once")
        text = text.replace(key, value)
    return text, {"hs": hs_names, "ts": ts_names, "rs": rs_names, "levels": len(lv)}


def mos_cards(text: str) -> list[tuple[str, str, str | None]]:
    """(instance, model, mm_ok value or None) for every transistor card."""
    out = []
    for raw in text.splitlines():
        tokens = raw.split()
        if not tokens or tokens[0][0] in "*.+":
            continue
        first = tokens[0][0].lower()
        model = next((t for t in tokens[1:] if t.lower() in MOS_MODELS), None)
        if first in "mn":
            out.append((tokens[0], "bare-device", None))
        elif first == "x" and model:
            value = next((t.split("=", 1)[1] for t in tokens if t.lower().startswith("mm_ok=")), None)
            out.append((tokens[0], model, value))
    return out


def check_mm_ok(text: str, expect: int) -> int:
    """Refuse a body with any transistor card whose mm_ok is not ``expect``."""
    cards = mos_cards(text)
    wrong = [f"{name} ({model}, mm_ok={value})" for name, model, value in cards
             if value != str(expect)]
    if not cards or wrong:
        raise SystemExit(f"mm_ok={expect} check failed: {wrong or 'no transistor card found'}")
    return len(cards)


def body(name: str, dut: dut_mod.Dut, *, mm_ok: int, span_uv: int, step_uv: int,
         vcm_delta_uv: int = 0, series_uv: int = 0) -> tuple[str, dict]:
    circ, info = circuit(span_uv, step_uv, vcm_delta_uv, series_uv)
    text = "\n".join([
        f"* {name} -- GENERATED by sim/kltsim/offset.py; do not edit",
        f"* DUT sim/dut.json id={dut.dut_id} sha256={dut.netlist_sha256}",
        f"* mm_ok={mm_ok} span_uv={span_uv} step_uv={step_uv} "
        f"vcm_delta_uv={vcm_delta_uv} series_uv={series_uv}",
        "",
        *dut.param_lines(),
        "",
        dut.netlist_bytes.decode(),
        circ,
    ])
    if mm_ok != 1:
        text = re.sub(r"\bmm_ok=1\b", f"mm_ok={mm_ok}", text)
    info["mos_cards"] = check_mm_ok(text, mm_ok)
    return text, info


def point_id(process: str, temperature: float, supply: float) -> str:
    return f"{process}_{int(temperature)}c_{supply:.2f}v"


def parse_point(pid: str) -> tuple[str, int, float]:
    m = re.fullmatch(r"(tt|ff|ss|fs|sf)_(-?\d+)c_(\d\.\d\d)v", pid)
    if not m or int(m[2]) not in TEMPERATURES or float(m[3]) not in SUPPLIES:
        raise SystemExit(f"not a grid point: {pid}")
    return m[1], int(m[2]), float(m[3])


def request(body_name: str, info: dict, corners: dict, *, n: int, span_uv: int,
            step_uv: int, series_uv: int, meta: dict) -> dict:
    pin = json.loads((REPO / "sim" / "pdk.json").read_text())
    levels = info["levels"]
    last_ns = (levels - 1) * PERIOD_NS + 5
    tstop_ns = levels * PERIOD_NS

    def m(name, spice, unit, limits=None):
        entry = {"name": name, "spice": f".meas tran {name} {spice}", "unit": unit}
        if limits:
            entry["limits"] = limits
        return entry

    vos = f"({-span_uv}+({levels}-highcount-0.5)*{step_uv})*1e-3"
    return {
        "_bench": {"issue": 6, "spec": "spec/target-spec.md row 4", "span_uv": span_uv,
                   "step_uv": step_uv, "levels": levels, "series_uv": series_uv, **meta},
        "engine": "ngspice",
        "netlist": body_name,
        "netlist_source": "schematic",
        "backend": "batch",
        "models": {"pdk": pin["pdk"], "lib": pin["model_lib"]},
        "corners": corners,
        "analysis": {"kind": "tran", "args": f"100p {tstop_ns:g}n"},
        "measurements": [
            m("vdd_meas", "find v(vdd) at=5n", "V"),
            m("temp_meas", "find v(tcheck) at=1n", "C"),
            m("vcm_meas", "find v(cm) at=5n", "V"),
            m("vbias_v", "find v(ibn) at=5n", "V"),
            m("vdiff_first_v", "find v(vdiff) at=5n", "V"),
            m("vdiff_last_v", f"find v(vdiff) at={last_ns:g}n", "V"),
            m("pair_di_a", "find v(pdi) at=5n", "A"),
            m("d_first", "param='d0'", "V/V"),
            m("d_last", f"param='d{levels - 1}'", "V/V"),
            m("highcount", f"param='{'+'.join(info['hs'])}'", "levels"),
            m("ntrans", f"param='{'+'.join(info['ts'])}'", "transitions",
              {"min": 1 - COUNT_TOL, "max": 1 + COUNT_TOL}),
            m("rail_err", f"param='{'+'.join(info['rs'])}'", "1",
              {"min": -RAIL_TOL, "max": RAIL_TOL}),
            m("vos_mv", f"param='{vos}'", "mV"),
        ],
        "options": {
            "timeout_s": 300,
            "keep_artifacts": True,
            "save_mode": "netlist",
            "summarise_coverage": True,
            "osdi_preload": [{"pdk_relative": rel} for rel in pin["osdi_preload"]],
        },
        "monte_carlo": {"n": n, "seed": SEED, "vary": "mismatch", "seed_scope": "shared"},
        # One fleet launch may take this long on a busy submitting host. Not part
        # of the request digest, so it does not change which job a request is.
        "batch": {"launch_timeout_s": LAUNCH_TIMEOUT_S},
    }


def grid(processes) -> dict:
    return {"process": [f"mos_{p}_mismatch" for p in processes],
            "supply_v": {"vsup": list(SUPPLIES)}, "temperature_c": list(TEMPERATURES)}


def units(points) -> dict:
    return {"units": [{"process": f"mos_{p}_mismatch", "temperature_c": t,
                       "supply_v": {"vsup": v}} for p, t, v in points]}


def plan(groups: list[str], points: list[str], step_uv: int, span_uv: int, tag: str) -> list[dict]:
    """The parts of each requested group: body settings and corner selection."""
    parts = []
    base = {"span_uv": span_uv, "step_uv": step_uv}
    chosen = [parse_point(p) for p in points]
    if "main" in groups:
        for p in CORNERS:
            parts.append({"name": f"main.{p}", "role": "main", "mm_ok": 1, "n": DRAWS,
                          "corners": grid([p]), **base})
    if "controls" in groups:
        parts.append({"name": "ctl_mmoff", "role": "mismatch_off", "mm_ok": 0,
                      "n": CONTROL_DRAWS, "corners": grid(CORNERS), **base})
        parts.append({"name": "ctl_series", "role": "series", "mm_ok": 1, "n": DRAWS,
                      "series_uv": SERIES_UV, "corners": units([NOMINAL]), **base})
    if "cm" in groups:
        if not chosen:
            raise SystemExit("cm needs --points")
        for label, delta in (("cm_m050", -50_000), ("cm_p050", 50_000)):
            parts.append({"name": label, "role": "cm", "mm_ok": 1, "n": DRAWS,
                          "vcm_delta_uv": delta, "corners": units(chosen), **base})
    if "rerun" in groups:
        if not chosen or not tag:
            raise SystemExit("rerun needs --points and --tag")
        parts.append({"name": f"rerun_{tag}", "role": "rerun", "mm_ok": 1, "n": DRAWS,
                      "corners": units(chosen), **base})
    return parts


def build(outdir: Path, groups, points, step_uv, span_uv, tag, tmax) -> list[Path]:
    outdir.mkdir(parents=True, exist_ok=True)
    dut = dut_mod.load()
    written = []
    for part in plan(groups, points, step_uv, span_uv, tag):
        name = part["name"]
        req_path = outdir / f"{name}.request.json"
        if req_path.exists():
            raise SystemExit(f"{req_path} exists; a built part is not rebuilt in place")
        text, info = body(name, dut, mm_ok=part["mm_ok"], span_uv=part["span_uv"],
                          step_uv=part["step_uv"], vcm_delta_uv=part.get("vcm_delta_uv", 0),
                          series_uv=part.get("series_uv", 0))
        (outdir / f"{name}.body.spice").write_text(text)
        meta = {"role": part["role"], "mm_ok": part["mm_ok"],
                "vcm_delta_uv": part.get("vcm_delta_uv", 0), "mos_cards": info["mos_cards"],
                "dut_netlist_sha256": dut.netlist_sha256}
        req = request(f"{name}.body.spice", info, part["corners"], n=part["n"],
                      span_uv=part["span_uv"], step_uv=part["step_uv"],
                      series_uv=part.get("series_uv", 0), meta=meta)
        if tmax:
            req["analysis"]["args"] += f" 0 {tmax}"
            req["_bench"]["tmax"] = tmax
        req_path.write_text(json.dumps(req, indent=2) + "\n")
        written.append(req_path)
    return written


# ---- statistic (spec/target-spec.md, "Offset (row 4)") --------------------

def _gammainc_lower(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x)."""
    if x <= 0:
        return 0.0
    if x < a + 1:
        term = total = 1.0 / a
        n = a
        while abs(term) > abs(total) * 1e-15:
            n += 1
            term *= x / n
            total += term
        return total * math.exp(-x + a * math.log(x) - math.lgamma(a))
    tiny = 1e-300
    b = x + 1 - a
    c, d = 1 / tiny, 1 / b
    h = d
    for i in range(1, 10_000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = tiny if abs(d) < tiny else d
        c = b + an / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return 1 - math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_ppf(p: float, df: int) -> float:
    lo, hi = 0.0, df + 40 * math.sqrt(2 * df) + 40
    for _ in range(200):
        mid = (lo + hi) / 2
        if _gammainc_lower(df / 2, mid / 2) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def sigma_ci95(sigma: float, n: int) -> tuple[float, float]:
    """Two-sided 95 % chi-square interval on a standard deviation (normal draws)."""
    df = n - 1
    return (sigma * math.sqrt(df / chi2_ppf(0.975, df)),
            sigma * math.sqrt(df / chi2_ppf(0.025, df)))


def bounds_mv(midpoints: list[float], step_mv: float) -> dict:
    n = len(midpoints)
    h = step_mv / 2
    mu, sigma = mean(midpoints), stdev(midpoints)
    e = h * math.sqrt(n / (n - 1))
    ci = sigma_ci95(sigma, n)
    return {"mu_mv": mu, "sigma_raw_mv": sigma, "sigma_ci95_mv": list(ci),
            "L_mv": max(0.0, abs(mu) - h) + 3 * max(0.0, sigma - e),
            "U_mv": abs(mu) + h + 3 * (sigma + e)}


def verdict(stats: dict | None, limit_mv: float, step_uv: int, mismatch_on: bool = True) -> str:
    if stats is None:
        return "no verdict (incomplete)"
    settled = not (mismatch_on and stats["sigma_raw_mv"] == 0)
    if settled and stats["U_mv"] <= limit_mv:
        return "pass"
    if settled and stats["L_mv"] > limit_mv:
        return "miss"
    if step_uv // 2 < RESOLUTION_UV or step_uv % 2:
        return "resolution-limited"
    return "unresolved (halve step)"


# ---- reduction ------------------------------------------------------------

def classify(meas: dict, levels: int, span_uv: int, step_uv: int) -> tuple[str, float | None]:
    """One draw: (status, interval midpoint in mV or None)."""
    need = ("highcount", "ntrans", "rail_err", "d_first", "d_last")
    if any(not isinstance(meas.get(k), (int, float)) or not math.isfinite(meas[k]) for k in need):
        return "failed", None
    high, trans = round(meas["highcount"]), round(meas["ntrans"])
    if (abs(meas["highcount"] - high) > COUNT_TOL or abs(meas["ntrans"] - trans) > COUNT_TOL
            or abs(meas["rail_err"]) > RAIL_TOL):
        return "undecided_level", None
    if high == 0:
        return "edge_all_low", None
    if high == levels:
        return "edge_all_high", None
    if trans != 1:
        return "multiple_transitions", None
    if not (meas["d_first"] < 0.5 < meas["d_last"]):
        return "inverted", None
    low = levels - high
    return "ok", (-span_uv + low * step_uv - step_uv / 2) / 1000


def load_envelope(path: Path) -> dict:
    gz = path.with_name(path.name + ".gz")
    if path.exists():
        return json.loads(path.read_text())
    with gzip.open(gz, "rt") as fh:
        return json.load(fh)


def rows_of(campaign: Path, name: str) -> tuple[dict, list[dict], dict]:
    req = json.loads((campaign / f"{name}.request.json").read_text())
    bench = req["_bench"]
    body_text = (campaign / f"{name}.body.spice").read_text()
    cards = check_mm_ok(body_text, bench["mm_ok"])
    body_sha = hashlib.sha256(body_text.encode()).hexdigest()
    env = load_envelope(campaign / f"{name}.envelope.json")
    environment = env.get("environment", {})
    remote = environment.get("remote") or {}
    ran_sha = environment.get("netlist_sha256")
    # What each worker says it simulated. A part run as one job reports it on
    # `remote`; a part split into several jobs reports it per job, in `fleet`.
    jobs = [remote] + [f for f in remote.get("fleet") or [] if isinstance(f, dict)]
    closures = [{c.get("sha256") for c in j.get("runner_netlist_closure") or []} for j in jobs]
    closures = [c for c in closures if c]
    info = {
        "part": name, "role": bench["role"], "mm_ok": bench["mm_ok"], "mos_cards": cards,
        "step_uv": bench["step_uv"], "span_uv": bench["span_uv"], "levels": bench["levels"],
        "series_uv": bench["series_uv"], "vcm_delta_uv": bench["vcm_delta_uv"],
        "tmax": bench.get("tmax"),
        "body_sha256": body_sha,
        "body_is_what_ran": ran_sha == body_sha and all(c == {body_sha} for c in closures),
        "jobs_reporting_netlist": len(closures),
        "request_sha256": hashlib.sha256((campaign / f"{name}.request.json").read_bytes()).hexdigest(),
        "engine_version": environment.get("engine_version"),
        "runner_klt_version": ", ".join(sorted({str(j["runner_klt_version"]) for j in jobs
                                                if j.get("runner_klt_version")})) or None,
        "instance_types": sorted({str(j["instance_type"]) for j in jobs if j.get("instance_type")}),
        "job_ids": sorted(set(_job_ids(environment))),
        "models_lib_sha256": environment.get("models_lib_sha256"),
        "seed_scope": (environment.get("monte_carlo") or {}).get("seed_scope"),
        "requested": req["monte_carlo"]["n"], "status": env.get("status"),
    }
    rows = []
    for corner in env["corners"]:
        proc = corner["process"]
        if not re.fullmatch(r"mos_(tt|ff|ss|fs|sf)_mismatch", proc or ""):
            raise SystemExit(f"{name}: {proc} is not a mismatch section")
        mc = corner.get("monte_carlo") or {}
        meas = {x["name"]: x.get("value") for x in corner.get("measurements", [])}
        status, mid = classify(meas, bench["levels"], bench["span_uv"], bench["step_uv"])
        if corner.get("status") == "error" and status == "ok":
            status, mid = "failed", None
        codes = sorted({str(d.get("code")) for d in corner.get("diagnostics", []) if d.get("code")})
        reason = "; ".join(codes)
        if "lost_shard" in codes:
            status, mid = "not_run", None
        rows.append({
            "part": name, "point": point_id(proc[4:6], corner["temperature_c"],
                                            corner["supply_v"]["vsup"]),
            "sample_index": mc.get("sample_index"), "rndseed": mc.get("seed"),
            "mismatch_seed": mc.get("mismatch_seed"), "draw_status": status,
            "mid_mv": mid, "klt_status": corner.get("status"), "diagnostics": reason,
            "runtime_s": corner.get("runtime_s"),
            **{k: meas.get(k) for k in ("highcount", "ntrans", "rail_err", "vos_mv", "pair_di_a",
                                       "vdiff_first_v", "vdiff_last_v", "vdd_meas", "temp_meas",
                                       "vcm_meas", "vbias_v")},
        })
    info["draws_ran"] = sum(1 for r in rows if r["draw_status"] != "not_run")
    return info, rows, env


def _job_ids(environment: dict) -> list[str]:
    remote = environment.get("remote") or {}
    ids = [remote["job_id"]] if remote.get("job_id") else []
    ids += [j for j in remote.get("job_ids") or [] if isinstance(j, str)]
    ids += [f["job_id"] for f in remote.get("fleet") or [] if isinstance(f, dict) and f.get("job_id")]
    for shard in remote.get("shards") or environment.get("shards") or []:
        if isinstance(shard, dict) and shard.get("job_id"):
            ids.append(shard["job_id"])
    return ids


def point_summary(rows: list[dict], requested: int, step_uv: int, mismatch_on: bool) -> dict:
    by_index = {r["sample_index"] for r in rows}
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["draw_status"]] = counts.get(r["draw_status"], 0) + 1
    mids = [r["mid_mv"] for r in rows if r["draw_status"] == "ok"]
    missing = requested - len(rows)
    complete = (len(mids) == requested and len(by_index) == requested
                and by_index == set(range(requested))
                and len({r["rndseed"] for r in rows}) == requested)
    stats = bounds_mv(mids, step_uv / 1000) if len(mids) >= 2 else None
    out = {
        "requested": requested, "returned": len(rows), "usable": len(mids),
        "failed": counts.get("failed", 0) + missing, "not_run": counts.get("not_run", 0),
        "edge": counts.get("edge_all_low", 0) + counts.get("edge_all_high", 0),
        "other_unusable": sum(v for k, v in counts.items()
                              if k not in ("ok", "failed", "not_run", "edge_all_low",
                                           "edge_all_high")),
        "complete": complete, "step_uv": step_uv, "stats": stats,
        "unusable_draws": [{"sample_index": r["sample_index"], "rndseed": r["rndseed"],
                            "status": r["draw_status"], "diagnostics": r["diagnostics"]}
                           for r in rows if r["draw_status"] not in ("ok", "not_run")],
        "pair_di_returned": sum(1 for r in rows if r["pair_di_a"] is not None),
        "pair_di_distinct": len({r["pair_di_a"] for r in rows if r["pair_di_a"] is not None}),
        "pair_di_zero": sum(1 for r in rows if r["pair_di_a"] == 0),
        "vos_distinct": len({r["vos_mv"] for r in rows}),
    }
    graded = stats if complete else None
    out["verdict"] = {k: verdict(graded, lim, step_uv, mismatch_on) for k, lim in LIMITS_MV.items()}
    return out


def reduce(campaign: Path) -> dict:
    names = sorted(p.name[:-len(".request.json")] for p in campaign.glob("*.request.json"))
    parts, all_rows, missing, refused = {}, [], [], {}
    for name in names:
        if not ((campaign / f"{name}.envelope.json").exists()
                or (campaign / f"{name}.envelope.json.gz").exists()):
            missing.append(name)
            continue
        env = load_envelope(campaign / f"{name}.envelope.json")
        if "corners" not in env:  # the submission was refused; nothing ran
            err = env.get("error") or {}
            refused[name] = {k: err.get(k) for k in ("code", "limit", "message")}
            continue
        info, rows, _ = rows_of(campaign, name)
        parts[name] = info
        all_rows.extend(rows)
    by_part_point: dict[tuple[str, str], list[dict]] = {}
    for r in all_rows:
        by_part_point.setdefault((r["part"], r["point"]), []).append(r)
    points = {}
    for (part, point), rows in sorted(by_part_point.items()):
        info = parts[part]
        points.setdefault(part, {})[point] = point_summary(
            sorted(rows, key=lambda r: r["sample_index"]), info["requested"], info["step_uv"],
            info["mm_ok"] == 1)
    main = {}
    for part, info in parts.items():
        if info["role"] == "main":
            main.update({pt: (part, s) for pt, s in points[part].items()})
    seeds_main = {(r["point"], r["sample_index"]): r for r in all_rows
                  if parts[r["part"]]["role"] == "main"}
    controls = {"mismatch_off": _mismatch_off(parts, points, all_rows, seeds_main),
                "mismatch_on": _mismatch_on(main),
                "series": _paired(parts, all_rows, seeds_main, "series"),
                "cm": _paired(parts, all_rows, seeds_main, "cm"),
                "rerun": _paired(parts, all_rows, seeds_main, "rerun")}
    gate(parts, points, controls)
    summary = {"seed": SEED, "limits_mv": LIMITS_MV, "resolution_uv": RESOLUTION_UV,
               "parts": parts, "parts_without_envelope": missing, "parts_refused": refused,
               "points": points,
               "controls": controls, "cm_study": cm_study(parts, points, main)}
    fields = ["part", "point", "sample_index", "rndseed", "mismatch_seed", "draw_status", "mid_mv",
              "highcount", "ntrans", "rail_err", "vos_mv", "pair_di_a", "vdiff_first_v",
              "vdiff_last_v", "vdd_meas", "temp_meas", "vcm_meas", "vbias_v", "runtime_s",
              "klt_status", "diagnostics"]
    with (campaign / "samples.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for r in sorted(all_rows, key=lambda r: (r["part"], r["point"], r["sample_index"])):
            writer.writerow({k: ("" if r[k] is None else repr(r[k]) if isinstance(r[k], float)
                                 else r[k]) for k in fields})
    (campaign / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    return summary


def probe_differs(s: dict) -> bool:
    """Mismatch-on control at one point, over the draws that returned a value:
    sigma_raw > 0 and the two equal probe transistors differ, by a different
    amount in every draw."""
    sigma = s["stats"]["sigma_raw_mv"] if s["stats"] else None
    return bool(sigma and s["pair_di_returned"] >= 2 and s["pair_di_zero"] == 0
                and s["pair_di_distinct"] == s["pair_di_returned"])


def gate(parts: dict, points: dict, controls: dict) -> None:
    """README, Controls: a point is graded only if the transistor-card check
    passes for its part and its mismatch-off and mismatch-on controls pass.
    The verdict computed from the draws alone is kept as `verdict_ungated`."""
    for part, info in parts.items():
        if info["role"] not in ("main", "cm", "rerun"):
            continue
        for point, s in points[part].items():
            why = []
            if not info["body_is_what_ran"]:
                why.append("the checked body is not the netlist that ran")
            off = controls["mismatch_off"].get(point)
            if off is None:
                why.append("mismatch-off control not returned")
            elif not off["pass"]:
                why.append("mismatch-off control failed")
            elif info["role"] == "main" and not off["seeds_equal_main"]:
                # README, Controls: the control's seeds "equal the main run's
                # seeds for draws 0-19"
                why.append("mismatch-off control's seeds are not the main run's")
            if s["pair_di_returned"] == 0:
                why.append("no draw returned")
            elif not probe_differs(s):
                why.append("mismatch-on control failed")
            s["graded"], s["not_graded_because"] = not why, why
            s["verdict_ungated"] = dict(s["verdict"])
            if why:
                s["verdict"] = {k: "not graded" for k in s["verdict"]}


SIBLING_BINDING = "ff_125c_1.08v"


def cm_corners(main: dict) -> list[str]:
    """README corner rule: the three largest U at 0.600 V (ties at third place
    kept), plus the sibling's binding corner. Only complete points are ranked."""
    ranked = sorted(((s["stats"]["U_mv"], pt) for pt, (_, s) in main.items() if s["complete"]),
                    reverse=True)
    if len(ranked) < 3:
        return []
    cut = ranked[2][0]
    chosen = [pt for u, pt in ranked if u >= cut]
    return chosen + [SIBLING_BINDING] * (SIBLING_BINDING not in chosen)


def cm_study(parts: dict, points: dict, main: dict) -> dict:
    """Grade the 0.550 V and 0.650 V parts on the corners the rule selects."""
    chosen = cm_corners(main)
    cm_parts = sorted(n for n, i in parts.items() if i["role"] == "cm")
    out = {"corners": chosen, "parts": cm_parts, "main_points_ranked": len(
        [1 for _, s in main.values() if s["complete"]]), "verdict": {}}
    def ran(s):  # a point whose job never ran has rows, all of them "not_run"
        return s is not None and s["not_run"] < s["returned"]

    out["not_selected"] = sorted({pt for n in cm_parts for pt, s in points[n].items() if ran(s)}
                                 - set(chosen))
    out["not_run"] = sorted({(n, pt) for n in cm_parts for pt in chosen
                             if not ran(points[n].get(pt))})
    for key, limit in LIMITS_MV.items():
        cells = [points[n].get(pt) for n in cm_parts for pt in chosen]
        if not chosen or len(cm_parts) < 2 or any(
                c is None or not c["complete"] or not c.get("graded", True) for c in cells):
            out["verdict"][key] = "no verdict"
        elif any(c["stats"]["L_mv"] > limit for c in cells):
            out["verdict"][key] = "miss"
        elif all(c["stats"]["U_mv"] <= limit for c in cells):
            out["verdict"][key] = "pass"
        else:
            out["verdict"][key] = "no verdict"
    return out


def _mismatch_off(parts, points, rows, seeds_main) -> dict:
    out = {}
    for part, info in parts.items():
        if info["role"] != "mismatch_off":
            continue
        for point, s in points[part].items():
            mine = [r for r in rows if r["part"] == part and r["point"] == point]
            paired = [seeds_main.get((point, r["sample_index"])) for r in mine]
            out[point] = {
                "draws": s["returned"], "usable": s["usable"],
                "sigma_raw_mv": s["stats"]["sigma_raw_mv"] if s["stats"] else None,
                "distinct_results": len({(r["highcount"], r["ntrans"], r["vos_mv"], r["pair_di_a"])
                                         for r in mine}),
                "pair_di_all_zero": all(r["pair_di_a"] == 0 for r in mine),
                "seeds_equal_main": all(p is not None and p["rndseed"] == r["rndseed"]
                                        for p, r in zip(paired, mine)),
                "seeds_distinct": len({r["rndseed"] for r in mine}),
            }
            out[point]["pass"] = (s["usable"] == s["requested"] and out[point]["sigma_raw_mv"] == 0
                                  and out[point]["distinct_results"] == 1
                                  and out[point]["pair_di_all_zero"]
                                  and out[point]["seeds_distinct"] == s["requested"])
    return out


def _mismatch_on(main) -> dict:
    out = {}
    for point, (_, s) in main.items():
        if s["pair_di_returned"] == 0:   # nothing returned: the control has nothing to read
            continue
        sigma = s["stats"]["sigma_raw_mv"] if s["stats"] else None
        out[point] = {"sigma_raw_mv": sigma, "pair_di_distinct": s["pair_di_distinct"],
                      "pair_di_zero": s["pair_di_zero"],
                      "pass": probe_differs(s)}
    return out


def _paired(parts, rows, seeds_main, role) -> dict:
    """Draw-by-draw change of the midpoint against the main run, same seed."""
    out = {}
    for part, info in parts.items():
        if info["role"] != role:
            continue
        for point in sorted({r["point"] for r in rows if r["part"] == part}):
            mine = [r for r in rows if r["part"] == part and r["point"] == point]
            shifts, unpaired = {}, 0
            for r in mine:
                base = seeds_main.get((point, r["sample_index"]))
                if (base is None or base["rndseed"] != r["rndseed"]
                        or base["draw_status"] != "ok" or r["draw_status"] != "ok"):
                    unpaired += 1
                    continue
                d = round(r["mid_mv"] - base["mid_mv"], 6)
                shifts[d] = shifts.get(d, 0) + 1
            n = sum(shifts.values())
            entry = {"paired": n, "unpaired": unpaired,
                     "shift_counts_mv": {f"{k:+.3f}": v for k, v in sorted(shifts.items())},
                     "mean_shift_mv": (sum(k * v for k, v in shifts.items()) / n) if n else None,
                     "vdiff_first_v": sorted({r["vdiff_first_v"] for r in mine})[:3],
                     "vcm_meas": sorted({r["vcm_meas"] for r in mine})[:3]}
            if role == "series":
                want = -info["series_uv"] / 1000
                entry["expected_shift_mv"] = want
                entry["pass"] = (unpaired == 0 and n == info["requested"]
                                 and abs(entry["mean_shift_mv"] - want) <= SERIES_TOL_MV)
            out.setdefault(part, {})[point] = entry
    return out


# ---- returned decks -------------------------------------------------------

#: A draw's directory as the fleet names it, e.g. mos_ff_mismatch_1p080V_n40C_mc7
#: (`n` marks a negative temperature).
_DECK_DIR = re.compile(r"mos_(tt|ff|ss|fs|sf)_mismatch_(\d)p(\d+)V_(n?\d+)C_mc(\d+)")


def read_deck(text: str) -> dict:
    """What one generated per-draw deck says it runs."""
    out: dict = {"sections": [], "includes": [], "seeds": [], "temps": []}
    for raw in text.splitlines():
        tokens = raw.split()
        head = tokens[0].lower() if tokens else ""
        if head == ".lib" and len(tokens) >= 3:
            out["sections"].append((Path(tokens[1]).name, tokens[2]))
        elif head == ".include" and len(tokens) >= 2:
            out["includes"].append(Path(tokens[1].strip('"')).name)
        elif head == ".temp" and len(tokens) >= 2:
            out["temps"].append(float(tokens[1]))
        elif head in (".options", ".option"):
            out["seeds"] += [int(x.split("=", 1)[1]) for x in tokens[1:]
                             if x.lower().startswith("seed=")]
    return out


def check_decks(campaign: Path) -> dict:
    """Every returned deck against its part: the ``mos_<corner>_mismatch``
    section of its own corner and no other, the part's body and no other
    include, the point's temperature, and the seed ``samples.csv`` records for
    that draw. A draw with no returned deck is counted, not guessed."""
    seeds: dict[tuple[str, str, int], str] = {}
    with (campaign / "samples.csv").open(newline="") as fh:
        for row in csv.DictReader(fh):
            if row["sample_index"] != "":
                seeds[(row["part"], row["point"], int(row["sample_index"]))] = row["rndseed"]
    lib_name = Path(json.loads((REPO / "sim" / "pdk.json").read_text())["model_lib"]).name
    report = {}
    for req_path in sorted(campaign.glob("*.request.json")):
        part = req_path.name[:-len(".request.json")]
        root = campaign / "artifacts" / part
        if not root.is_dir() or not any(root.rglob("corner.cir")):
            continue
        r = {"decks": 0, "own_mismatch_section": 0, "part_body_included": 0, "temperature": 0,
             "seed_as_recorded": 0, "all_four": 0, "distinct_seeds_per_point": {}, "bad": []}
        per_point: dict[str, set[int]] = {}
        # a part run as one job keeps its draws directly under the part; a
        # part split into several jobs keeps them one level down, by job id
        for deck in sorted(root.rglob("corner.cir")):
            m = _DECK_DIR.fullmatch(deck.parent.name)
            if not m:
                r["bad"].append(deck.parent.name)
                continue
            proc, temp = m[1], -int(m[4][1:]) if m[4].startswith("n") else int(m[4])
            point, k = point_id(proc, temp, float(f"{m[2]}.{m[3]}")), int(m[5])
            d = read_deck(deck.read_text())
            ok = [d["sections"] == [(lib_name, f"mos_{proc}_mismatch")],
                  d["includes"] == [f"{part}.body.spice"],
                  d["temps"] == [float(temp)],
                  len(d["seeds"]) == 1 and str(d["seeds"][0]) == seeds.get((part, point, k))]
            r["decks"] += 1
            for key, good in zip(("own_mismatch_section", "part_body_included", "temperature",
                                  "seed_as_recorded"), ok):
                r[key] += good
            r["all_four"] += all(ok)
            if not all(ok) and len(r["bad"]) < 20:
                r["bad"].append(deck.parent.name)
            per_point.setdefault(point, set()).update(d["seeds"])
        r["points"] = len(per_point)
        r["distinct_seeds_per_point"] = sorted({len(v) for v in per_point.values()})
        r["seed_sets_equal_across_points"] = len({frozenset(v) for v in per_point.values()}) <= 1
        report[part] = r
    (campaign / "decks.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    return report


# ---- record ---------------------------------------------------------------

def _f(x, nd=3):
    return "—" if x is None else f"{x:.{nd}f}"


def _row(point: str, s: dict) -> str:
    st = s["stats"] or {}
    ci = st.get("sigma_ci95_mv") or [None, None]
    return (f"| `{point}` | {s['requested']} | {s['usable']} | {s['failed']} | {s['edge']} | "
            f"{s['other_unusable']} | {s['not_run']} | {s['step_uv'] / 1000:g} | {_f(st.get('mu_mv'))} | "
            f"{_f(st.get('sigma_raw_mv'))} | {_f(ci[0])}–{_f(ci[1])} | {_f(st.get('L_mv'), 2)} | "
            f"{_f(st.get('U_mv'), 2)} | {s['verdict']['target']} | {s['verdict']['stretch']} |")


def _series_word(e: dict) -> str:
    """pass, FAIL, or not complete when some baseline draws have not returned
    and the pairs that exist do not contradict the expected shift."""
    if e["pass"]:
        return "pass"
    agrees = (e["mean_shift_mv"] is None
              or abs(e["mean_shift_mv"] - e["expected_shift_mv"]) <= SERIES_TOL_MV)
    return "not complete, so no pass" if e["unpaired"] and agrees else "FAIL"


TABLE_HEAD = ("| point | requested | usable | failed | at an edge | other unusable | not run | "
              "step (mV) | μ (mV) | σ_raw (mV) | 95 % interval of σ_raw (mV) | L (mV) | U (mV) | "
              "15 mV | 8 mV |\n"
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def tables(summary: dict) -> str:
    """The generated tables of the record (the prose around them is written by hand)."""
    out = []
    parts, points = summary["parts"], summary["points"]
    out.append("### Parts\n\n| part | role | mm_ok | transistor cards | step (µV) | levels | draws per point | "
               "body is what ran | jobs | body sha256 |\n|---|---|---|---|---|---|---|---|---|---|")
    for name, i in parts.items():
        out.append(f"| `{name}` | {i['role']} | {i['mm_ok']} | {i['mos_cards']} | {i['step_uv']} | "
                   f"{i['levels']} | {i['requested']} | "
                   f"{'nothing ran' if not i['draws_ran'] else 'yes' if i['body_is_what_ran'] else 'NO'} | "
                   f"{', '.join(i['job_ids']) or '—'} | `{i['body_sha256'][:16]}…` |")
    for role, title in (("main", "0.600 V, 45 points"), ("cm", "0.550 V and 0.650 V"),
                        ("rerun", "Reruns")):
        names = [n for n, i in parts.items() if i["role"] == role]
        if not names:
            continue
        out.append(f"\n### {title}\n")
        for name in names:
            if role != "main":
                out.append(f"`{name}` (common mode {0.6 + parts[name]['vcm_delta_uv'] / 1e6:.3f} V"
                           f"{', tmax ' + parts[name]['tmax'] if parts[name]['tmax'] else ''}):\n")
                out.append(TABLE_HEAD)
            elif name == names[0]:
                out.append(TABLE_HEAD)
            out.extend(_row(pt, s) for pt, s in points[name].items()
                       if s["not_run"] < s["returned"])
            if role != "main":
                out.append("")
    study = summary["cm_study"]
    if study["parts"]:
        out.append(f"Corner rule, from the {study['main_points_ranked']} complete points at 0.600 V: "
                   f"{', '.join(f'`{c}`' for c in study['corners']) or 'none (fewer than three complete points)'}. "
                   f"Run but not selected: {', '.join(f'`{c}`' for c in study['not_selected']) or 'none'}. "
                   f"Selected but not run: {', '.join(f'`{p}` at `{c}`' for p, c in study['not_run']) or 'none'}. "
                   f"Study verdict: 15 mV **{study['verdict']['target']}**, "
                   f"8 mV **{study['verdict']['stretch']}**.\n")
    ungraded: dict[str, list[str]] = {}
    for n, pts in points.items():
        for pt, s in pts.items():
            for why in s.get("not_graded_because", []):
                ungraded.setdefault(why, []).append(f"`{n}` `{pt}`")
    if ungraded:
        out.append("\n### Points not graded\n")
        out.extend(f"- {why}: {len(v)} point(s) — {', '.join(v)}." for why, v in sorted(ungraded.items()))
    missing = summary.get("parts_without_envelope") or []
    if missing:
        out.append(f"\nParts with no returned envelope: {', '.join(f'`{m}`' for m in missing)}.")
    for name, err in (summary.get("parts_refused") or {}).items():
        out.append(f"\nPart `{name}` was refused at submission and ran nothing: "
                   f"`{err['code']}`, limit `{err['limit']}`.")
    idle = [f"`{n}` `{pt}`" for n, pts in points.items() for pt, s in pts.items()
            if s["returned"] and s["not_run"] == s["returned"]]
    if idle:
        out.append(f"\nPoints whose job did not run ({len(idle)}; no draw returned, not in the "
                   f"tables): {', '.join(idle)}.")
    unusable = [(n, pt, d) for n, pts in points.items() for pt, s in pts.items()
                for d in s["unusable_draws"]]
    out.append("\n### Draws without an interval\n")
    if unusable:
        out.append("| part | point | sample | ngspice seed | status | diagnostics |\n|---|---|---|---|---|---|")
        out.extend(f"| `{n}` | `{pt}` | {d['sample_index']} | {d['rndseed']} | {d['status']} | "
                   f"{d['diagnostics'] or '—'} |" for n, pt, d in unusable)
    else:
        out.append("None: every returned draw has one transition and an interval.")
    c = summary["controls"]
    off = c["mismatch_off"]
    out.append("\n### Controls\n")
    if off:
        out.append(f"- **Mismatch off** (`mm_ok=0`, same seeds): {sum(v['pass'] for v in off.values())} "
                   f"of {len(off)} points pass. σ_raw values seen: "
                   f"{sorted({v['sigma_raw_mv'] for v in off.values()}, key=str)}; distinct results per "
                   f"point: {sorted({v['distinct_results'] for v in off.values()})}; seeds equal to the "
                   f"main run's at the same sample index: "
                   f"{sum(v['seeds_equal_main'] for v in off.values())} of {len(off)} points.")
    on = c["mismatch_on"]
    if on:
        sig = [v["sigma_raw_mv"] for v in on.values() if v["sigma_raw_mv"] is not None] or [0.0]
        out.append(f"- **Mismatch on**: {sum(v['pass'] for v in on.values())} of the {len(on)} "
                   f"points with returned draws pass (σ_raw > 0, and the two equal probe transistors differ, by a different "
                   f"amount, in every draw that returned a value). "
                   f"σ_raw {min(sig):.3f} to {max(sig):.3f} mV.")
    for part, pts in c["series"].items():
        for pt, e in pts.items():
            out.append(f"- **Known offset** (`{part}`, `{pt}`, +{parts[part]['series_uv'] / 1000:g} mV "
                       f"in series with `vinp`): mean shift {_f(e['mean_shift_mv'], 4)} mV, expected "
                       f"{e['expected_shift_mv']:+.3f} mV; per-draw shifts {e['shift_counts_mv']}; "
                       f"{e['paired']} paired, {e['unpaired']} unpaired; {_series_word(e)}.")
    for role in ("cm", "rerun"):
        for part, pts in c[role].items():
            for pt, e in pts.items():
                out.append(f"- Paired with the 0.600 V run, `{part}` at `{pt}`: mean change "
                           f"{_f(e['mean_shift_mv'], 4)} mV over {e['paired']} draws "
                           f"({e['unpaired']} unpaired); changes {e['shift_counts_mv']}.")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("campaign", type=Path)
    b.add_argument("groups", nargs="+", choices=["main", "controls", "cm", "rerun"])
    b.add_argument("--points", nargs="*", default=[])
    b.add_argument("--step-uv", type=int, default=STEP_UV)
    b.add_argument("--span-uv", type=int, default=SPAN_UV)
    b.add_argument("--tag", default="")
    b.add_argument("--tmax", default="", help="maximum time step, e.g. 20p (reruns only)")
    r = sub.add_parser("reduce")
    r.add_argument("campaign", type=Path)
    r.add_argument("--tables", type=Path, help="write the generated tables to this file")
    d = sub.add_parser("decks")
    d.add_argument("campaign", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "decks":
        for part, r in check_decks(args.campaign).items():
            print(f"{part}: {r['all_four']} of {r['decks']} decks name their own mismatch section, "
                  f"include {part}.body.spice, set the point's temperature and carry the recorded "
                  f"seed; {r['points']} points, seeds per point {r['distinct_seeds_per_point']}")
        return 0
    if args.cmd == "build":
        for path in build(args.campaign, args.groups, args.points, args.step_uv, args.span_uv,
                          args.tag, args.tmax):
            print(path)
        return 0
    summary = reduce(args.campaign)
    if args.tables:
        args.tables.write_text(tables(summary))
    for name in summary["parts_without_envelope"]:
        print(f"no envelope yet: {name}", file=sys.stderr)
    print(args.campaign / "summary.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
