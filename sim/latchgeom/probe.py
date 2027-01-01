#!/usr/bin/env python3
"""One-corner local probe of a finger plan on the regeneration bench.

    python3 sim/latchgeom/probe.py <out> <process> <temp> <supply> NG=.. [NG=..]

Debug probe only (one corner, local backend). ``NAME=ng`` overrides the
plan's finger count for that device; devices not named keep design/geometry.py.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from design import geometry as geo  # noqa: E402
from harness import dut as dut_mod  # noqa: E402
from kltsim import build as bench  # noqa: E402


def main(argv: list[str]) -> int:
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    process, temp, supply = argv[1], float(argv[2]), float(argv[3])
    for override in argv[4:]:
        name, ng = override.split("=")
        geo.FINGERS[name] = int(ng)
    dut = dut_mod.load()
    text, _ = geo.apply(dut.netlist_bytes.decode(), True, True)
    spec = json.loads((bench.HERE / "benches" / "regeneration.measurements.json").read_text())
    pin = json.loads((REPO / "sim" / "pdk.json").read_text())
    body = "\n".join([f"* probe", *dut.param_lines(), "", text,
                      (bench.HERE / "benches" / "regeneration.circuit.spice").read_text()])
    (out / "probe.body.spice").write_text(body)
    request = {"engine": "ngspice", "netlist": "probe.body.spice", "backend": "local",
               "models": {"pdk": pin["pdk"], "lib": pin["model_lib"]},
               "corners": {"units": [{"process": f"mos_{process}", "temperature_c": temp,
                                      "supply_v": {"vsup": supply, "vsupa": supply}}]},
               "analysis": {"kind": "tran", "args": bench.STEP},
               "measurements": spec["measurements"],
               "options": {"timeout_s": 120, "osdi_preload": [{"pdk_relative": r} for r in pin["osdi_preload"]]}}
    (out / "probe.request.json").write_text(json.dumps(request, indent=1))
    subprocess.run(["klt", "sim", "probe.request.json", "--backend", "local", "--max-workers", "1",
                    "--timeout-s", "120", "-o", "probe", "--report-out", "probe.json"],
                   cwd=out, stdout=subprocess.DEVNULL, check=False)
    e = json.loads((out / "probe.json").read_text())
    m = {x["name"]: x.get("value") for x in e["corners"][0]["measurements"]}
    print(f"{process}/{temp}/{supply:.2f} td50={m['td_od50_ns']:.4f} td1={m['td_od1_ns']:.4f} "
          f"td01={m['td_od01_ns']:.4f} tau={m['tau_ps']:.1f} end50={m['dout_od50_end']:.2f} "
          f"end01={m['dout_od01_end']:.2f} fingers={dict(geo.FINGERS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
