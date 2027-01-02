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


def check_envelope(campaign: Path, run: str, request: dict, digest: str, envelope: dict,
                   *, require_complete: bool = False) -> list[str]:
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
    count = len(remaining)
    remote = env.get("remote") or {}
    summary = remote.get("run") or {}
    if (summary.get("total_units", envelope.get("corner_count")) != count
            or summary.get("declared_hosts", rm.HOSTS[run]) != rm.HOSTS[run]):
        raise SystemExit(f"{run}: batch run does not match the requested grid")
    corners = envelope.get("corners") or []
    # Grading can withhold individual missing units. A successful resume
    # must account for every one, including shards collected on earlier passes.
    if require_complete and (
            envelope.get("status") != "pass" or envelope.get("corner_count") != count
            or envelope.get("passed") != count or len(corners) != count
            or any(envelope.get(k) for k in ("failed", "errored", "inconclusive"))
            or remote.get("unfinished_shards") or summary.get("complete") is not True
            or summary.get("completed_units") != count
            or any(c.get("status") != "pass" or c.get("engine_exit_code") != 0 for c in corners)):
        raise SystemExit(f"{run}: incomplete batch report, expected {count} successful corners")
    jobs = batch_jobs(campaign, run, remote)
    pin = json.loads((rm.REPO / "sim" / "pdk.json").read_text())
    stamp = {"variant": pin["pdk"], "stamp_text": f"store:{pin['revision']}",
             "stamp_sha256": request["models"]["pdk_expect"]["stamp_sha256"],
             "stamp_scheme": "store-version-sha256", "stamp_scope": "executed"}
    assigned = {}
    cards = {card["name"] for card in request["measurements"]}
    for corner in corners:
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


def campaign_inputs(campaign: Path, run: str) -> tuple[dict, bytes]:
    try:
        request = json.loads((campaign / f"{run}.request.json").read_text())
        body = (campaign / f"{run}.body.spice").read_bytes()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"{run}: cannot read campaign inputs ({exc})") from exc
    return request, body


def validate(campaign: Path, run: str, envelope: dict) -> list[str]:
    """A body or measurement identity alone cannot distinguish a pilot."""
    histories = rm.RUNS[run]
    request, body = campaign_inputs(campaign, run)
    if request != rm.request_for(run, histories, rm.HOSTS[run]):
        raise SystemExit(f"{run}: request does not match the production batch bench")
    if body != rm.body_for(run, histories, rm.dut_mod.load()).encode():
        raise SystemExit(f"{run}: netlist does not match the bench and bound DUT")
    return check_envelope(campaign, run, request, hashlib.sha256(body).hexdigest(), envelope)


def capacity_codes(member: dict) -> list[str]:
    """A launch refusal has error.code. A collected report can have refused_codes."""
    codes = member.get("refused_codes", [])
    error = member.get("error")
    if not isinstance(codes, list) or (error is not None and not isinstance(error, dict)):
        raise SystemExit("Malformed batch refusal")
    if error is not None:
        codes = [*codes, error.get("code")]
    if not codes or any(c not in ("batch_no_capacity", "batch_concurrency_cap") for c in codes):
        raise SystemExit(f"{member['request']}: failure was not solely a capacity refusal")
    return codes


def check_summary(summary: dict, client_exit: int) -> None:
    """Accept a clean pass or a failure explained entirely by capacity refusals."""
    expected = {f"{run}.request.json": f"artifacts/{run}/report.json" for run in rm.RUNS}
    members = summary.get("requests") if isinstance(summary, dict) else None
    if (not isinstance(members, list) or len(members) != len(expected)
            or summary.get("request_count", len(members)) != len(members)
            or summary.get("status") != ("error" if client_exit else "pass")
            or summary.get("interrupted") or summary.get("dry_run") or summary.get("error") is not None):
        raise SystemExit("Incomplete or inconsistent batch set summary")

    # The aggregate codes omit interruptions and errors without a code.
    # Account for both requests before allowing another submission.
    codes = set()
    failures = 0
    for member in members:
        name = member.get("request") if isinstance(member, dict) else None
        if not isinstance(name, str) or name not in expected:
            raise SystemExit("Unexpected or duplicate batch request")
        if member.get("interrupted"):
            raise SystemExit(f"{name}: client interrupted")
        report = expected.pop(name)
        status, exit_code = member.get("status"), member.get("exit_code")
        if type(exit_code) is not int:
            raise SystemExit(f"{name}: missing or invalid client exit")
        if status == "pass" and exit_code == 0:
            if (member.get("report") != report or member.get("error") is not None
                    or member.get("refused_codes")):
                raise SystemExit(f"{name}: inconsistent completion summary")
            continue
        if status != "error" or exit_code not in (1, 4) or member.get("report") not in (None, report):
            raise SystemExit(f"{name}: inconsistent failure summary")
        codes.update(capacity_codes(member))
        failures += 1

    # klt returns the largest member exit and the sorted union of refusal codes.
    if (max(m["exit_code"] for m in members) != client_exit
            or summary.get("refused", failures) != failures
            or summary.get("refused_codes", []) != sorted(codes)):
        raise SystemExit("Batch set summary disagrees with its requests")


def check_resume(campaign: Path, summary: dict) -> None:
    """Require this invocation and both on-disk reports to show completion."""
    check_summary(summary, 0)

    for run in rm.RUNS:
        request, body = campaign_inputs(campaign, run)
        report = campaign / "artifacts" / run / "report.json"
        try:
            envelope = json.loads(report.read_bytes())
        except (OSError, ValueError) as exc:
            raise SystemExit(f"{run}: cannot verify resume ({exc})") from exc
        check_envelope(campaign, run, request, hashlib.sha256(body).hexdigest(), envelope,
                       require_complete=True)
