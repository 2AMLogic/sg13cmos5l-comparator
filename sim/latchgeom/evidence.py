"""Verify a sizing experiment before using any of its measurements."""

import hashlib
import math
from pathlib import Path

from harness import dut
from kltsim import build, compare, topology, topology_report


def run(directory: Path, name: str, expected: str) -> tuple[dict, str]:
    """Match the result to the exact main or control deck rebuilt for this leg."""
    path = directory / f"{name}.envelope.json"
    env, digest = topology_report.load(path)
    if not env or not env.get("corners"):
        raise ValueError(f"{path}: missing results")
    deck = (directory / f"{name}.body.spice").read_bytes()
    if hashlib.sha256(deck).hexdigest() != env["environment"].get("netlist_sha256"):
        raise ValueError(f"{path}: result from another deck")
    if deck != expected.encode():
        raise ValueError(f"{path}: deck differs from the expected sizing leg or control")
    return env, digest


def samples(env: dict) -> dict[str, dict[int, dict]]:
    """Check the applied corner and identify each trial exactly once."""
    out = {}
    for c in env["corners"]:
        compare.bare_process(c)
        point = topology_report.point(c).replace("_mismatch/", "/")
        readings = topology_report.values(c)
        if len(readings) != len(c["measurements"]):
            raise ValueError(f"{point}: duplicate measurement")
        for probe, want in (("vdd_meas", c["supply_v"]["vsup"]), ("temp_meas", c["temperature_c"])):
            value = readings.get(probe)
            if value is None or not math.isfinite(value) or not math.isclose(value, want, abs_tol=1e-5):
                raise ValueError(f"{point}: unverified {probe}")
        index = c["monte_carlo"]["sample_index"]
        rows = out.setdefault(point, {})
        if index in rows:
            raise ValueError(f"{point}: duplicate sample index {index}")
        if type(index) is not int or index < 0 or not c["corner_id"].endswith(f"/mc{index}"):
            raise ValueError(f"{point}: invalid sample index {index}")
        rows[index] = readings
    return out


def trials(env: dict, units: list[dict], count: int, seed: int) -> dict:
    """Require the requested points, parameters, seed and full sample sets."""
    mc = env["environment"]["monte_carlo"]
    if mc["seed"] != seed or mc["n"] != count:
        raise ValueError("unexpected trial count or seed")
    rows = samples(env)
    for c in env["corners"]:
        unit = {k: c[k] for k in ("process", "temperature_c", "supply_v")}
        if c.get("params"):
            unit["params"] = c["params"]
        if unit not in units:
            raise ValueError(f"unexpected corner or parameters: {unit}")
    if len(rows) != len(units) or any(set(row) != set(range(count)) for row in rows.values()):
        raise ValueError("incomplete trial set")
    return rows


def require_readings(run: str, rows: dict, probes: list[str]) -> None:
    """A control passes only on evidence: every probe of every trial, finite."""
    for point, draws in rows.items():
        for index, readings in draws.items():
            lost = [p for p in probes
                    if readings.get(p) is None or not math.isfinite(readings[p])]
            if lost:
                raise ValueError(f"{run} {point} mc{index}: no reading of {', '.join(lost)}")


def noise_runs(path: Path, binding: dut.Dut) -> tuple[dict, dict, str]:
    """Check the expected netlist, ladder, source allocation and control scale."""
    allocation = topology.allocation_for(binding)
    rungs = [0.0, 1.0, -1.0, 0.2, -0.2, 0.5, -0.5]
    envs, hashes = {}, {}
    for name in ("noise", "noise_zero", "noise_activity"):
        scale = 0.0 if name == "noise_zero" else 1.0
        expected = topology.noise_body(name, binding, allocation, rungs, scale)
        envs[name], hashes[name] = run(path, name, expected)
        count = topology.N_PILOT + topology.N_GRADE if name == "noise" else 4
        request = topology.noise_request(name, topology.THREE, allocation, rungs, count)
        build.check_identity(name, envs[name], request)
        rows = trials(envs[name], request["corners"]["units"], count, topology.SEED)
        if name != "noise":  # reduce_noise withholds the value of an incomplete grading trial
            require_readings(name, rows, [m["name"] for m in request["measurements"]])
    return envs, hashes, f"DUT id={binding.dut_id} sha256={binding.netlist_sha256}"
