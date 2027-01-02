#!/usr/bin/env python3
"""Reduce a topology-comparison campaign to its record (issue #5).

    python3 sim/kltsim/topology_report.py sim/topology-comparison/campaigns/<id> [record-name]

Reads ``<circuit>/<run>.envelope.json`` (``.json.gz`` for the large noise
envelopes) and writes ``sim/topology-comparison/records/<id>.md`` and
``.json``. Refuses to overwrite: records are append-only. A run with no
envelope, or with a point that has no value, is listed and is not a pass.
A later record of the same campaign (a run finished after its first record)
takes its own ``record-name``.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import NormalDist

REPO = Path(__file__).resolve().parents[2]
STUDY = REPO / "sim" / "topology-comparison"
CIRCUITS = ["baseline", "doubletail", "preamp"]
N_PILOT = 64
N_GRADE = 400
PAIRS_MV = [0.2, 0.5, 1.0]
#: Flicker estimate, mV rms: the loop-broken sub-model's input density at
#: 1 MHz (36.27 nV/rtHz, all of it flicker) integrated as 1/f from 1 Hz to
#: 1 GHz. An estimate at a static bias, not a measurement on a clocked circuit.
SIGMA_FLICKER_MV = 36.27e-9 * math.sqrt(1e6 * math.log(1e9)) * 1e3
LIMITS = {"td_od50_ns": 1.5, "td_od01_ns": 2.0, "tau_ps": 250.0, "qkick_fc": 25.0, "u_mv": 1.0}
#: Stretch values of the same rows (spec/target-spec.md rows 5 and 9).
STRETCH = {"qkick_fc": 8.0, "u_mv": 0.6}
REGEN_GATES = ["dout_od50_first", "dout_od1_first", "dout_od01_first",
               "dout_od50_end", "dout_od1_end", "dout_od01_end"]
PHI = NormalDist()


def load(path: Path) -> tuple[dict | None, str | None]:
    for p in (path, path.with_name(path.name + ".gz")):
        if p.is_file():
            raw = gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()
            return json.loads(raw), hashlib.sha256(raw).hexdigest()
    return None, None


def point(corner: dict) -> str:
    supply = next(iter(corner["supply_v"].values()))
    return f"{corner['process'].removeprefix('mos_')}/{corner['temperature_c']:g}/{supply:.2f}"


def values(corner: dict) -> dict:
    return {m["name"]: m.get("value") for m in corner["measurements"]}


def rung(mv: float) -> str:
    return ("p" if mv > 0 else "m" if mv < 0 else "z") + f"{abs(mv):g}".replace(".", "_")


def job(env: dict) -> str:
    """Batch job id; for a sharded run, every shard's id."""
    remote = env.get("environment", {}).get("remote") or {}
    shards = [s.get("job_id") for s in (remote.get("shards") or remote.get("fleet") or [])
              if isinstance(s, dict) and s.get("job_id")]
    return remote.get("job_id") or ", ".join(shards or remote.get("job_ids") or []) or "local"


def sigma_two_rung(mv: float, k_lo: int, k_hi: int, n: int) -> dict:
    """Spec row 5 statistic on the pair -mv / +mv, when the counts bracket half."""
    out = {"pair_mv": mv, "n": n, "high_at_minus": k_lo, "high_at_plus": k_hi}
    if not (0 < k_lo < n / 2 < k_hi < n):
        return out | {"sigma_mv": None}
    p_lo, p_hi = k_lo / n, k_hi / n
    z_lo, z_hi = PHI.inv_cdf(p_lo), PHI.inv_cdf(p_hi)
    sigma = 2 * mv / (z_hi - z_lo)
    var = sum(p * (1 - p) / (n * PHI.pdf(z) ** 2) for p, z in ((p_lo, z_lo), (p_hi, z_hi)))
    return out | {"sigma_mv": sigma, "se_mv": sigma * math.sqrt(var) / (z_hi - z_lo)}


def count_decisions(rows: list[dict], mv: float) -> tuple[int, int]:
    """High and unresolved decisions among measured trials at one rung."""
    hit, resolution = f"hit_{rung(mv)}", f"res_{rung(mv)}"
    high = sum(v[resolution] >= 0.4 and v[hit] > 0.5 for v in rows)
    return high, sum(v[resolution] < 0.4 for v in rows)


def pilot_pair(rungs: dict, pairs: list[float], pilot: int) -> float:
    if not pilot:
        return pairs[0]  # Fixed pair for the sibling calibration.

    def distance(mv):
        return (abs(rungs[f"{mv:+g}"]["pilot_high"] / pilot - 0.84)
                + abs(rungs[f"{-mv:+g}"]["pilot_high"] / pilot - 0.16))

    return min(pairs, key=lambda mv: (distance(mv), mv))


def reduce_noise(env: dict, pairs: list[float], pilot: int) -> dict:
    """Per point: pilot choice of the pair, then the grading samples."""
    expected = {f"mc{i}": i for i in range(pilot + N_GRADE)}
    voltages = [0.0] + [s * p for p in pairs for s in (1, -1)]
    decisions = [f"{key}_{rung(mv)}" for mv in voltages for key in ("hit", "res")]
    by_point: dict[str, list] = {}
    for c in env["corners"]:
        # Match the requested suffix literally. A malformed id cannot alias mc0.
        prefix, _, suffix = str(c.get("corner_id", "")).rpartition("/")
        index = expected.get(suffix) if prefix else None
        by_point.setdefault(point(c), []).append((index, c))
    out = {}
    for pt, rows in by_point.items():
        ids = Counter(i for i, _ in rows)
        unexpected = ids.pop(None, 0)
        res: dict = {"samples": len(rows), "errored": sum(c["status"] == "error" for _, c in rows),
                     "distinct_samples": len(ids)}
        causes = []

        def report(n, what, detail=""):
            if n:
                causes.append(f"{n} {what}{'s' if n != 1 else ''}{detail}")

        report(unexpected, "malformed or unexpected trial id", f" (expected mc0 to mc{len(expected) - 1})")
        report(sum(ids.values()) - len(ids), "repeated trial id")
        report(len(expected) - len(ids), "trial", f" missing of {len(expected)}")
        report(res["errored"], "error placeholder")

        # A missing pilot must never move a grading draw into the pilot.
        # An error placeholder supplies neither source probes nor decisions.
        pilot_rows, grade_rows, draws = [], [], []
        missing_draws = missing_decisions = 0
        for i, c in rows:
            if i is None or ids[i] != 1 or c["status"] == "error":
                continue
            v = values(c)
            draw = (v.get("vn0_a"), v.get("vn0_b"), v.get("vn1_a"))
            if None in draw:
                missing_draws += 1
            else:
                draws.append(draw)
            if any(v.get(k) is None for k in decisions):
                missing_decisions += 1
            elif i < pilot:
                pilot_rows.append(v)
            else:
                grade_rows.append(v)
        report(missing_draws, "trial", " with missing source measurements")
        report(missing_decisions, "trial", " with missing decision measurements")
        res["distinct_draws"] = len(set(draws))
        if len(draws) != len(rows):
            res["measured_draws"] = len(draws)
        report(len(draws) - res["distinct_draws"], "repeated draw")

        res["rungs"] = {}
        for mv in voltages:
            kp, bp = count_decisions(pilot_rows, mv)
            kg, bg = count_decisions(grade_rows, mv)
            res["rungs"][f"{mv:+g}"] = {"pilot_high": kp, "pilot_unresolved": bp,
                                        "grade_high": kg, "grade_unresolved": bg}
        res["pilot_samples"], res["grade_samples"] = len(pilot_rows), len(grade_rows)
        chosen = pilot_pair(res["rungs"], pairs, pilot) if len(pilot_rows) == pilot else None
        est = {"pair_mv": chosen, "n": len(grade_rows), "sigma_mv": None}
        if chosen is not None:
            lo, hi = res["rungs"][f"{-chosen:+g}"], res["rungs"][f"{chosen:+g}"]
            unresolved = lo["grade_unresolved"] + hi["grade_unresolved"]
            report(unresolved, "unresolved trial", " at the chosen pair")
            if not causes:
                est = sigma_two_rung(chosen, lo["grade_high"], hi["grade_high"], len(grade_rows))
                if est["sigma_mv"] is None:
                    causes.append("saturated or off-centre rungs at the chosen pair")
        res["estimate"] = est
        res["invalid_causes"] = causes
        res["valid"] = not causes
        if est["sigma_mv"] is not None:
            res["u_mv"] = math.hypot(est["sigma_mv"], SIGMA_FLICKER_MV)
        out[pt] = res
    return out


def noise_summary(noise: dict, points: dict) -> dict:
    """The grid summary of one circuit's noise, with the kickback charge at
    the same points. Only a valid point counts towards a limit; every other
    point is listed with its cause and has no verdict."""
    valid = {pt: n for pt, n in noise.items() if n.get("valid")}
    argmin = lambda d: min(d, key=lambda pt: (d[pt], pt))
    argmax = lambda d: max(d, key=lambda pt: (d[pt], pt))
    within = lambda d, limit: sum(1 for x in d.values() if x <= limit)
    out = {"points_with_trials": len(noise), "valid_points": len(valid),
           "invalid": [{"point": pt, "causes": n["invalid_causes"]}
                       for pt, n in noise.items() if not n.get("valid")]}
    if not valid:
        return out
    sig = {pt: n["estimate"]["sigma_mv"] for pt, n in valid.items()}
    u = {pt: n["u_mv"] for pt, n in valid.items()}
    q = {pt: points.get(pt, {}).get("qkick_fc") for pt in valid
         if points.get(pt, {}).get("kickback_valid")}
    lo, hi, worst = argmin(sig), argmax(sig), argmax(u)
    out.update({
        "sigma_min_mv": sig[lo], "sigma_min_point": lo,
        "sigma_max_mv": sig[hi], "sigma_max_point": hi,
        "sigma_mean_mv": sum(sig.values()) / len(sig),
        "u_mean_mv": sum(u.values()) / len(u),
        "u_max_mv": u[worst], "u_max_point": worst,
        "u_within_target": within(u, LIMITS["u_mv"]),
        "u_within_stretch": within(u, STRETCH["u_mv"]),
        "u_above_stretch_within_target": [pt for pt in sorted(u) if STRETCH["u_mv"] < u[pt] <= LIMITS["u_mv"]],
        "u_above_target": sum(1 for x in u.values() if x > LIMITS["u_mv"]),
        "points_with_kickback": len(q),
        "qkick_within_limit": within(q, LIMITS["qkick_fc"]),
        "qkick_within_stretch": within(q, STRETCH["qkick_fc"]),
    })
    out["noise_and_kickback_within_target"] = sum(
        1 for pt in u if u[pt] <= LIMITS["u_mv"] and q.get(pt) is not None and q[pt] <= LIMITS["qkick_fc"])
    return out


def seed_note(env: dict) -> dict:
    """What the envelope says about the Monte Carlo seed and the sources it
    does not govern."""
    mc = env["environment"].get("monte_carlo") or {}
    unseeded = mc.get("unseeded_sources") or []
    return {"seed": mc.get("seed"), "unseeded_sources": len(unseeded),
            "unseeded_keywords": sorted({s.get("keyword") for s in unseeded if s.get("keyword")}),
            "engine_version": env["environment"].get("engine_version"),
            "reproducibility_note": (env["environment"].get("transient_noise") or {}).get("reproducibility_note")}


def reduce_zero(env: dict) -> dict:
    by_point: dict[str, list] = {}
    for c in env["corners"]:
        by_point.setdefault(point(c), []).append(values(c))
    out = {}
    for pt, rows in by_point.items():
        hits = {k for k in rows[0] if k.startswith("hit_")}
        out[pt] = {
            "samples": len(rows),
            "identical_decisions": all(len({r.get(k) for r in rows}) == 1 for k in hits),
            "decisions": {k.removeprefix("hit_"): rows[0].get(k) for k in sorted(hits)},
            "sources_zero": all(r.get(k) == 0 for r in rows for k in ("vn0_a", "vn0_b", "vn1_a")),
            # A balanced circuit with no noise and no input may not decide in
            # the window. That is reported, and is not a failed control as
            # long as it is the same in every sample.
            "unresolved": sorted(k.removeprefix("res_") for k in rows[0] if k.startswith("res_")
                                 and any(r.get(k) is None or r[k] < 0.4 for r in rows)),
        }
    return out


def reduce_activity(env: dict) -> dict:
    """Count each source once. One that is idle in any trial is silent."""
    by_point: dict[str, dict[str, list]] = {}
    for c in env["corners"]:
        sources = by_point.setdefault(point(c), {})
        for k, v in values(c).items():
            if k.startswith("act_"):
                sources.setdefault(k.removeprefix("act_"), []).append(v)
    out = {}
    for pt, sources in by_point.items():
        live = [a for acts in sources.values() for a in acts if a is not None and a > 0]
        silent = sorted(name for name, acts in sources.items()
                        if any(a is None or not a > 0 for a in acts))
        out[pt] = {"sources": len(sources), "min_rms": min(live, default=None),
                   "silent": len(silent), "silent_sources": silent}
    return out


def fmt_activity(a: dict) -> str:
    """Active sources of those listed, naming the silent ones."""
    count = f"{a['sources'] - a['silent']} of {a['sources']}"
    return count + (f", silent: {', '.join(a['silent_sources'])}" if a["silent"] else "")


def fmt(x, digits=4) -> str:
    return "n/a" if x is None else f"{x:.{digits}g}"


def fmt_draws(n: dict) -> str:
    return f"{n['distinct_draws']} of {n.get('measured_draws', n['samples'])}"


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        raise SystemExit(__doc__)
    campaign = Path(argv[0]).resolve()
    record = argv[1] if len(argv) == 2 else campaign.name
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", record):
        raise SystemExit(f"record name {record!r} is not a plain file name")
    out_md = STUDY / "records" / f"{record}.md"
    out_json = out_md.with_suffix(".json")
    if out_md.exists() or out_json.exists():
        raise SystemExit(f"{out_md.name} exists; records are append-only")
    circuits = [c for c in CIRCUITS if (campaign / c).is_dir()]
    data: dict = {"campaign": campaign.name, "sigma_flicker_estimate_mv": SIGMA_FLICKER_MV,
                  "limits": LIMITS, "stretch": STRETCH, "circuits": {}}
    runs_table, missing = [], []
    for name in circuits:
        cdir = campaign / name
        entry: dict = {"points": {}}
        body = (cdir / "regeneration.body.spice")
        if body.is_file():
            m = re.search(r"DUT .*id=(\S+) sha256=(\S+)", body.read_text())
            entry["dut_id"], entry["dut_netlist_sha256"] = m.group(1), m.group(2)
        envs = {}
        for run in ("regeneration", "kickback", "noise", "noise_zero", "noise_activity", "noise_sib"):
            if not (cdir / f"{run}.request.json").is_file():
                continue
            env, sha = load(cdir / f"{run}.envelope.json")
            if env is None or "corners" not in env:
                code = (env or {}).get("error", {}).get("code", "no envelope")
                missing.append(f"`{name}` `{run}`: no result ({code})")
                continue
            envs[run] = env
            e = env["environment"]
            # A sharded run collected before every shard finished: its units
            # are in the envelope as errors, and the shards are named here.
            for sh in (e.get("remote") or {}).get("unfinished_shards") or []:
                missing.append(f"`{name}` `{run}`: shard {sh.get('index')} (`{sh.get('job_id')}`) "
                               f"not collected, state `{sh.get('state')}`")
            runs_table.append((name, run, job(env), e.get("engine_version"),
                               env["provenance"]["pdk"]["version"], len(env["corners"]), sha))
        for run, keys in (("regeneration", ["td_od50_ns", "td_od01_ns", "tau_ps", "p_avg_uw",
                                            "i_static_ua", "e_dec_fj", *REGEN_GATES]),
                          ("kickback", ["qkick_fc", "kick_1k_peak_mv", "kick_sigdep_uv",
                                        "dout_1k_end", "dout_float_small_end", "dout_float_big_end"])):
            for c in envs.get(run, {}).get("corners", []):
                v = values(c)
                entry["points"].setdefault(point(c), {}).update({k: v.get(k) for k in keys})
        for pt, p in entry["points"].items():
            firsts = [p.get(g) for g in REGEN_GATES[:3]]
            ends = [p.get(g) for g in REGEN_GATES[3:]]
            p["timing_valid"] = (None not in firsts + ends and max(firsts) <= 0.1 and min(ends) >= 0.9
                                 and None not in (p.get("td_od50_ns"), p.get("td_od01_ns"))
                                 and p.get("tau_ps") is not None and p["tau_ps"] > 0)
            p["kickback_valid"] = (p.get("qkick_fc") is not None and p.get("dout_1k_end") is not None
                                   and p["dout_1k_end"] >= 0.9)
            p["residue_valid"] = (p.get("kick_sigdep_uv") is not None
                                  and min(p.get("dout_float_small_end") or 0,
                                          p.get("dout_float_big_end") or 0) >= 0.9)
        if "noise" in envs:
            entry["noise"] = reduce_noise(envs["noise"], PAIRS_MV, N_PILOT)
            entry["noise_summary"] = noise_summary(entry["noise"], entry["points"])
            entry["seed"] = seed_note(envs["noise"])
        if "noise_zero" in envs:
            entry["noise_zero"] = reduce_zero(envs["noise_zero"])
        if "noise_activity" in envs:
            entry["noise_activity"] = reduce_activity(envs["noise_activity"])
        if "noise_sib" in envs:
            entry["noise_sibling_calibration"] = reduce_noise(envs["noise_sib"], [1.0], 0)
        data["circuits"][name] = entry

    # ---- eligibility and the pick (sim/topology-comparison/README.md) ----
    pts = sorted({pt for e in data["circuits"].values() for pt in e["points"]})
    verdict = {}
    for name, entry in data["circuits"].items():
        misses = {"noise": 0, "kickback": 0, "timing": 0, "no_value": 0}
        for pt in pts:
            p = entry["points"].get(pt, {})
            n = entry.get("noise", {}).get(pt, {})
            if not p.get("kickback_valid") or not p.get("timing_valid") or not n.get("valid"):
                misses["no_value"] += 1
            if not (p.get("kickback_valid") and p["qkick_fc"] <= LIMITS["qkick_fc"]):
                misses["kickback"] += 1
            if not (n.get("valid") and n["u_mv"] <= LIMITS["u_mv"]):
                misses["noise"] += 1
            if not (p.get("timing_valid") and p["td_od50_ns"] <= LIMITS["td_od50_ns"]
                    and p["td_od01_ns"] <= LIMITS["td_od01_ns"] and p["tau_ps"] <= LIMITS["tau_ps"]):
                misses["timing"] += 1
        verdict[name] = misses | {"eligible": not any(misses.values())}
    data["verdict"] = verdict
    cands = [c for c in ("doubletail", "preamp") if c in verdict]
    # The rule compares the two candidates. A campaign with one of them (the
    # 45-point run of the picked option) is graded and makes no pick.
    compares = len(cands) == 2
    power = lambda c: data["circuits"][c]["points"].get("tt/27/1.20", {}).get("p_avg_uw") or math.inf
    eligible = [c for c in cands if verdict[c]["eligible"]]
    if eligible:
        pick = min(eligible, key=power)
        why = "the only eligible candidate" if len(eligible) == 1 else "eligible, and the lower power of the two"
    elif cands:
        pick = min(cands, key=lambda c: (verdict[c]["noise"] + verdict[c]["kickback"], power(c)))
        why = "neither candidate is eligible; this one misses fewer of noise and kickback"
    else:
        pick, why = None, "no candidate in this campaign"
    data["pick"] = {"circuit": pick, "reason": why} if compares else None

    # ---- markdown ----
    L = [f"# Topology comparison, campaign `{campaign.name}`"
         + (f", record `{record}`" if record != campaign.name else ""), "",
         "GENERATED by `sim/kltsim/topology_report.py`; append-only. Schematic netlists, "
         "mismatch off, `ng=1`, no junction geometry: not evidence for a timing row of a "
         "laid-out circuit. Method and the rule for the pick: "
         "[`../README.md`](../README.md).", ""]
    for name, e in data["circuits"].items():
        L.append(f"- `{name}`: DUT `{e.get('dut_id')}` sha256 `{e.get('dut_netlist_sha256')}`")
    L += ["", "| Circuit | Run | Batch job | ngspice | Worker PDK | Units | Envelope sha256 |",
          "|---|---|---|---|---|---|---|"]
    L += [f"| {a} | {b} | `{c}` | {d} | `{e}` | {f} | `{g}` |" for a, b, c, d, e, f, g in runs_table]
    L += ["", "## Results", "",
          "Noise σ is the two-rung probit estimate on 400 grading trials per rung, ± one "
          "standard error. `U` adds the flicker estimate "
          f"({SIGMA_FLICKER_MV:.3f} mV) in quadrature. Power is the supply integral.", "",
          "| Circuit | Point | t_d 50 mV (ns) | t_d 0.1 mV (ns) | τ (ps) | Kickback (fC) | "
          "Residue (µV) | Power (µW) | Static (µA) | Noise σ (mV) | U (mV) |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, e in data["circuits"].items():
        for pt in pts:
            p, n = e["points"].get(pt, {}), e.get("noise", {}).get(pt, {})
            est = n.get("estimate", {})
            sig = (f"{est['sigma_mv']:.3f} ± {est['se_mv']:.3f}" if est.get("sigma_mv") else "no value")
            L.append(
                f"| {name} | `{pt}` | {fmt(p.get('td_od50_ns')) if p.get('timing_valid') else 'no value'} | "
                f"{fmt(p.get('td_od01_ns')) if p.get('timing_valid') else 'no value'} | "
                f"{fmt(p.get('tau_ps')) if p.get('timing_valid') else 'no value'} | "
                f"{fmt(p.get('qkick_fc')) if p.get('kickback_valid') else 'no value'} | "
                f"{fmt(p.get('kick_sigdep_uv')) if p.get('residue_valid') else 'no value'} | "
                f"{fmt(p.get('p_avg_uw'))} | {fmt(p.get('i_static_ua'))} | {sig} | {fmt(n.get('u_mv'), 3)} |")
    L += ["", "## Against the targets" + (", and the pick" if compares else ""), "",
          "Limits: decision time 1.5 ns at 50 mV and 2.0 ns at 0.1 mV, τ 250 ps, kickback "
          "25 fC, noise `U` 1.0 mV. Counts are points out of "
          f"{len(pts)} that miss or have no value.", "",
          "| Circuit | Noise | Kickback | Timing | Points with a missing value |"
          + (" Eligible |" if compares else ""),
          "|---|---|---|---|---|" + ("---|" if compares else "")]
    for name, v in verdict.items():
        L.append(f"| {name} | {v['noise']} | {v['kickback']} | {v['timing']} | {v['no_value']} |"
                 + (f" {'yes' if v['eligible'] else 'no'} |" if compares else ""))
    L += ["", f"Pick by the rule: **{pick}** ({why})." if compares else
          "This campaign holds one circuit, so the rule for the pick does not apply to it.", ""]
    if "baseline" in verdict:
        b = verdict["baseline"]
        L.append("The baseline meets both the noise and the kickback limit at every point here."
                 if not (b["noise"] or b["kickback"]) else
                 f"The baseline misses noise at {b['noise']} and kickback at {b['kickback']} "
                 f"of {len(pts)} points here.")
    L += ["", "## Noise over the grid", "",
          "Only a valid point counts towards a limit. A valid point has every one of its "
          f"{N_PILOT + N_GRADE} trial ids once, no error placeholder, no repeated draw, no unresolved "
          f"trial at the chosen pair and {N_GRADE} grading trials; σ is the mean over the valid "
          "points and the stretch is "
          f"{STRETCH['u_mv']:g} mV for noise and {STRETCH['qkick_fc']:g} fC for kickback.", "",
          "| Circuit | Points with trials | Valid points | σ min (mV) | σ max (mV) | σ mean (mV) | "
          "U max (mV) | U within 1.0 mV | U within stretch | U above 1.0 mV | Kickback within 25 fC | "
          "Kickback within stretch | Noise and kickback within target |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, e in data["circuits"].items():
        s = e.get("noise_summary")
        if not s:
            continue
        if s["valid_points"]:
            L.append(
                f"| {name} | {s['points_with_trials']} | {s['valid_points']} | "
                f"{fmt(s['sigma_min_mv'], 3)} at `{s['sigma_min_point']}` | "
                f"{fmt(s['sigma_max_mv'], 3)} at `{s['sigma_max_point']}` | {fmt(s['sigma_mean_mv'], 3)} | "
                f"{fmt(s['u_max_mv'], 3)} at `{s['u_max_point']}` | {s['u_within_target']} | "
                f"{s['u_within_stretch']} | {s['u_above_target']} | {s['qkick_within_limit']} of {s['points_with_kickback']} | "
                f"{s['qkick_within_stretch']} of {s['points_with_kickback']} | {s['noise_and_kickback_within_target']} |")
        else:
            L.append(f"| {name} | {s['points_with_trials']} | 0 | no value | no value | no value | no value "
                     f"| 0 | 0 | 0 | 0 of 0 | 0 of 0 | 0 |")
        if s["valid_points"] and s["u_above_stretch_within_target"]:
            L.append("")
            L.append(f"`{name}`: `U` above the {STRETCH['u_mv']:g} mV stretch and within the "
                     f"{LIMITS['u_mv']:g} mV target at " + ", ".join(
                         f"`{pt}` ({e['noise'][pt]['u_mv']:.3f} mV)"
                         for pt in s["u_above_stretch_within_target"]) + ".")
        if s["invalid"]:
            L.append("")
            L.append(f"`{name}`: no verdict at these points, each with its cause:")
            L += [f"- `{i['point']}`: {'; '.join(i['causes'])}" for i in s["invalid"]]
    for name, e in data["circuits"].items():
        if e.get("seed"):
            s = e["seed"]
            L += ["", f"`{name}`: the request records `monte_carlo.seed = {s['seed']}` and ngspice "
                  f"{s['engine_version']} does not govern the {s['unseeded_sources']} `trnoise` "
                  "sources with it, so the trials are not replayed and their precision rests on "
                  "the trial count; every point's draws are checked to be distinct."]
    L += ["", "## Noise trials", "",
          "High decisions out of the trials at each rung (mV), pilot samples 0 to 63 then "
          "the 400 grading samples. The pair is chosen on the pilot samples only.", "",
          "| Circuit | Point | Pair (mV) | Pilot −/+ | Grading −/+ | 0 mV grading | ±1 mV grading −/+ | "
          "Unresolved | Distinct draws | Trial ids | Valid |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, e in data["circuits"].items():
        for pt, n in e.get("noise", {}).items():
            mv = n["estimate"]["pair_mv"]
            r = n["rungs"]
            unresolved = sum(x["grade_unresolved"] + x["pilot_unresolved"] for x in r.values())
            pair = pilot = grade = "n/a"
            if mv is not None:
                pair = f"±{mv:g}"
                lo, hi = r[f"{-mv:+g}"], r[f"{mv:+g}"]
                pilot = f"{lo['pilot_high']}/{hi['pilot_high']}"
                grade = f"{lo['grade_high']}/{hi['grade_high']}"
            L.append(
                f"| {name} | `{pt}` | {pair} | {pilot} of {n['pilot_samples']} | "
                f"{grade} of {n['grade_samples']} | {r['+0']['grade_high']} | "
                f"{r['-1']['grade_high']}/{r['+1']['grade_high']} | {unresolved} | "
                f"{fmt_draws(n)} | "
                f"{n['distinct_samples']} of {n['samples']} | "
                f"{'yes' if n['valid'] else 'no'} |")
    L += ["", "### Controls", "",
          "`z0` is the 0 mV rung, `p`/`m` the positive and negative rungs. A rung listed as "
          "undecided did not reach a rail in the window with every source at zero.", "",
          "| Circuit | Point | Zero-noise: identical decisions | Zero-noise samples | "
          "Undecided with zero noise | Sources active | Smallest source rms |",
          "|---|---|---|---|---|---|---|"]
    for name, e in data["circuits"].items():
        for pt in pts:
            z = e.get("noise_zero", {}).get(pt)
            a = e.get("noise_activity", {}).get(pt)
            L.append(
                f"| {name} | `{pt}` | "
                f"{'no result' if z is None else 'yes' if z['identical_decisions'] and z['sources_zero'] else '**no**'} | "
                f"{'' if z is None else z['samples']} | "
                f"{'' if z is None else ', '.join(z['unresolved']) or 'none'} | "
                f"{'no result' if a is None else fmt_activity(a)} | "
                f"{'' if a is None else fmt(a['min_rms'], 3)} |")
    sib = data["circuits"].get("baseline", {}).get("noise_sibling_calibration")
    if sib:
        L += ["", "### Baseline under the sibling's calibration (control)", "",
              "36.27 nV/√Hz at the pins plus the sibling's internal block, ±1 mV rungs, "
              "400 trials per rung. Not a grade: that density is the 1 MHz flicker value "
              "(`../README.md`).", "",
              "| Point | High at −1/+1 mV | σ (mV) | Distinct draws |", "|---|---|---|---|"]
        for pt, n in sib.items():
            est = n["estimate"]
            sig = f"{est['sigma_mv']:.3f} ± {est['se_mv']:.3f}" if est.get("sigma_mv") else "no value"
            lo, hi = n["rungs"]["-1"], n["rungs"]["+1"]
            L.append(f"| `{pt}` | {lo['grade_high']}/{hi['grade_high']} of {n['grade_samples']} | {sig} | "
                     f"{fmt_draws(n)} |")
    L += ["", "## No value", ""]
    for name, e in data["circuits"].items():
        for pt in pts:
            p, n = e["points"].get(pt, {}), e.get("noise", {}).get(pt)
            gaps = [lab for ok, lab in ((p.get("timing_valid"), "timing"),
                                        (p.get("kickback_valid"), "kickback charge"),
                                        (p.get("residue_valid"), "kickback residue"),
                                        (bool(n and n.get("valid")), "noise")) if not ok]
            if gaps:
                why = f" ({'; '.join(n['invalid_causes'])})" if n and not n.get("valid") else ""
                missing.append(f"`{name}` `{pt}`: {', '.join(gaps)}{why}")
    L += [f"- {m}" for m in missing] or ["None."]
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(L) + "\n")
    out_json.write_text(json.dumps(data, indent=1) + "\n")
    print(out_md.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
