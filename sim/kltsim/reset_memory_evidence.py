"""Check an R7 run against the production bench and its batch workers."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from kltsim import reset_memory as rm
from kltsim.array_grade import request_identity, requested_corners, unit_key


def batch_jobs(campaign: Path, run: str, remote: dict) -> dict[str, dict]:
    """The final fleet can omit jobs collected before a resume.

    Keep the final report authoritative for jobs it names. Only fill earlier
    jobs from their collected records, never from a list of submitted IDs.
    """
    fleet = remote.get("fleet")
    if fleet is None:
        fleet = [remote] if remote.get("job_id") else []
    jobs = {}
    for job in fleet:
        if not job or job.get("state") in ("submitted", "unlaunched"):
            continue
        job_id = job.get("job_id")
        if not job_id or job_id in jobs:
            raise SystemExit(f"{run}: missing or duplicate batch job ID")
        jobs[job_id] = job

    history = campaign / "artifacts" / run / "batch-run-history.json"
    if history.is_file():
        seen = set()
        for entry in json.loads(history.read_text())["jobs"]:
            job = entry.get("record")
            if not job or not entry.get("launched"):
                continue
            job_id = entry.get("job_id")
            if not job_id or job_id != job.get("job_id") or job_id in seen:
                raise SystemExit(f"{run}: inconsistent batch job history")
            seen.add(job_id)
            jobs.setdefault(job_id, job)
    return jobs


def check_envelope(campaign: Path, run: str, request: dict, digest: str, envelope: dict) -> list[str]:
    """Tie each successful corner to its exact axes and a stamped worker."""
    env = envelope.get("environment") or {}
    if env.get("netlist_sha256") != digest:
        raise SystemExit(f"{run}: netlist does not match the envelope")
    if env.get("request_identity") != request_identity(request):
        raise SystemExit(f"{run}: request identity does not match the envelope")
    if (env.get("engine") != request["engine"] or env.get("netlist_source") != "schematic"
            or (env.get("backend") or {}).get("resolved") != "batch"
            or env.get("engine_host") != "worker"):
        raise SystemExit(f"{run}: expected a schematic ngspice run on batch workers")

    # The measurement identity excludes the grid and backend. Resumed
    # reports describe the whole run here, while --collect-partial includes
    # unlaunched corners as placeholders in corner_count.
    remaining = requested_corners(request)
    remote = env.get("remote") or {}
    summary = remote.get("run") or {}
    if (summary.get("total_units", envelope.get("corner_count")) != len(remaining)
            or summary.get("declared_hosts", rm.HOSTS[run]) != rm.HOSTS[run]):
        raise SystemExit(f"{run}: batch run does not match the requested grid")
    jobs = batch_jobs(campaign, run, remote)
    pin = json.loads((rm.REPO / "sim" / "pdk.json").read_text())
    stamp = {"variant": pin["pdk"], "stamp_text": f"store:{pin['revision']}",
             "stamp_sha256": request["models"]["pdk_expect"]["stamp_sha256"],
             "stamp_scheme": "store-version-sha256", "stamp_scope": "executed"}
    assigned = {}
    cards = {card["name"] for card in request["measurements"]}
    for corner in envelope.get("corners", []):
        try:
            key = unit_key(corner)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise SystemExit(f"{run}: incomplete corner identity") from exc
        expected = remaining.pop(key, None)
        if expected is None:
            raise SystemExit(f"{run}: duplicate or unexpected corner {key}")
        if any(corner.get(k) != v for k, v in expected.items()) or corner.get("monte_carlo"):
            raise SystemExit(f"{run}: {key} corner ID or axes mismatch")
        if corner.get("status") != "pass":
            continue  # failed and unlaunched units are withheld individually
        job_id = corner.get("job_id")
        if job_id not in assigned:
            job = jobs.get(job_id, {})
            if (job.get("provider") != "aws-batch-fleet" or job.get("state") != "done"
                    or str(job.get("exit_code")) != "0"):
                raise SystemExit(f"{run}: {key} has no completed batch worker job")
            if job.get("runner_netlist_closure") != [{"sha256": digest}]:
                raise SystemExit(f"{run}: {job_id} worker netlist does not match the body")
            pdk = (job.get("worker_environment") or {}).get("pdk") or {}
            for field, value in stamp.items():
                if pdk.get(field) != value:
                    raise SystemExit(f"{run}: {job_id} worker PDK {field} mismatch")
            assigned[job_id] = set(job.get("corner_ids") or [])
        if corner["corner_id"] not in assigned[job_id]:
            raise SystemExit(f"{run}: {key} not assigned to worker {job_id}")
        names = [m.get("name") for m in corner.get("measurements") or []]
        if len(set(names)) != len(names) or not set(names) <= cards:
            raise SystemExit(f"{run}: duplicate or unexpected measurements at {key}")
    return list(assigned)


def validate(campaign: Path, run: str, envelope: dict) -> list[str]:
    """A body or measurement identity alone cannot distinguish a pilot."""
    histories = rm.RUNS[run]
    try:
        request = json.loads((campaign / f"{run}.request.json").read_text())
        body = (campaign / f"{run}.body.spice").read_bytes()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"{run}: cannot read campaign inputs ({exc})") from exc
    if request != rm.request_for(run, histories, rm.HOSTS[run]):
        raise SystemExit(f"{run}: request does not match the production batch bench")
    if body != rm.body_for(run, histories, rm.dut_mod.load()).encode():
        raise SystemExit(f"{run}: netlist does not match the bench and bound DUT")
    return check_envelope(campaign, run, request, hashlib.sha256(body).hexdigest(), envelope)
