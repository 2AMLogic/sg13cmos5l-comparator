#!/usr/bin/env python3
"""Build and grade the SAR ADC array-source kickback campaign (R5, R6, R9).

    python3 sim/kltsim/array_kickback.py build sim/array-source-kickback/campaigns/<id>
    python3 sim/kltsim/array_kickback.py grade sim/array-source-kickback/campaigns/<id>

``build`` writes three ``klt sim`` requests into the campaign directory:

* ``array``          the DUT of ``sim/dut.json``; 45 PVT points x 2 source
                     sizes x 3 common modes = 270 units
* ``array_halfstep`` the same at half the maximum time step
* ``array_control``  the stand-in of ``benches/array_kickback.control_dut.spice``
                     in place of every DUT; 3 supplies x 6 cases = 18 units

``grade`` reads their envelopes and writes ``results.json`` and
``sim/array-source-kickback/records/<id>.md``. It refuses to overwrite a
record. Definitions and limits:
``spec/decision-records/0004-array-source-kickback-definitions.md``.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "sim"))

from harness import dut as dut_mod  # noqa: E402

EXPERIMENT = REPO / "sim" / "array-source-kickback"
BENCH = HERE / "benches" / "array_kickback.circuit.spice"
CONTROL_DUT = HERE / "benches" / "array_kickback.control_dut.spice"

PROCESSES = ["tt", "ff", "ss", "sf", "fs"]
SUPPLIES = [1.08, 1.2, 1.32]
TEMPERATURES = [-40, 27, 125]
SOURCES_PF = [10.15, 12.0]
COMMON_MODES = [0.5, 0.6, 0.7]
#: the (source size, common mode) cases, zipped on ``corners.params``
CASES = [(c, v) for c in SOURCES_PF for v in COMMON_MODES]

# ---- times of the bench, ns (benches/array_kickback.circuit.spice) ---------
T1, T2, T0 = 3.125, 9.375, 15.625    # start of each rising clock ramp
T_HOLD = T0 - 1.0                     # trim off and sources still from here
T_EVAL_END = T0 + 3.125               # the falling ramp starts
T_LAST = T0 + 3.12                    # last sample of an evaluation phase
T_CAPTURE = T0 + 0.05 + 2.0           # 2.0 ns after the 50 % point of the rise
T_R9 = [20.0, 21.0, 22.0, 23.0, 24.0, 25.0, 26.0, 27.0]
TRAN = "2p 27.1n 0 4p"
# A 1 ps print step makes ngspice crawl on this deck; only the cap is halved.
TRAN_HALF = "2p 27.1n 0 2p"

#: arm -> programme node, clock probe, index of the graded rise on that clock,
#: whether S2 reaches it, whether its sources are trimmed
ARMS = {
    "a": {"prog": "pa", "clk": "clkn", "rise": 3, "s2": True, "trim": True, "x": 1e-4},
    "b": {"prog": "pb", "clk": "clkn", "rise": 3, "s2": True, "trim": True, "x": 0.1},
    "ns": {"prog": "pns", "clk": "clkbn", "rise": 2, "s2": False, "trim": True, "x": 1e-4},
    "ws": {"prog": "pns", "clk": "clkn", "rise": 3, "s2": True, "trim": False, "x": 1e-4},
    "nb": {"prog": "pnb", "clk": "clkbn", "rise": 2, "s2": False, "trim": True, "x": 0.1},
    "wb": {"prog": "pnb", "clk": "clkn", "rise": 3, "s2": True, "trim": False, "x": 0.1},
}
R5_ARMS = {"a": "0.1 mV", "b": "100 mV"}
R6_PAIRS = {"s": ("ws", "ns", "0.1 mV"), "b": ("wb", "nb", "100 mV")}

# ---- control: what the stand-in injects (control_dut.spice) ----------------
CTL_IP, CTL_IN = 30e-6, -20e-6       # A into vinp / vinn, for 1 ns
CTL_S2 = 0.1                          # scale of the preceding-strobe pulse
CTL_CKP, CTL_CKN = 50e-15, 80e-15     # F on the R9 arm
CTL_PARAMS = {
    "a": f"ip={CTL_IP} in={CTL_IN}",
    "b": f"ip={CTL_IP} in={CTL_IN}",
    "ns": f"ip={CTL_IP} in={CTL_IN}",
    "nb": f"ip={CTL_IP} in={CTL_IN}",
    "ws": f"ip={CTL_IP} in={CTL_IN} s2={CTL_S2}",
    "wb": f"ip={CTL_IP} in={CTL_IN} s2={CTL_S2}",
    "c": f"ckp={CTL_CKP} ckn={CTL_CKN}",
}
CTL_TOLERANCE = 0.01                  # relative, every control quantity
RS_OHM = 200.0

LIMIT_R5_MV = 2.4
LIMIT_R9_FF = 100.0
LIMIT_R8_UV = {10.15: 80.0, 12.0: 70.0}   # applies to the R8 sum, graded in #26


A_TOP = 0.851827                      # the consumer's input-to-top-plate gain


def full_overdrive(vdd: float, vcm: float) -> float:
    """V_FS of DR-0004: a*VDD, held to what keeps both pins inside [0, VDD]."""
    return min(A_TOP * vdd, 2 * vcm, 2 * (vdd - vcm))


def t(ns: float) -> str:
    return f"{ns:.6g}n"


def measurement_cards(control: bool, *, settling: bool = True) -> list[dict]:
    """The ``.meas`` cards. The control drops only the two that read latch
    nodes inside the DUT, which the stand-in does not have."""
    out: list[dict] = []

    def add(name: str, body: str, unit: str, unreached: bool = False) -> None:
        card = {"name": name, "spice": f".meas tran {name} {body}", "unit": unit}
        if unreached:
            card["on_unreached"] = "null"
        out.append(card)

    hold = f"from={t(T_HOLD)} to={t(T_EVAL_END)}"
    strobe = f"from={t(T0)} to={t(T_EVAL_END)}"
    add("vdd_meas", "find v(vdd) at=1n", "V")
    add("temp_meas", "find v(tcheck) at=1n", "C")
    add("vcm_meas", "find v(cm) at=1n", "V")
    add("cs_pf", "find v(cspf) at=1n", "pF")
    add("vfs", "find v(vfs) at=1n", "V")
    add("cal_hold_max", f"max v(cal) {hold}", "V")
    for arm, cfg in ARMS.items():
        prog = cfg["prog"]
        add(f"{arm}_prog", f"find v({prog}) at={t(T0)}", "V")
        add(f"{arm}_prog_max", f"max v({prog}) {hold}", "V")
        add(f"{arm}_prog_min", f"min v({prog}) {hold}", "V")
        add(f"{arm}_prog_pre", f"find v({prog}) at={t(T2)}", "V")
        add(f"{arm}_err_pre", f"find v(e{arm}) at={t(T2)}", "V")
        add(f"{arm}_err_t0", f"find v(e{arm}) at={t(T0)}", "V")
        add(f"{arm}_err_cap", f"find v(e{arm}) at={t(T_CAPTURE)}", "V")
        if cfg["trim"]:
            for pin in "pn":
                add(f"{arm}_trim{pin}_max", f"max v(r{arm}_{pin}) {hold}", "V")
                add(f"{arm}_trim{pin}_min", f"min v(r{arm}_{pin}) {hold}", "V")
        add(f"{arm}_dout_s1", f"find v(dn{arm}) at={t(T1 + 3.12)}", "V/V")
        add(f"{arm}_dout_pre", f"find v(dn{arm}) at={t(T2 + 3.12)}", "V/V")
        add(f"{arm}_dout_m1", f"find v(dn{arm}) at={t(T0 - 1.0)}", "V/V")
        add(f"{arm}_dout_t0", f"find v(dn{arm}) at={t(T0)}", "V/V")
        add(f"{arm}_dout_end", f"find v(dn{arm}) at={t(T_LAST)}", "V/V")
        add(f"{arm}_doutb_t0", f"find v(db{arm}) at={t(T0)}", "V/V")
        add(f"{arm}_doutb_end", f"find v(db{arm}) at={t(T_LAST)}", "V/V")
        trig = f"trig v({cfg['clk']}) val=0.5 rise={cfg['rise']}"
        add(f"{arm}_td", f"{trig} targ v(dn{arm}) val=0.5 rise=1 td={t(T0)}",
            "s", unreached=True)
        add(f"{arm}_tdb", f"{trig} targ v(db{arm}) val=0.5 fall=1 td={t(T0)}",
            "s", unreached=True)
        if cfg["s2"] and not control:
            for node in ("lp", "ln"):
                add(f"{arm}_{node}_pre",
                    f"find v(x{arm}.x1.{node}) at={t(T2 + 3.1)}", "V")
    for arm in R5_ARMS:
        for pin in "pn":
            add(f"{arm}_dep{pin}_t0", f"find v(u{arm}{pin}) at={t(T0)}", "V")
            for probe, label in ((f"g{pin}{arm}", "gdep"), (f"u{arm}{pin}", "udep"),
                                 (f"gq{pin}{arm}", "gq"), (f"q{arm}{pin}", "uq")):
                add(f"{arm}_{label}{pin}_max", f"max v({probe}) {strobe}", "V")
                add(f"{arm}_{label}{pin}_min", f"min v({probe}) {strobe}", "V")
            for bound in ("max", "min"):    # the reset edge: reported, not graded
                add(f"{arm}_rdep{pin}_{bound}", f"{bound} v(u{arm}{pin}) "
                    f"from={t(T_EVAL_END)} to={t(T_EVAL_END + 1.0)}", "V")
    for pair in R6_PAIRS:
        add(f"r6{pair}_t0", f"find v(r6{pair}) at={t(T0)}", "V")
        add(f"r6{pair}_cap", f"find v(r6{pair}) at={t(T_CAPTURE)}", "V")
    add("c_dout_end", f"find v(dnc) at={t(T_LAST)}", "V/V")
    for k, at in enumerate(T_R9):
        for pin in "pn":
            add(f"c_v{pin}_{k}", f"find v(c{pin}) at={t(at)}", "V")
            add(f"c_q{pin}_{k}", f"find v(qc{pin}) at={t(at)}", "V")
            # Endpoints 1..6 bracket the four graded motions. Read the same
            # quantities 0.4 ns earlier and the fixture ammeter at the endpoint.
            # The original campaign lacks these cards and cannot establish R9.
            if settling and 1 <= k <= 6:
                add(f"c_v{pin}_early_{k}", f"find v(c{pin}) at={t(at - 0.4)}", "V")
                add(f"c_q{pin}_early_{k}", f"find v(qc{pin}) at={t(at - 0.4)}", "V")
                add(f"c_i{pin}_{k}", f"find i(v.xfc{pin}.vk) at={t(at)}", "A")
    return out


def control_circuit(circuit: str) -> str:
    """The bench with every DUT instance replaced by the stand-in."""
    for arm, params in CTL_PARAMS.items():
        circuit, count = re.subn(
            rf"^(X{arm}\s.*\s)comparator_dut\s*$", rf"\1ctl_dut {params}",
            circuit, flags=re.M)
        if count != 1:
            raise SystemExit(f"control: expected one DUT instance X{arm}, found {count}")
    if re.search(r"^X\w+\s.*\bcomparator_dut\s*$", circuit, flags=re.M):
        raise SystemExit("control: a DUT instance was left in place")
    return circuit


def pin_elements(circuit: str) -> dict[str, list[str]]:
    """Top-level elements on each DUT input pin, by pin node. Lets a test
    show that a pin meets its fixture and its DUT and nothing else."""
    pins: dict[str, list[str]] = {}
    for line in circuit.splitlines():
        m = re.match(r"^X(\w+)\s+(\S+)\s+(\S+)\s.*\bcomparator_dut\s*$", line)
        if m:
            pins[m.group(2)] = []
            pins[m.group(3)] = []
    for line in circuit.splitlines():
        tokens = line.split()
        if not tokens or tokens[0][0] in "*.":
            continue
        name = tokens[0]
        if name[0].lower() == "b":          # behavioural source: its two nodes
            nodes = tokens[1:3]
        elif name[0].lower() == "x":        # instance: every token but the last
            nodes = tokens[1:-1]
        else:
            nodes = tokens[1:3]
        for node in nodes:
            if node in pins:
                pins[node].append(name)
    return pins


def body_for(name: str, control: bool, dut: dut_mod.Dut) -> str:
    circuit = BENCH.read_text()
    if control:
        head = [f"* {name} -- GENERATED by sim/kltsim/array_kickback.py; do not edit",
                "* CONTROL: sim/kltsim/benches/array_kickback.control_dut.spice "
                "replaces every DUT", "", *dut.param_lines(), "",
                CONTROL_DUT.read_text()]
        return "\n".join([*head, control_circuit(circuit)])
    return "\n".join([
        f"* {name} -- GENERATED by sim/kltsim/array_kickback.py; do not edit",
        f"* DUT sim/dut.json id={dut.dut_id} sha256={dut.netlist_sha256}",
        "", *dut.param_lines(), "", dut.netlist_bytes.decode(), circuit])


def request_for(name: str, control: bool, tran: str, *, settling: bool = True) -> dict:
    pin = json.loads((REPO / "sim" / "pdk.json").read_text())
    corners = {
        "process": ["mos_tt"] if control else [f"mos_{p}" for p in PROCESSES],
        "supply_v": {"vsup": SUPPLIES},
        "temperature_c": [27] if control else TEMPERATURES,
        "params": {"cs": [c * 1e-12 for c, _ in CASES],
                   "dut_vcm": [v for _, v in CASES]},
    }
    request = {
        "engine": "ngspice",
        "netlist": f"{name}.body.spice",
        "netlist_source": "schematic",
        "backend": "batch",
        "models": {"pdk": pin["pdk"], "lib": pin["model_lib"]},
        "corners": corners,
        "analysis": {"kind": "tran", "args": tran},
        "measurements": measurement_cards(control, settling=settling),
        "options": {
            "timeout_s": 300,
            "keep_artifacts": True,
            "osdi_preload": [{"pdk_relative": rel} for rel in pin["osdi_preload"]],
        },
    }
    if not control:
        # 270 units of 20 to 60 s each: three jobs keep each well inside the
        # fleet's one-hour job ceiling.
        request["remote"] = {"hosts": 3}
    return request


RUNS = {
    "array": (False, TRAN),
    "array_halfstep": (False, TRAN_HALF),
    "array_control": (True, TRAN),
}


def build(outdir: Path) -> int:
    if (outdir / "results.json").exists():
        raise SystemExit(f"{outdir} is already graded. Build in a new campaign directory.")
    outdir.mkdir(parents=True, exist_ok=True)
    dut = dut_mod.load()
    for name, (control, tran) in RUNS.items():
        (outdir / f"{name}.body.spice").write_text(body_for(name, control, dut))
        request = request_for(name, control, tran)
        (outdir / f"{name}.request.json").write_text(json.dumps(request, indent=2) + "\n")
        print(outdir / f"{name}.request.json")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("build", "grade"):
        raise SystemExit(__doc__)
    if argv[0] == "build":
        return build(Path(argv[1]))
    from kltsim import array_grade
    return array_grade.grade(Path(argv[1]).resolve())


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
