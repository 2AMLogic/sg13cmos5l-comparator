#!/usr/bin/env python3
"""Grade a latch campaign and compare it point by point with the sibling.

    python3 sim/kltsim/compare.py sim/klt-corner-verification/campaigns/<id>

Reads the campaign's five ``klt sim`` envelopes and
``../../reference/sg13g2-d0e54c9.json``; writes ``comparison.json`` and the
record ``sim/klt-corner-verification/records/<id>.md``. Refuses to overwrite a
record.

The DUT named in the record is the one in the campaign's decks, whatever
``sim/dut.json`` binds today. Each deck must match its envelope's hash and
all five must hold the same DUT. Check the stimulus and measurements against
the builders before comparing any values.

For kickback charge differences above tolerance, a ``tail_probe.json`` from
the same kickback deck can bracket the sibling's value across unforced and
forced starts of the latch's ``tail`` node. Unidentified probes are excluded.
The script exits nonzero for any unbracketed difference.

Tolerance per quantity: the largest change on this PDK, over the 45 points,
when the transient step is halved (the ``*_halfstep`` runs). A port
difference no larger than that is not resolved by the bench. The sibling
prints 6 to 7 significant figures, so each difference also carries that much
rounding.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from design import geometry as geo
from harness.dut import Dut
from kltsim import build

VERIF = REPO / "sim" / "klt-corner-verification"
REFERENCE = VERIF / "reference" / "sg13g2-d0e54c9.json"
PORT = VERIF / "campaigns" / "20261229-010234-6a87be4"
#: The one probe of the 60 ns cards on the circuit that integrates charge into the DUT.
INTO_DUT_PROBE = REPO / "sim/latchgeom/campaigns/20270102-resize/kick-ff"
#: The row 9 charge control, run on today's kickback circuit.
CALIBRATION = REPO / "sim/latchgeom/campaigns/20270102-resize/kick-ff-signed"
CALIBRATION_CHARGES = ("qp_end_fc", "qn_end_fc", "qkick_p_fc", "qkick_n_fc")
PROCESSES = ["tt", "ff", "ss", "fs", "sf"]
TEMPS = [-40, 27, 125]
SUPPLIES = [1.08, 1.2, 1.32]
POINTS = [f"{p}/{t}/{v:.2f}" for p in PROCESSES for t in TEMPS for v in SUPPLIES]
F_CLK_HZ = 1.0 / 30e-9
RUNS = list(build.RUNS)
#: The fixed test setting every table here and in sim/latchgeom states: 20 µA
#: into ibias, 0.600 V common mode. A constant, so that a later change of
#: sim/dut.json cannot relabel an archived run.
OPERATING_POINT = {"dut_ib": 2e-05, "dut_vcm": 0.6}
INTO_DUT = "kickback.into_dut"
KICKBACK_GATES = {
    "qkick_fc": ("dout_1k_end",),
    "kick_sigdep_uv": ("dout_float_small_end", "dout_float_big_end"),
}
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
            f"{round(corner['temperature_c'])}/{supply:.2f}")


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


def deck_operating_point(name: str, deck: str) -> None:
    """Accept only the builders' single, literal assignments, one per card.

    SPICE folds case and can continue a parameter list on another line. None
    of these benches needs a continuation or an expression in a .param card.
    """
    found = {}
    for raw in deck.splitlines():
        line = raw.strip().lower()
        if line.startswith("*"):
            continue
        if line.startswith("+") or line.endswith("\\"):
            raise SystemExit(f"{name}: ambiguous deck operating point (continuation)")
        if not line.startswith(".param"):
            continue
        card = re.fullmatch(r"\.param\s+(\w+)\s*=\s*([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?[a-z]*)", line)
        if not card or card[1] in found:
            raise SystemExit(f"{name}: ambiguous deck operating point: {raw}")
        found[card[1]] = card[2]
    bias = {k: v for k, v in found.items() if k.startswith("dut_")}
    if bias != {k: repr(v) for k, v in OPERATING_POINT.items()}:
        raise SystemExit(f"{name}: deck operating point {bias}, expected {OPERATING_POINT}")


def bare_process(corner: dict) -> str:
    """A klt section bundle can retain the requested MOS name and corner ID."""
    process = corner["process"]
    if process.removesuffix("_mismatch") not in build.CORNERS:
        raise ValueError(f"unexpected MOS section {process}")
    for field in ("process_sections", "process_section_lib_sha256"):
        if corner.get(field) is not None:
            raise ValueError(f"{process}: expected a bare MOS section, got {field}={corner[field]}")
    return process


def overrides(corner: dict) -> dict:
    """Parameters this corner changed from its deck. The deck hash does not show them."""
    params = corner.get("params") or {}
    if not params and "/params:" in corner.get("corner_id", ""):
        params = {"corner_id": corner["corner_id"]}
    return params


def bench_dut(name: str, deck: str, bench: str, reversed_: bool = False) -> dict:
    """Rebuild the stimulus around the archived DUT, independent of today's binding."""
    try:
        held = build.embedded_dut(name, deck)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    binding = Dut(netlist=Path(f"{name}.body.spice"), dut_id=held["id"],
                  provenance="schematic", description="", params=OPERATING_POINT,
                  netlist_bytes=held["netlist"].encode(), netlist_sha256=held["sha256"])
    circuits = (bench, INTO_DUT) if bench == "kickback" else (bench,)
    if deck not in [build.body_for(name, circuit, reversed_, binding) for circuit in circuits]:
        raise SystemExit(f"{name}: different DUT or parameters from the generated {bench} bench")
    return held


def legacy_kickback_cards() -> list[dict]:
    """The original 55 ns measurements, still used for diagnostics.

    They lack the fresh crossings and 60 ns readings needed to qualify either row.
    """
    return json.loads((PORT / "kickback.request.json").read_bytes())["measurements"]


def kickback_cards(deck: str) -> list[list[dict]]:
    """The measurement lists that belong to the charge sign of this deck."""
    if "i = '-i(vkp)'" in deck:
        return [build.request_for("kickback", *build.RUNS["kickback"])["measurements"]]
    return [legacy_kickback_cards(),
            json.loads((INTO_DUT_PROBE / "kickback.request.json").read_bytes())["measurements"]]


def calibration_charge_ok(charge: float | None) -> bool:
    """Include both endpoints of +30 fC ± 1% without rounding a subtraction."""
    return charge is not None and 29.7 <= charge <= 30.3


def check_calibration(directory: Path = CALIBRATION) -> dict[str, float]:
    """Row 9's charge control: +30 fC at the end of the pulse and at the peak, on each pin."""
    env = json.loads((directory / "calibration.envelope.json").read_bytes())
    deck = (directory / "calibration.body.spice").read_bytes()
    request = json.loads((directory / "calibration.request.json").read_bytes())
    if (hashlib.sha256(deck).hexdigest() != env["environment"]["netlist_sha256"]
            or (deck.decode(), request) != build.calibration()):
        raise SystemExit("calibration: not a run of the current kickback bench")
    try:
        build.check_identity("calibration", env, request)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    check_applied("calibration", env, ["ff/125/1.32"])
    (read,) = values(env).values()
    charges = {name: read.get(name) for name in CALIBRATION_CHARGES}
    for name, charge in charges.items():
        if not calibration_charge_ok(charge):
            raise SystemExit(f"calibration: {name}={charge}, expected +30 fC within 1%")
    return charges


def residue_window(request: dict) -> str:
    """The samples ``kick_sigdep_uv`` subtracts. Both definitions share that name."""
    cards = {m["name"]: m["spice"] for m in request["measurements"]}
    samples = set(re.findall(r"\b[bc]d\d+\b", cards["kick_sigdep_uv"]))
    start, end = sorted({int(re.search(r" at=(\d+)n$", cards[s])[1]) for s in samples})
    return f"{start} to {end} ns"


def probe_request(directory: Path, name: str, envelope: dict) -> dict:
    """The kickback request of a probe. It picks its own points and backend, not its readings."""
    path = directory / f"{name}.request.json"
    if not path.is_file():
        raise SystemExit(f"{name}: missing {path.name}")
    request = json.loads(path.read_bytes())
    expected = build.request_for(name, "kickback", False, build.STEP)
    if (request["analysis"] != expected["analysis"]
            or request["measurements"] not in kickback_cards(
                (directory / f"{name}.body.spice").read_text())):
        raise SystemExit(f"{name}: request does not match the generated bench")
    try:
        build.check_identity(name, envelope, request)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    return request


def check_request(campaign: Path, name: str, envelope: dict, expected: dict,
                  *, digest: str | None = None) -> dict:
    """Bind the measurements to both the builder and the run that produced them."""
    path = campaign / f"{name}.request.json"
    if not path.is_file():
        raise SystemExit(f"{name}: missing {path.name}")
    request = json.loads(path.read_bytes())
    legacy = "request_identity" not in envelope["environment"]
    if legacy:
        # Only the original port predates request identities. Recognize its
        # exact envelopes by the hashes in the committed comparison.
        port = json.loads((PORT / "comparison.json").read_bytes())["provenance"]
        if digest is None or name not in port or digest != port[name]["envelope_sha256"]:
            raise SystemExit(f"{name}: missing request identity")
        expected = dict(expected, models=expected["models"].copy(), options=expected["options"].copy())
        del expected["models"]["pdk_expect"], expected["options"]["require_pdk_match"]
    if name.startswith("kick"):
        cards = ([legacy_kickback_cards()] if legacy else
                 kickback_cards((campaign / f"{name}.body.spice").read_text()))
        asked = request.get("measurements")
        expected = dict(expected, measurements=asked if asked in cards else cards[0])
    # Queue settings (e.g. launch_timeout_s) can differ between submissions.
    if {k: v for k, v in request.items() if k != "batch"} != expected:
        raise SystemExit(f"{name}: request does not match the generated bench")
    if not legacy:
        try:
            build.check_identity(name, envelope, request)
        except ValueError as error:
            raise SystemExit(str(error)) from error
    return request


def campaign_dut(campaign: Path, env: dict) -> dict:
    """The one DUT in all five simulated decks."""
    duts = {}
    for run, (bench, reversed_, _) in build.RUNS.items():
        deck = (campaign / f"{run}.body.spice").read_bytes()
        ran = env[run]["environment"].get("netlist_sha256")
        if hashlib.sha256(deck).hexdigest() != ran:
            raise SystemExit(f"{run}: the envelope ran deck {ran}, not {run}.body.spice")
        body = deck.decode()
        duts[run] = bench_dut(run, body, bench, reversed_)
        deck_operating_point(run, body)
    first = duts[RUNS[0]]
    other = [run for run, dut in duts.items() if dut != first]
    if other:
        raise SystemExit(f"{', '.join(other)}: different DUT or parameters from {RUNS[0]}")
    return first


def load_campaign(campaign: Path) -> tuple[dict, dict, dict, dict]:
    """Read each result once, and bind it to the verified deck and measurements."""
    env, hashes, requests = {}, {}, {}
    for run in RUNS:
        raw = (campaign / f"{run}.envelope.json").read_bytes()
        env[run] = json.loads(raw)
        hashes[run] = hashlib.sha256(raw).hexdigest()
    dut = campaign_dut(campaign, env)
    for run, args in build.RUNS.items():
        check_applied(run, env[run])
        requests[run] = check_request(campaign, run, env[run], build.request_for(run, *args),
                                      digest=hashes[run])
    return env, dut, hashes, requests


def describe_core(netlist: str) -> str:
    """State the core geometry the netlist carries."""
    lines = [s for s in netlist.splitlines() if (c := geo.parse(s)) and c.in_core]
    cards = [geo.parse(s) for s in lines]
    devices = {c.name.partition("_F")[0] for c in cards}
    counts = "/".join(str(n) for n in sorted({c.ng for c in cards}))
    drawn = sum(all(f" {k}=" in s for k in ("as", "ad", "ps", "pd")) for s in lines)
    junctions = {0: "no junction geometry", len(cards): "drawn junction geometry"}.get(
        drawn, f"junction geometry on {drawn} cards only")
    return f"{len(cards)} cards for {len(devices)} core devices, `ng={counts}`, {junctions}"


def verified_probe(campaign: Path, env: dict) -> tuple[str | None, list]:
    """Only readings tied to this campaign's kickback deck can bracket a difference."""
    probe = json.loads((campaign / "tail_probe.json").read_text())
    decks = {p.get("deck_sha256") for p in probe}
    if not decks or decks == {None}:  # Older probes did not record their deck.
        return None, []
    if None in decks:
        raise SystemExit("tail_probe.json contains partly identified readings")
    expected = env["kickback"]["environment"]["netlist_sha256"]
    if decks != {expected}:
        raise SystemExit("tail_probe.json was measured on a different kickback deck")
    return expected, probe


def check_applied(run: str, envelope: dict, points: list[str] = POINTS) -> None:
    """Every point once at the deck's own parameters, with each rail and the temperature applied.

    The regeneration benches feed instance A and its bias branch from a second
    source, ``vsupa``. Power is read there, so both rails must carry the supply
    the point is named after.
    """
    rails = {"vsup": "vdd_meas"}
    if run.startswith("regen"):
        rails["vsupa"] = "vdda_meas"
    seen = set()
    for corner in envelope["corners"]:
        k = key(corner)
        try:
            bare_process(corner)
        except ValueError as error:
            raise SystemExit(f"{run} {k}: {error}") from error
        if k in seen:
            raise SystemExit(f"{run} {k}: repeated point")
        seen.add(k)
        if overrides(corner):
            raise SystemExit(f"{run} {k}: corner overrides parameters: {overrides(corner)}")
        _, temp, vdd = k.split("/")
        requested = corner["supply_v"]
        measured = {m["name"]: m.get("value") for m in corner["measurements"]}
        checks = [("temp_meas", float(temp), 0.01), *((m, float(vdd), 1e-4) for m in rails.values())]
        if (set(requested) != set(rails)
                or any(abs(v - float(vdd)) > 1e-9 for v in requested.values())
                or abs(corner["temperature_c"] - float(temp)) > 1e-9
                or any(measured.get(name) is None or not math.isfinite(measured[name])
                       or abs(measured[name] - want) > tol for name, want, tol in checks)):
            readings = " ".join(f"{name}={measured.get(name)}" for name, _, _ in checks)
            raise SystemExit(f"{run} {k}: corner not applied: requested {requested}, {readings}")
    missing = sorted(set(points) - seen)
    if missing:
        raise SystemExit(f"{run}: points absent from the envelope: {missing}")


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


def output_high(value: float | None) -> bool:
    return value is not None and value >= 0.9


def screen_outputs(data: dict) -> list[str]:
    """Reproduce the sibling's final-output screen for diagnostic comparisons only."""
    failed = []
    for k, m in data.items():
        for name, gates in KICKBACK_GATES.items():
            for gate in gates:
                if not output_high(m.get(gate)):
                    failed.append(f"{k} {gate}")
                    m[name] = None
    return failed


def kickback_issues(m: dict) -> dict[int, list[str]]:
    """Waveform evidence required by each row. The bench has no temporary drive."""
    issues = {9: [], 10: []}

    def check(row, name, valid):
        value = m.get(name)
        if value is None or not math.isfinite(value):
            issues[row].append(f"missing {name}")
        elif not valid(value):
            issues[row].append(f"failed {name}")

    for row, branch in ((9, "1k"), (10, "float_small"), (10, "float_big")):
        prefix = f"dout_{branch}_"
        check(row, prefix + "pre", lambda v: v <= 0.1)
        check(row, prefix + "edge", lambda v: v <= 0.1)
        check(row, prefix + "rise", lambda t: 30e-9 < t <= 45e-9)
        check(row, prefix + "60", lambda v: v >= 0.9)
    check(10, "bd30", lambda v: 0.00098 <= v <= 0.00102)
    check(10, "cd30", lambda v: 0.098 <= v <= 0.102)
    # Both pins: each charge peak and each voltage excursion. The excursion of vinn
    # is measured only by the bench whose charge is positive out of the DUT.
    for name in ("qkick_p_fc", "qkick_n_fc", "qkick_fc", "kick_1k_peak_mv", "kick_1k_vinn_peak_mv"):
        check(9, name, math.isfinite)
    for name in ("bd0", "cd0", "bd60", "cd60", "kick_sigdep_uv"):
        check(10, name, math.isfinite)
    return issues


def gate_kickback(data: dict) -> list[str]:
    """Apply the two gates independently. Never use the legacy 55 ns residue."""
    failed = []
    for point, m in data.items():
        issues = kickback_issues(m)
        for row, reasons in issues.items():
            if reasons:
                failed.append(f"{point} row {row}: " + ", ".join(reasons))
        if issues[9]:
            m["qkick_fc"] = None
        if issues[10]:
            m["kick_sigdep_uv"] = None
    return failed


def span(data: dict, name: str) -> dict:
    have = [(data[k][name], k) for k in POINTS if data[k].get(name) is not None]
    lo = min(have, default=(None, None))
    hi = max(have, default=(None, None))
    return {"n": len(have), "min": lo[0], "min_at": lo[1], "max": hi[0],
            "max_at": hi[1],
            "no_value": [k for k in POINTS if data[k].get(name) is None]}


def grade(data: dict, name: str, bound: float | None) -> str:
    if bound is None:
        return "none"
    valid = [data[k][name] for k in POINTS if data[k].get(name) is not None]
    missed = sum(v > bound for v in valid)
    invalid = len(POINTS) - len(valid)
    if invalid:
        result = f"{len(valid) - missed} valid passes, **{invalid} invalid points**"
        return f"{result}, **{missed} misses**" if missed else result
    if missed:
        return f"**MISSED at {missed}/{len(POINTS)}**"
    return f"met {len(valid)}/{len(POINTS)}"


def max_abs_diff(a: dict, b: dict, name: str) -> tuple[float | None, str | None]:
    pairs = ((abs(a[k][name] - b[k][name]), k) for k in POINTS
             if a[k].get(name) is not None and b[k].get(name) is not None)
    return max(pairs, default=(None, None))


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


def bracket_differences(table: dict, data: dict, sib: dict, probe: list) -> tuple[list, list]:
    """Compare sibling charge with valid probe runs, including the unforced run."""
    bracketed, unbracketed = [], []
    charges = {}
    for p in probe:
        if p.get("qkick_fc") is not None and output_high(p.get("dout_1k_end")):
            charges.setdefault(p["point"], []).append(p)
    for name, t in table.items():
        for k in t["points_above_tolerance"]:
            if (name == "qkick_fc" and k in charges
                    and data["kickback"][k].get(name) is not None):
                runs = charges[k]
                low = min(runs, key=lambda p: p["qkick_fc"])
                high = max(runs, key=lambda p: p["qkick_fc"])
                if low["qkick_fc"] <= sib[k][name] <= high["qkick_fc"]:
                    bracketed.append({"point": k, "here": data["kickback"][k][name],
                                      "sibling": sib[k][name], "probe_min": low["qkick_fc"],
                                      "probe_max": high["qkick_fc"],
                                      "min_tail_ic_v": low["tail_ic_v"],
                                      "max_tail_ic_v": high["tail_ic_v"]})
                    continue
            unbracketed.append(f"{name} {k}")
    return bracketed, unbracketed


def fmt(x: float | None) -> str:
    return "no value" if x is None else f"{x:.6g}"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        raise SystemExit(__doc__)
    campaign = Path(argv[0]).resolve()
    record = VERIF / "records" / f"{campaign.name}.md"
    if record.exists():
        raise SystemExit(f"{record} exists; records are append-only")

    env, dut, hashes, _ = load_campaign(campaign)
    probed, probe = verified_probe(campaign, env)
    data = {r: values(env[r]) for r in RUNS}
    ref = json.loads(REFERENCE.read_text())
    sib = sibling_values(ref)

    # Polarity: the main bench must decide correctly, the control must not.
    main_bad = decision_levels(data["regeneration"], first_low=True)
    control_as_main = decision_levels(data["regeneration_reversed"], first_low=True)
    control_mirror_bad = decision_levels(data["regeneration_reversed"], first_low=False)
    control_ok = (not control_mirror_bad and len(control_as_main) == 135
                  and env["regeneration_reversed"]["failed"] == 45)
    # Preserve the sibling comparison on its historical output screen. Only
    # independently qualified observations may enter the spec grades below.
    kick = {k: m.copy() for k, m in data["kickback"].items()}
    kick_gates = gate_kickback(kick)
    if any(m["qkick_fc"] is not None for m in kick.values()):
        check_calibration()
    screen_outputs(data["kickback"])
    screen_outputs(data["kickback_halfstep"])

    rows, table = [], {}
    for name, label, unit, run in QUANTITIES:
        here = data[run]
        half = data[run + "_halfstep"]
        tol, tol_at = max_abs_diff(here, half, name)
        diff, diff_at = max_abs_diff(here, sib, name)
        above = [k for k in POINTS if tol is None or here[k].get(name) is None
                 or abs(here[k][name] - sib[k][name]) > tol]
        table[name] = {"label": label, "unit": unit, "tolerance": tol,
                       "tolerance_at": tol_at, "max_abs_diff": diff,
                       "max_abs_diff_at": diff_at, "points_above_tolerance": above,
                       "here": span(here, name), "sibling": span(sib, name)}

    regen = data["regeneration"]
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

        rows.append({"row": row, "measurement": name, "min": s["min"],
                     "max": s["max"], "max_at": s["max_at"],
                     "invalid_points": s["no_value"],
                     "target": grade(run_data, name, target),
                     "stretch": grade(run_data, name, stretch)})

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
                "envelope_sha256": hashes[r]}

    readme_commit = subprocess.check_output(
        ["git", "-C", str(REPO), "log", "-1", "--format=%H", "--", "README.md"],
        text=True).strip()
    # The committed table being graded against, not the working copy.
    readme = subprocess.check_output(
        ["git", "-C", str(REPO), "show", f"{readme_commit}:README.md"])
    bracketed, unbracketed = bracket_differences(table, data, sib, probe)
    bound_flips = [k for k in POINTS
                   if kick[k].get("qkick_fc") is not None
                   and (kick[k]["qkick_fc"] > 25.0) != (sib[k]["qkick_fc"] > 25.0)]
    result = {
        "campaign": campaign.name,
        "dut_id": dut["id"],
        "dut_netlist_sha256": dut["sha256"],
        "dut_core": describe_core(dut["netlist"]),
        "tail_probe_deck_sha256": probed,
        "readme_sha256": hashlib.sha256(readme).hexdigest(),
        "readme_commit": readme_commit,
        "sibling_commit": ref["commit"],
        "provenance": {r: provenance(r) for r in RUNS},
        "polarity": {"main_wrong": main_bad, "control_wrong_against_main_gates":
                     len(control_as_main), "control_shows_opposite": control_ok,
                     "kickback_output_gates_failed": kick_gates},
        "comparison": table,
        "tail_probe_bracketed_differences": bracketed,
        "unbracketed_differences": unbracketed,
        "kickback_25fc_verdict_differs_from_sibling": bound_flips,
        "grades": rows,
    }
    (campaign / "comparison.json").write_text(json.dumps(result, indent=1) + "\n")

    out = [f"# Latch schematic baseline, campaign `{campaign.name}`", "",
           ("GENERATED by `sim/kltsim/compare.py`; append-only. Schematic only, "
           f"mismatch off, {result['dut_core']}: not evidence for a row "
           "of a laid-out circuit."), "",
           (f"- DUT `{dut['id']}` netlist sha256 `{dut['sha256']}`, read from the "
           "five simulated decks"),
           (f"- Tail probe deck: `{probed}`" if probed else
            "- Tail probe excluded because its deck hash was not recorded."),
           f"- Sibling `sg13g2-comparator` `{ref['commit']}`",
           (f"- Targets: the DRAFT table in `README.md` as last changed in "
           f"`{result['readme_commit']}`"),
           ("- Grid: tt/ff/ss/fs/sf x -40/27/125 C x 1.08/1.20/1.32 V = 45 points; "
           "supply and temperature verified as applied at every point"), "",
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
    out += ["", "Rows 9 and 10 require low outputs at 29 and 30 ns, a fresh rise by "
            "45 ns and a high output at 60 ns. Row 10 also requires both applied inputs "
            "within 2% at 30 ns and displacements from 29 to 60 ns. The sibling "
            "comparisons below are diagnostics screened only by final output.", ""]
    for r in rows:
        if r["invalid_points"]:
            points = ", ".join(f"`{k}`" for k in r["invalid_points"])
            out.extend([f"Invalid `{r['measurement']}` at {points}.", ""])
    out += [("Not measured here: offset, input-referred noise, area, layout "
            "signoff. The kickback waveform peak in mV is reported in the "
            "envelope and has no bound."), "",
            "## Decision polarity and control", "",
            (f"- Main bench: wrong or unresolved decisions: {len(main_bad)} of 135 "
            "(45 points x 3 overdrives)."),
            (f"- Control with vinp/vinn swapped, same gates: {len(control_as_main)} "
            "of 135 wrong; the envelope fails "
            f"{env['regeneration_reversed']['failed']}/45 points. Opposite output "
            f"at every point: **{'yes' if control_ok else 'NO'}**."),
            f"- Kickback bench output gates failed: {len(kick_gates)}.", "",
            "## Comparison with the sibling", "",
            ("Tolerance = largest change on this PDK when the time step is halved, "
            "over 45 points."), "",
            ("| Quantity | Unit | Here (min to max) | Sibling (min to max) | "
            "Tolerance | Largest difference | Points above tolerance | No value |"),
            "|---|---|---|---|---|---|---|---|"]
    for t in table.values():
        out.append(
            f"| {t['label']} | {t['unit']} | {fmt(t['here']['min'])} to "
            f"{fmt(t['here']['max'])} | {fmt(t['sibling']['min'])} to "
            f"{fmt(t['sibling']['max'])} | {fmt(t['tolerance'])} | "
            f"{fmt(t['max_abs_diff'])} at `{t['max_abs_diff_at']}` | "
            f"{len(t['points_above_tolerance'])} | {len(t['here']['no_value'])} |")
    out += ["", "## Differences above tolerance", "",
            (f"The tail probe brackets {len(bracketed)} sibling charge values. " if probed else
             "No tail readings identify this kickback deck. ")
            + f"There are {len(unbracketed)} unbracketed differences."
            + (f" {', '.join(unbracketed)}." if unbracketed else ""), ""]
    if bracketed:
        out += [
            ("`tail_probe.json` varies the starting voltage of branch A's `tail` "
            "node and measures the first-strobe charge. The range includes "
            "forced starts and the unforced run with a valid 1 kΩ output. "
            "The bracketed differences "
            "are consistent with sensitivity to tail initialization. Both "
            "campaigns lack measurements of the unforced starting voltage, "
            "so the cause remains open."), "",
            "| Point | Here (fC) | Sibling (fC) | Probe range (fC) | Tail settings at min and max (V) |",
            "|---|---|---|---|---|"]
    for d in bracketed:
        settings = ["unforced" if v is None else fmt(v)
                    for v in (d["min_tail_ic_v"], d["max_tail_ic_v"])]
        out.append(f"| `{d['point']}` | {fmt(d['here'])} | {fmt(d['sibling'])} | "
                   f"{fmt(d['probe_min'])} to {fmt(d['probe_max'])} | "
                   f"{settings[0]} and {settings[1]} |")
    out += ["", "Consequences:", "",
            "- The verdict against the 25 fC bound differs from the sibling's at: "
            + (", ".join(f"`{k}`" for k in bound_flips) or "no point")
            + (". Treat a pass at such a point as sensitive to the starting "
               "conditions when assessing margin." if bracketed else "."),
            ("- The probe samples a finite set of starting voltages. " if probed else "- ")
            + f"The largest diagnostic charge on the campaign grid is at `{table['qkick_fc']['here']['max_at']}`.",
            "- Kickback bench output gates failed at "
            + (", ".join(f"`{g}`" for g in kick_gates) or "no point")
            + (". `tail_probe.json` shows the gates at each starting voltage. " if probed else ". ")
            + ("The regeneration bench decides correctly at all 45 points." if not main_bad
               else f"The regeneration bench fails its output gates at {', '.join(main_bad)}.")]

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
    return 1 if unbracketed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
