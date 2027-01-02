#!/usr/bin/env python3
"""Measure first-strobe kickback charge versus initial tail voltage.

    source sim/env.sh
    python3 sim/kltsim/probe_tail.py sim/klt-corner-verification/campaigns/<id>

With the strobe low, leakage can influence the latch's ``tail`` voltage.
The sweep tests sensitivity without measuring either simulator's unforced
starting voltage.
This reruns single points of the campaign's kickback bench locally, with
``tail`` of the branch-A instance started at a given voltage (``.ic``), and
writes ``tail_probe.json`` into the campaign. One corner per run, so it stays
off the batch fleet.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kltsim import build

#: (process, temperature, supply) -> starting voltages; None = as the bench runs
PROBES = {
    ("ss", -40, 1.08): [None, 0.4, 0.56, 0.58, 0.6],
    ("ss", -40, 1.2): [None, 0.05, 0.4, 0.58, 0.6],
    ("ss", -40, 1.32): [None, 0.05, 0.4, 0.58, 0.6],
    ("sf", -40, 1.2): [None, 0.05, 0.4, 0.52],
    ("sf", -40, 1.32): [None, 0.4, 0.58, 0.6],
}


#: output gates of the bench's three instances (1k, floating small, floating big)
GATES = ("dout_1k_end", "dout_float_small_end", "dout_float_big_end")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        raise SystemExit(__doc__)
    campaign = Path(argv[0]).resolve()
    out_path = campaign / "tail_probe.json"
    if out_path.exists():
        raise SystemExit(f"{out_path} exists; records are append-only")
    body = (campaign / "kickback.body.spice").read_text()
    request = json.loads((campaign / "kickback.request.json").read_text())
    points = []
    with tempfile.TemporaryDirectory() as tmp:
        for (process, temp, supply), volts in PROBES.items():
            for i, v in enumerate(volts):
                name = f"{process}_{temp}_{supply:.2f}_{i}"
                ic = "" if v is None else f".ic v(xa.x1.tail)={v}\n"
                (Path(tmp) / f"{name}.body.spice").write_text(body + ic)
                single = build.local_probe(request, {
                    "process": [f"mos_{process}"],
                    "supply_v": {"vsup": [supply]},
                    "temperature_c": [temp],
                })
                single["netlist"] = f"{name}.body.spice"
                (Path(tmp) / f"{name}.request.json").write_text(json.dumps(single))
                # Exit status is nonzero whenever the kickback bound is missed.
                subprocess.run(
                    ["klt", "sim", f"{name}.request.json", "--backend", "local",
                     "--timeout-s", "90", "-o", name,
                     "--report-out", f"{name}.json"],
                    cwd=tmp, stdout=subprocess.DEVNULL, check=False)
                envelope = json.loads((Path(tmp) / f"{name}.json").read_text())
                corner = envelope["corners"][0]
                m = {x["name"]: x.get("value") for x in corner["measurements"]}
                if m.get("qkick_fc") is None:
                    raise SystemExit(f"{name}: no kickback charge")
                points.append({
                    "point": f"{process}/{temp}/{supply:.2f}", "tail_ic_v": v,
                    "qkick_fc": m["qkick_fc"],
                    **{g: m.get(g) for g in GATES},
                    "deck_sha256": hashlib.sha256(body.encode()).hexdigest(),
                    "engine_version": envelope["environment"]["engine_version"],
                })
                print(points[-1])
    out_path.write_text(json.dumps(points, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
