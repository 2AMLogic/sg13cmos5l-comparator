#!/usr/bin/env python3
"""Build and grade the array-source campaign under the consumer's bench note.

    python3 sim/kltsim/array_note.py build sim/array-source-kickback/campaigns/<id>
    python3 sim/kltsim/array_note.py grade sim/array-source-kickback/campaigns/<id>

``build`` writes six ``klt sim`` requests into the campaign directory:

* ``array``              R5 and R6 on the DUT of ``sim/dut.json``: 20 arms,
                         45 PVT points x 2 source sizes x 3 common modes
* ``array_halfstep``     the same at half the maximum time step
* ``array_r9``           R9 on the same DUT and grid, one arm
* ``array_r9_halfstep``  the same at half the maximum time step
* ``array_control``      the stand-in in place of every R5 and R6 DUT;
                         3 supplies x 6 cases = 18 units
* ``array_r9_control``   three stand-in loads on the R9 fixture, 18 units

``grade`` reads their envelopes and writes ``results.json`` and
``sim/array-source-kickback/records/<id>.md``. Definitions:
``spec/decision-records/0007-array-source-bench-note.md``. The first
campaign keeps its own builder and grader (``array_kickback.py``).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "sim"))

from harness import dut as dut_mod

from kltsim import array_kickback as ak
from kltsim.build import batch_settings

EXPERIMENT = ak.EXPERIMENT
COMMON = HERE / "benches" / "array_note.common.spice"
CONTROL_DUT = HERE / "benches" / "array_note.control_dut.spice"
RECORD = "spec/decision-records/0007-array-source-bench-note.md"

PROCESSES, SUPPLIES, TEMPERATURES = ak.PROCESSES, ak.SUPPLIES, ak.TEMPERATURES
SOURCES_PF, COMMON_MODES, CASES = ak.SOURCES_PF, ak.COMMON_MODES, ak.CASES
A_TOP = ak.A_TOP
full_overdrive = ak.full_overdrive
t = ak.t


def first_step(vdd: float) -> float:
    """The first DAC step a*VDD/2: the largest history a near-zero trial of
    the other sign can follow in the consumer's binary search."""
    return 0.5 * A_TOP * vdd


def history(h: int, vdd: float, vcm: float) -> float:
    return first_step(vdd) if h else full_overdrive(vdd, vcm)


# ---- times of the R5 and R6 deck, ns ---------------------------------------
T1, T2, T0 = ak.T1, ak.T2, ak.T0
T_HOLD, T_EVAL_END, T_LAST, T_CAPTURE = ak.T_HOLD, ak.T_EVAL_END, ak.T_LAST, ak.T_CAPTURE
T_FALL_END = T_EVAL_END + 0.1         # the last falling ramp ends, 18.85 ns
TRAN = "2p 19.9n 0 4p"
TRAN_HALF = "2p 19.9n 0 2p"

# ---- times of the R9 deck, ns ----------------------------------------------
#: readings E0..E9, 1 ns apart. E1 is 6.15 ns after the last falling ramp ends.
T_R9 = [24.0 + k for k in range(10)]
R9_EARLY_NS = 0.4                     # the shorter dwell: this much before E_k
#: source level of each pin (in units of d9 above the common mode) at E0..E9.
#: A ramp of 0.1 ns starts 0.1 ns after E1..E7.
R9_LEVELS = {"p": [1, 1, -1, 1, 1, 0, -1, 0, 1, 1],
             "n": [-1, -1, 1, -1, 1, 0, -1, 0, 1, 1]}
#: span -> (reading before, reading after) of the downward and the upward pass
R9_SPANS = {
    "antiphase": {"p": [(1, 2), (2, 3)], "n": [(2, 3), (1, 2)]},   # (down, up)
    "same": {"p": [(4, 6), (6, 8)], "n": [(4, 6), (6, 8)]},
    "same_upper": {"p": [(4, 5), (7, 8)], "n": [(4, 5), (7, 8)]},
    "same_lower": {"p": [(5, 6), (6, 7)], "n": [(5, 6), (6, 7)]},
}
TRAN_R9 = "2p 33.1n 0 4p"
TRAN_R9_HALF = "2p 33.1n 0 2p"

# ---- arms ------------------------------------------------------------------
X = {"s": 1e-4, "b": 0.1}
LEVEL = {"s": "0.1 mV", "b": "100 mV"}
SIGN = {"p": 1, "m": -1}
HIST = {0: "full overdrive", 1: "first step"}
AFTER = {0: "after full overdrive", 1: "after the first step"}


def _arms() -> tuple[dict, dict, dict]:
    arms, r5, r6 = {}, {}, {}
    for h in HIST:
        for lvl in X:                       # R5: positive next trial
            name = f"{'a' if lvl == 's' else 'b'}{h}"
            arms[name] = {"src": name, "clk": "clk", "rise": 3, "s2": True, "trim": True,
                          "lvl": lvl, "sign": 1, "hist": h}
            r5[name] = (lvl, h)
    for h in HIST:
        for lvl in X:
            for sg, sign in SIGN.items():
                pair = f"{lvl}{sg}{h}"
                base = {"lvl": lvl, "sign": sign, "hist": h, "src": f"n{pair}"}
                arms[f"n{pair}"] = {**base, "clk": "clkb", "rise": 2, "s2": False, "trim": True}
                arms[f"w{pair}"] = {**base, "clk": "clk", "rise": 3, "s2": True, "trim": False}
                r6[pair] = (f"w{pair}", f"n{pair}", lvl, sign, h)
    return arms, r5, r6


#: arm -> its sources (``src`` is the trimmed arm that owns them), clock,
#: index of the graded rise on that clock, whether the strobe one period
#: earlier reaches it, whether its sources are trimmed, level, sign, history
ARMS, R5_ARMS, R6_PAIRS = _arms()
R9_ARMS = {False: ["c"], True: ["c", "k", "u"]}   # control: linear, split, slow

# ---- control: what the stand-in injects ------------------------------------
CTL_IP, CTL_IN, CTL_S2 = ak.CTL_IP, ak.CTL_IN, ak.CTL_S2
CTL_HIST_SCALE = {0: 1.0, 1: 0.5}     # the first-step arms get half the pulse
CTL_CKP, CTL_CKN = ak.CTL_CKP, ak.CTL_CKN        # arm c: 50 / 80 fF
CTL_SPLIT_BASE, CTL_SPLIT_EXTRA = 40e-15, 100e-15  # arm k: 40 fF and 140 fF
CTL_SLOW_R, CTL_SLOW_C = 50e3, 200e-15           # arm u: 10 ns, behind 50 fF
CTL_TOLERANCE = ak.CTL_TOLERANCE
RS_OHM = ak.RS_OHM

LIMIT_R5_MV, LIMIT_R9_FF, LIMIT_R8_UV = ak.LIMIT_R5_MV, ak.LIMIT_R9_FF, ak.LIMIT_R8_UV


def control_params(arm: str) -> str:
    if arm == "c":
        return f"ckp={CTL_CKP} ckn={CTL_CKN}"
    if arm == "k":      # vinp: 140 fF above the common mode; vinn: 140 fF below
        return (f"ckp={CTL_SPLIT_BASE} ckn={CTL_SPLIT_BASE} khp={CTL_SPLIT_EXTRA} "
                f"kln={CTL_SPLIT_EXTRA} vsplit={{dut_vcm}}")
    if arm == "u":
        return f"ckp={CTL_CKP} ckn={CTL_CKN} rsl={CTL_SLOW_R} csl={CTL_SLOW_C}"
    cfg = ARMS[arm]
    scale = cfg["sign"] * CTL_HIST_SCALE[cfg["hist"]]
    out = f"ip={scale * CTL_IP:.6g} in={scale * CTL_IN:.6g}"
    return out + (f" s2={CTL_S2}" if cfg["s2"] and not cfg["trim"] else "")


# ---- decks -----------------------------------------------------------------

def _dut(arm: str, clk: str, control: bool) -> list[str]:
    cell = f"ctl_dut {control_params(arm)}" if control else "comparator_dut"
    return [f"ib_{arm} vdd ib_{arm}_n dc {{dut_ib}}",
            f"X_{arm} {arm}_p {arm}_n {clk} ib_{arm}_n dout_{arm} doutb_{arm} vdd 0 {cell}",
            f"Co_{arm} dout_{arm} 0 {{cout}}",
            f"Cob_{arm} doutb_{arm} 0 {{cout}}"]


def _probes(arm: str) -> list[str]:
    cfg = ARMS[arm]
    up, down = ("dout", "doutb") if cfg["sign"] > 0 else ("doutb", "dout")
    out = [f"Be_{arm} e_{arm} 0 v = 'v({arm}_p)-v({arm}_n)-v(p_{cfg['src']})'",
           f"Byp_{arm} yp_{arm} 0 v = 'v({up}_{arm})/v(vdd)'",
           f"Bym_{arm} ym_{arm} 0 v = 'v({down}_{arm})/v(vdd)'"]
    if cfg["trim"]:
        out += [f"Br_{arm}_{pin} r_{arm}_{pin} 0 v = 'v(s_{arm}_{pin})-v(t_{arm}_{pin})'"
                for pin in "pn"]
    return out


def _trimmed(arm: str) -> list[str]:
    cfg = ARMS[arm]
    x = "{x_small}" if cfg["lvl"] == "s" else "{x_big}"
    return [f"Bp_{arm} p_{arm} 0 v = '-({cfg['sign']})*v(vh{cfg['hist']})*v(u1)*(1-v(u2)) "
            f"+ ({cfg['sign']})*{x}*v(u2)'",
            f"Xs_{arm} {arm}_p {arm}_n p_{arm} cm cal win t_{arm}_p t_{arm}_n "
            f"s_{arm}_p s_{arm}_n q_{arm}_p q_{arm}_n trimmed"]


def r56_circuit(control: bool) -> str:
    """The arm blocks of the R5 and R6 deck, after the common header."""
    out = [COMMON.read_text()]
    for arm, (lvl, h) in R5_ARMS.items():
        out += ["", f"* ---- {arm}: R5, +{LEVEL[lvl]} after -{HIST[h]} ----",
                *_trimmed(arm), *_dut(arm, "clk", control), *_probes(arm),
                f"Bg_{arm} g_{arm} 0 v = 'max(u(0.5-v(yp_{arm})), u(v(ym_{arm})-0.5))'"]
        for pin in "pn":
            out += [f"Xh_{arm}_{pin} {arm}_{pin} win h_{arm}_{pin} hold",
                    f"Bu_{arm}_{pin} u_{arm}_{pin} 0 v = 'v({arm}_{pin})-v(h_{arm}_{pin})'",
                    f"Bgu_{arm}_{pin} gu_{arm}_{pin} 0 v = 'v(g_{arm})*v(u_{arm}_{pin})'",
                    f"Bgq_{arm}_{pin} gq_{arm}_{pin} 0 v = 'v(g_{arm})*v(q_{arm}_{pin})'",
                    f"Bset_{arm}_{pin} set_{arm}_{pin} 0 v = 'v({arm}_{pin})-v(t_{arm}_{pin})'"]
    for pair, (w, n, lvl, sign, h) in R6_PAIRS.items():
        s = "+" if sign > 0 else "-"
        o = "-" if sign > 0 else "+"
        out += ["", f"* ---- {n} / {w}: R6, {s}{LEVEL[lvl]} after {o}{HIST[h]}; "
                f"{w} hangs on the sources of {n} and is not trimmed ----",
                *_trimmed(n), *_dut(n, "clkb", control), *_probes(n),
                f"Xfp_{w} {w}_p s_{n}_p q_{w}_p win pinfix",
                f"Xfn_{w} {w}_n s_{n}_n q_{w}_n win pinfix",
                *_dut(w, "clk", control), *_probes(w),
                f"Br6_{pair} r6_{pair} 0 v = "
                f"'(v({w}_p)-v({w}_n))-(v({n}_p)-v({n}_n))'"]
    pins = " ".join(f"v({arm}_{pin})={{dut_vcm}}" for arm in ARMS for pin in "pn")
    out += ["", "* ---- initial conditions: every pin, and nothing else ----", f".ic {pins}", ""]
    return "\n".join(out)


def _pwl(levels: list[int]) -> str:
    points = [f"0 {levels[0]}"]
    for k in range(1, len(levels)):
        if levels[k] != levels[k - 1]:
            points += [f"{t(T_R9[k - 1] + 0.1)} {levels[k - 1]}", f"{t(T_R9[k - 1] + 0.2)} {levels[k]}"]
    return "pwl(" + " ".join(points) + ")"


def r9_circuit(control: bool) -> str:
    """The R9 deck: open-loop steps of each pin, clock low after S1 to S3."""
    out = [COMMON.read_text(),
           "* ---- R9: each source steps between cm - d9, cm and cm + d9 ----",
           "* reading       E0    E1    E2         E3         E4       E5      E6      E7      E8      E9",
           "* ns            24    25    26         27         28       29      30      31      32      33",
           "* step before   idle  idle  antiphase  antiphase  n alone  same    same    same    same    idle",
           "* vinp source   +1    +1    -1         +1         +1       0       -1      0       +1      +1",
           "* vinn source   -1    -1    +1         -1         +1       0       -1      0       +1      +1",
           f"vcpu cpu 0 {_pwl(R9_LEVELS['p'])}", f"vcnu cnu 0 {_pwl(R9_LEVELS['n'])}",
           "Bscp scp 0 v = 'v(cm)+{d9}*v(cpu)'", "Bscn scn 0 v = 'v(cm)+{d9}*v(cnu)'"]
    arms = R9_ARMS[control]
    for arm in arms:
        out += ["", f"* ---- {arm} ----",
                f"Xfp_{arm} {arm}_p scp q_{arm}_p win9 pinfix",
                f"Xfn_{arm} {arm}_n scn q_{arm}_n win9 pinfix",
                *_dut(arm, "clk", control),
                f"Byp_{arm} yp_{arm} 0 v = 'v(dout_{arm})/v(vdd)'"]
    pins = " ".join(f"v({arm}_p)={{dut_vcm+d9}} v({arm}_n)={{dut_vcm-d9}}" for arm in arms)
    out += ["", "* ---- initial conditions: every pin, and nothing else ----", f".ic {pins}", ""]
    return "\n".join(out)


def pin_elements(circuit: str) -> dict[str, list[str]]:
    """Top-level elements with a terminal on each DUT input pin, by pin node."""
    pins: dict[str, list[str]] = {}
    for line in circuit.splitlines():
        m = re.match(r"^X_(\w+)\s+(\S+)\s+(\S+)\s.*\b(comparator_dut|ctl_dut\b.*)$", line)
        if m:
            pins[m.group(2)] = []
            pins[m.group(3)] = []
    for line in circuit.splitlines():
        tokens = line.split()
        if not tokens or tokens[0][0] in "*.":
            continue
        name = tokens[0]
        nodes = tokens[1:-1] if name[0].lower() == "x" else tokens[1:3]
        for node in nodes:
            if node in pins:
                pins[node].append(name)
    return pins


# ---- measurement cards -----------------------------------------------------

def _adder(out: list[dict]):
    def add(name: str, body: str, unit: str, unreached: bool = False) -> None:
        card = {"name": name, "spice": f".meas tran {name} {body}", "unit": unit}
        if unreached:
            card["on_unreached"] = "null"
        out.append(card)
    return add


def _corner_cards(add) -> None:
    add("vdd_meas", "find v(vdd) at=1n", "V")
    add("temp_meas", "find v(tcheck) at=1n", "C")
    add("vcm_meas", "find v(cm) at=1n", "V")
    add("cs_pf", "find v(cspf) at=1n", "pF")
    add("vh0", "find v(vh0) at=1n", "V")
    add("vh1", "find v(vh1) at=1n", "V")


def r56_cards() -> list[dict]:
    """The cards of the R5 and R6 deck. The control keeps every one of them."""
    out: list[dict] = []
    add = _adder(out)
    hold = f"from={t(T_HOLD)} to={t(T_EVAL_END)}"
    strobe = f"from={t(T0)} to={t(T_EVAL_END)}"
    _corner_cards(add)
    add("cal_hold_max", f"max v(cal) {hold}", "V")
    for arm, cfg in ARMS.items():
        prog = f"p_{cfg['src']}"
        if cfg["trim"]:
            add(f"{arm}_prog", f"find v({prog}) at={t(T0)}", "V")
            add(f"{arm}_prog_max", f"max v({prog}) {hold}", "V")
            add(f"{arm}_prog_min", f"min v({prog}) {hold}", "V")
            add(f"{arm}_prog_pre", f"find v({prog}) at={t(T2)}", "V")
            for pin in "pn":
                add(f"{arm}_trim{pin}_max", f"max v(r_{arm}_{pin}) {hold}", "V")
                add(f"{arm}_trim{pin}_min", f"min v(r_{arm}_{pin}) {hold}", "V")
        add(f"{arm}_err_pre", f"find v(e_{arm}) at={t(T2)}", "V")
        add(f"{arm}_err_t0", f"find v(e_{arm}) at={t(T0)}", "V")
        add(f"{arm}_err_cap", f"find v(e_{arm}) at={t(T_CAPTURE)}", "V")
        add(f"{arm}_yp_s1", f"find v(yp_{arm}) at={t(T1 + 3.12)}", "V/V")
        add(f"{arm}_yp_pre", f"find v(yp_{arm}) at={t(T2 + 3.12)}", "V/V")
        add(f"{arm}_yp_m1", f"find v(yp_{arm}) at={t(T0 - 1.0)}", "V/V")
        add(f"{arm}_yp_t0", f"find v(yp_{arm}) at={t(T0)}", "V/V")
        add(f"{arm}_ym_t0", f"find v(ym_{arm}) at={t(T0)}", "V/V")
        add(f"{arm}_yp_end", f"find v(yp_{arm}) at={t(T_LAST)}", "V/V")
        add(f"{arm}_ym_end", f"find v(ym_{arm}) at={t(T_LAST)}", "V/V")
        trig = f"trig v({cfg['clk']}n) val=0.5 rise={cfg['rise']}"
        add(f"{arm}_td", f"{trig} targ v(yp_{arm}) val=0.5 rise=1 td={t(T0)}", "s", True)
        add(f"{arm}_tdb", f"{trig} targ v(ym_{arm}) val=0.5 fall=1 td={t(T0)}", "s", True)
        if cfg["s2"]:
            for node in ("lp", "ln"):
                add(f"{arm}_{node}_fresh", f"find v(x_{arm}.x1.{node}) at={t(T2)}", "V")
                add(f"{arm}_{node}_pre", f"find v(x_{arm}.x1.{node}) at={t(T2 + 3.1)}", "V")
        if not cfg["trim"]:     # the arm whose next decision may change
            for node in ("lp", "ln"):
                add(f"{arm}_{node}_end", f"find v(x_{arm}.x1.{node}) at={t(T_LAST)}", "V")
    for arm in R5_ARMS:
        for pin in "pn":
            add(f"{arm}_set{pin}_t0", f"find v(set_{arm}_{pin}) at={t(T0)}", "V")
            add(f"{arm}_own{pin}_t0", f"find v(u_{arm}_{pin}) at={t(T0)}", "V")
            for probe, label in ((f"gu_{arm}_{pin}", "gdep"), (f"u_{arm}_{pin}", "udep"),
                                 (f"gq_{arm}_{pin}", "gq"), (f"q_{arm}_{pin}", "uq")):
                add(f"{arm}_{label}{pin}_max", f"max v({probe}) {strobe}", "V")
                add(f"{arm}_{label}{pin}_min", f"min v({probe}) {strobe}", "V")
            for bound in ("max", "min"):    # the reset edge: reported, not graded
                add(f"{arm}_rdep{pin}_{bound}", f"{bound} v(u_{arm}_{pin}) "
                    f"from={t(T_EVAL_END)} to={t(T_EVAL_END + 1.0)}", "V")
    for pair in R6_PAIRS:
        add(f"r6_{pair}_pre", f"find v(r6_{pair}) at={t(T2)}", "V")
        add(f"r6_{pair}_t0", f"find v(r6_{pair}) at={t(T0)}", "V")
        add(f"r6_{pair}_cap", f"find v(r6_{pair}) at={t(T_CAPTURE)}", "V")
    return out


def r9_cards(control: bool) -> list[dict]:
    out: list[dict] = []
    add = _adder(out)
    _corner_cards(add)
    for arm in R9_ARMS[control]:
        add(f"{arm}_yp_end", f"find v(yp_{arm}) at={t(T_LAST)}", "V/V")
        for k, at in enumerate(T_R9):
            for pin in "pn":
                add(f"{arm}_v{pin}_{k}", f"find v({arm}_{pin}) at={t(at)}", "V")
                add(f"{arm}_q{pin}_{k}", f"find v(q_{arm}_{pin}) at={t(at)}", "V")
                if 1 <= k <= 8:   # the endpoints of the graded and reported spans
                    early = t(at - R9_EARLY_NS)
                    add(f"{arm}_v{pin}_early_{k}", f"find v({arm}_{pin}) at={early}", "V")
                    add(f"{arm}_q{pin}_early_{k}", f"find v(q_{arm}_{pin}) at={early}", "V")
                    add(f"{arm}_i{pin}_{k}", f"find i(v.xf{pin}_{arm}.vk) at={t(at)}", "A")
    return out


# ---- requests --------------------------------------------------------------

#: run -> (deck, control, tran arguments, per-unit timeout, batch jobs)
RUNS = {
    "array_control": ("r56", True, TRAN, 300, 1),
    "array_r9_control": ("r9", True, TRAN_R9, 300, 1),
    # One unit of the 20-arm deck took 117 s on a worker host at the nominal
    # point. Two and three jobs keep each inside the fleet's one-hour ceiling
    # on a 16-vCPU instance. More jobs cost more than they save: every launch
    # is several minutes of client CPU on a dispatch host (LAUNCH_TIMEOUT_S).
    "array": ("r56", False, TRAN, 900, 2),
    "array_r9": ("r9", False, TRAN_R9, 300, 1),
    "array_halfstep": ("r56", False, TRAN_HALF, 1800, 3),
    "array_r9_halfstep": ("r9", False, TRAN_R9_HALF, 600, 1),
}
DUT_RUNS = [run for run, spec in RUNS.items() if not spec[1]]
#: How long one fleet launch command may run (klt's ``batch.launch_timeout_s``,
#: default 900 s). On a dispatch host whose step is held to one CPU core, 15
#: launches started together all ran past 900 s and none reached the fleet.
#: The field is not part of the request digest.
LAUNCH_TIMEOUT_S = 3600


def body_for(name: str, dut: dut_mod.Dut) -> str:
    deck, control, *_ = RUNS[name]
    circuit = r56_circuit(control) if deck == "r56" else r9_circuit(control)
    head = [f"* {name} -- GENERATED by sim/kltsim/array_note.py; do not edit"]
    if control:
        return "\n".join([*head, "* CONTROL: sim/kltsim/benches/array_note.control_dut.spice "
                          "replaces every DUT", "", *dut.param_lines(), "",
                          CONTROL_DUT.read_text(), circuit])
    return "\n".join([*head, f"* DUT sim/dut.json id={dut.dut_id} sha256={dut.netlist_sha256}",
                      "", *dut.param_lines(), "", dut.netlist_bytes.decode(), circuit])


def request_for(name: str) -> dict:
    deck, control, tran, timeout_s, hosts = RUNS[name]
    models, options = batch_settings(timeout_s=timeout_s)
    request = {
        "engine": "ngspice",
        "netlist": f"{name}.body.spice",
        "netlist_source": "schematic",
        "backend": "batch",
        "models": models,
        "corners": {
            "process": ["mos_tt"] if control else [f"mos_{p}" for p in PROCESSES],
            "supply_v": {"vsup": SUPPLIES},
            "temperature_c": [27] if control else TEMPERATURES,
            "params": {"cs": [c * 1e-12 for c, _ in CASES],
                       "dut_vcm": [v for _, v in CASES]},
        },
        "analysis": {"kind": "tran", "args": tran},
        "measurements": r56_cards() if deck == "r56" else r9_cards(control),
        "options": options,
        "batch": {"launch_timeout_s": LAUNCH_TIMEOUT_S},
    }
    if hosts > 1:
        request["remote"] = {"hosts": hosts}
    return request


def build(outdir: Path) -> int:
    if (outdir / "results.json").exists():
        raise SystemExit(f"{outdir} is already graded. Build in a new campaign directory.")
    outdir.mkdir(parents=True, exist_ok=True)
    dut = dut_mod.load()
    for name in RUNS:
        (outdir / f"{name}.body.spice").write_text(body_for(name, dut))
        (outdir / f"{name}.request.json").write_text(
            json.dumps(request_for(name), indent=2) + "\n")
        print(outdir / f"{name}.request.json")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("build", "grade"):
        raise SystemExit(__doc__)
    if argv[0] == "build":
        return build(Path(argv[1]))
    from kltsim import array_note_grade
    return array_note_grade.grade(Path(argv[1]).resolve())


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
