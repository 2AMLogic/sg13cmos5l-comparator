#!/usr/bin/env python3
"""Build the reset-memory (R7) threshold-search requests for ``klt sim``.

    python3 sim/kltsim/reset_memory.py build sim/reset-memory/campaigns/<id>
    python3 sim/kltsim/reset_memory.py grade sim/reset-memory/campaigns/<id>

Definitions: ``spec/decision-records/0008-reset-memory-definitions.md``.

Every probe is its own ``comparator_dut`` instance that starts from the
operating point, so two probes of one history differ in their programmed level
and in nothing else. Each pin meets ``C_s`` in series with ``R_s`` and an
ideal source, and nothing else (no helper, no switch).

A history has six probes. Two *finders* at fixed levels run first. While
their latch is still in its linear phase the deck samples ``lp - ln`` of both
at one instant and extrapolates to the level that would give zero. Four
*bracket* probes, one clock period later on their own instances, are
programmed around that estimate. The estimate only places them: the bracket
reported is read from the decisions of the probes, ordered by the pin voltage
each one measured.

``build`` writes two requests:

* ``memory``  reference, negative and positive history, and the positive
              history with an internal node pulled down at the end of reset
              and released by the probed strobe; 45 PVT
              points x 2 source sizes x 3 common modes = 270 units
* ``long``    nominal reference repeat, delayed reference and both signs
              after a long reset; the same 270

``grade`` reads their envelopes and writes ``results.json`` and the record
``sim/reset-memory/records/<id>.md``. It refuses to overwrite either file.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness import dut as dut_mod

REPO = dut_mod.REPO_ROOT
EXPERIMENT = REPO / "sim" / "reset-memory"

PROCESSES = ["tt", "ff", "ss", "sf", "fs"]
SUPPLIES = [1.08, 1.2, 1.32]
TEMPERATURES = [-40, 27, 125]
SOURCES_PF = [10.15, 12.0]
COMMON_MODES = [0.5, 0.6, 0.7]
#: the (source size, common mode) cases, zipped on ``corners.params``
CASES = [(c, v) for c in SOURCES_PF for v in COMMON_MODES]

A_TOP = 0.851827            # the consumer's input-to-top-plate gain
RS_OHM = 200.0
COUT_F = 10e-15

# ---- the strobe, ns --------------------------------------------------------
PERIOD = 6.25
HIGH = 3.125                # between the starts of the rising and falling ramps
EDGE = 0.1
T_S1 = 3.125                # start of the initialising rising ramp, group A
T_S2 = T_S1 + PERIOD        # start of the preceding strobe's ramp
T_S3 = T_S2 + PERIOD        # start of the probed ramp (t0), nominal reset
LEAD = 3.0                  # a source step starts this long before a ramp
STILL = 1.0                 # the trim is off, sources still, from here on
CAPTURE = 3.12              # the decision is read this long after t0
HOLD = HIGH + EDGE + 1.0    # the held output is read this long after t0
TRACK_END = 3.1             # the finder sample window closes here

# ---- the search, volts -----------------------------------------------------
FINDER_LEVELS = (-20e-6, 20e-6)
BRACKET_OFFSETS = (-2e-6, -0.5e-6, 0.5e-6, 2e-6)
EST_CLAMP = 2e-3
TRACK_LEVEL = 0.75          # finder sample: latch common mode / VDD
MAX_WIDTH_UV = 4.0          # DR-0008: a wider graded bracket gives no value

# ---- the deliberate disturbance -------------------------------------------
DISTURB_A = 150e-6           # drawn from np of the probed instance during reset only
DISTURB_LEAD = 0.3          # on this long before t0, after the trim has stopped
DISTURB_RAMP = 0.01         # each current ramp; the second one ends at t0
LONG_PERIODS = 5            # extra clock-low periods before the probe

#: bracket levels of the disturbed history, as multiples of its estimate. The
#: shift ranges from tens of uV to about 1 mV over the corners, so fixed offsets
#: around an extrapolated estimate would miss it where it is large.
DISTURB_SCALES = (1.5, 1.2, 0.8, 0.5)

#: history -> sign of the preceding decision (0: no preceding strobe), extra
#: reset periods, disturbance current
HISTORIES = {
    "ref": {"s2": 0, "long": 0, "idis": 0.0},
    "neg": {"s2": -1, "long": 0, "idis": 0.0},
    "pos": {"s2": +1, "long": 0, "idis": 0.0},
    "dis": {"s2": +1, "long": 0, "idis": DISTURB_A},
    "lref": {"s2": 0, "long": LONG_PERIODS, "idis": 0.0},
    "lneg": {"s2": -1, "long": LONG_PERIODS, "idis": 0.0},
    "lpos": {"s2": +1, "long": LONG_PERIODS, "idis": 0.0},
}
RUNS = {
    "memory": ["ref", "neg", "pos", "dis"],
    "long": ["ref", "lref", "lneg", "lpos"],
}
TSTEP_PS, TMAX_PS = 2, 10
RELTOL = 1e-5


def full_overdrive(vdd: float, vcm: float) -> float:
    """V_FO = min(a*VDD, 2*VCM, 2*(VDD - VCM))."""
    return min(A_TOP * vdd, 2 * vcm, 2 * (vdd - vcm))


def arms(history: str) -> list[dict]:
    """The six probes of a history: name, group (0 finder, 1 bracket), level."""
    out = []
    for k, level in enumerate(FINDER_LEVELS):
        out.append({"name": f"{history}f{k}", "history": history, "group": 0,
                    "level": level, "offset": None})
    for k, offset in enumerate(BRACKET_OFFSETS):
        scale = 1.0
        if HISTORIES[history]["idis"]:
            scale, offset = DISTURB_SCALES[k], 0.0
        out.append({"name": f"{history}b{k}", "history": history, "group": 1,
                    "level": None, "offset": offset, "scale": scale})
    return out


def times(history: str, group: int) -> dict[str, float]:
    """Ramp starts of an arm, ns. Group 1 runs one period after group 0."""
    base = group * PERIOD
    t0 = base + T_S3 + HISTORIES[history]["long"] * PERIOD
    return {"base": base, "s1": base + T_S1, "s2": base + T_S2, "t0": t0}


def t(ns: float) -> str:
    return f"{ns:.6g}n"


def pwl(points: list[tuple[float, float]]) -> str:
    return "pwl(" + " ".join(f"{t(a)} {b:g}" for a, b in points) + ")"


def clock(ramps: list[float]) -> str:
    points = [(0.0, 0.0)]
    for start in ramps:
        points += [(start, 0), (start + EDGE, 1), (start + HIGH, 1), (start + HIGH + EDGE, 0)]
    return pwl(points)


def step(at: float, width: float = 0.05) -> str:
    return pwl([(0, 0), (at, 0), (at + width, 1)])


def disturb_gate(t0: float) -> str:
    """One pulse inside the reset before ``t0``. It is zero from ``t0`` on.

    The probed strobe then runs under the same conditions as in the undisturbed
    history, so a threshold shift can only come from state left by the reset.
    """
    on, ramp = t0 - DISTURB_LEAD, DISTURB_RAMP
    return pwl([(0, 0), (on, 0), (on + ramp, 1), (t0 - ramp, 1), (t0, 0)])


def window(start: float, end: float, edge: float = 0.01) -> str:
    return pwl([(0, 0), (start - edge, 0), (start, 1), (end, 1), (end + edge, 0)])


HEADER = """\
* ---- bench: reset_memory (SAR ADC profile, R7) ---------------------------
* GENERATED by sim/kltsim/reset_memory.py. Definitions:
* spec/decision-records/0008-reset-memory-definitions.md
*
* SOURCE, per pin:  pin -- C_s -- R_s (200 ohm) -- ideal source. Nothing
* else touches a pin. Pin voltages are set by .ic. While `cal` is high the
* ideal source adds the integral of (target - pin) (100 ps loop), through
* R_s and C_s only. `cal` is low and the source still from 1 ns before each
* rising clock ramp until the next programme step, after that strobe falls.

.options reltol=@RELTOL@ vntol=1e-10 abstol=1e-15 chgtol=1e-18

.param cs=10.15p
.param rs=200
.param cout=10f
.param a_top=0.851827
.param gtrim=0.01
.param gtrack=0.2

vsup vdd 0 dc 1.2
vcm  cm  0 dc {dut_vcm}
Bvfo vfo 0 v = 'min({a_top}*v(vdd), 2*min(v(cm), v(vdd)-v(cm)))'

.subckt pinsrc pin tgt cal src
Cs  pin m {cs}
Rs  m src {rs}
Bi  0 r i = 'v(cal)*{gtrim}*(v(tgt)-v(pin))'
Cr  r 0 1p
Rr  r 0 1e12
Bs  src 0 v = 'v(tgt)+v(r)'
.ends

* track and hold of a latch differential: follows while trk = 1
.subckt thold a b trk out
Bt  0 out i = 'v(trk)*{gtrack}*(v(a)-v(b)-v(out))'
Ct  out 0 1p
Rt  out 0 1e12
.ends

Btchk tcheck 0 v = 'temper'
Bcsp  cspf   0 v = '{cs}*1e12'
"""


def circuit(histories: list[str]) -> str:
    lines = [HEADER.replace("@RELTOL@", f"{RELTOL:g}")]
    schedules = sorted({(h, g) for h in histories for g in (0, 1)},
                       key=lambda hg: (histories.index(hg[0]), hg[1]))
    for history, group in schedules:
        cfg, tm = HISTORIES[history], times(history, group)
        tag = f"{history}{group}"
        ramps = [tm["s1"]] + ([tm["s2"]] if cfg["s2"] else []) + [tm["t0"]]
        cal = [(0.0, 0.0)]
        for ramp in (tm["s1"], tm["s2"], tm["t0"]):
            start = tm["base"] + 0.2 if ramp == tm["s1"] else ramp - LEAD
            end = ramp - STILL
            cal += [(start, 0), (start + 0.01, 1), (end - 0.1, 1), (end, 0)]
        lines += [
            f"* ---- schedule {tag}: S1 {tm['s1']:g} ns, "
            + (f"S2 {tm['s2']:g} ns, " if cfg["s2"] else "no S2, ")
            + f"t0 {tm['t0']:g} ns",
            f"vck{tag} cku{tag} 0 {clock(ramps)}",
            f"Bck{tag} ck{tag} 0 v = 'v(cku{tag})*v(vdd)'",
            f"Bckn{tag} ckn{tag} 0 v = 'v(ck{tag})/v(vdd)'",
            f"vu1{tag} u1{tag} 0 {step(tm['base'] + 0.2)}",
            f"vu2{tag} u2{tag} 0 {step(tm['s2'] - LEAD)}",
            f"vu3{tag} u3{tag} 0 {step(tm['t0'] - LEAD)}",
            f"vcal{tag} cal{tag} 0 {pwl(cal)}",
        ]
        if cfg["idis"]:
            lines.append(f"vud{tag} ud{tag} 0 {disturb_gate(tm['t0'])}")
        lines.append("")
    for history in histories:
        cfg = HISTORIES[history]
        # the level held through the S2 slot: the preceding decision's sign,
        # or, with no preceding strobe, the initialising level unchanged
        s2_level = cfg["s2"] if cfg["s2"] else -1
        f0, f1 = f"{history}f0", f"{history}f1"
        tm = times(history, 0)
        lo, hi = FINDER_LEVELS
        lines += [
            f"* ---- history {history}: finder sample and estimate",
            f"vwf{history} wf{history} 0 {window(tm['t0'], tm['t0'] + TRACK_END)}",
            (f"Btrk{history} trk{history} 0 v = 'v(wf{history})*u(0.5*(v(x{f0}.x1.lp)"
             f"+v(x{f0}.x1.ln))-{TRACK_LEVEL}*v(vdd))'"),
            f"Xth{history}0 x{f0}.x1.lp x{f0}.x1.ln trk{history} sh{history}0 thold",
            f"Xth{history}1 x{f1}.x1.lp x{f1}.x1.ln trk{history} sh{history}1 thold",
            f"Bden{history} den{history} 0 v = 'v(sh{history}1)-v(sh{history}0)'",
            f"Bok{history} ok{history} 0 v = 'u(abs(v(den{history}))-1e-7)'",
            (f"Best{history} est{history} 0 v = 'v(ok{history})*max(-{EST_CLAMP}, "
             f"min({EST_CLAMP}, {lo} - v(sh{history}0)*{hi - lo}"
             f"/(v(den{history})+1-v(ok{history}))))'"),
            "",
        ]
        for arm in arms(history):
            n, tag = arm["name"], f"{history}{arm['group']}"
            level = (f"{arm['level']}" if arm["level"] is not None
                     else f"({arm['scale']:g}*v(est{history})+({arm['offset']}))")
            lines += [
                (f"Bp{n} p{n} 0 v = '-v(vfo)*v(u1{tag})*(1-v(u2{tag})) "
                 f"+ ({s2_level})*v(vfo)*v(u2{tag})*(1-v(u3{tag})) "
                 f"+ {level}*v(u3{tag})'"),
                f"Btp{n} tp{n} 0 v = 'v(cm)+0.5*v(p{n})'",
                f"Btn{n} tn{n} 0 v = 'v(cm)-0.5*v(p{n})'",
                f"Xsp{n} {n}p tp{n} cal{tag} sp{n} pinsrc",
                f"Xsn{n} {n}n tn{n} cal{tag} sn{n} pinsrc",
                f"ib{n} vdd ib{n}_n dc {{dut_ib}}",
                f"X{n} {n}p {n}n ck{tag} ib{n}_n do{n} dob{n} vdd 0 comparator_dut",
                f"Co{n} do{n} 0 {{cout}}",
                f"Cob{n} dob{n} 0 {{cout}}",
                f".ic v({n}p)={{dut_vcm}} v({n}n)={{dut_vcm}}",
                f"Bd{n} d{n} 0 v = 'v({n}p)-v({n}n)'",
                f"Bsep{n} sep{n} 0 v = 'abs(v(x{n}.x1.lp)-v(x{n}.x1.ln))/v(vdd)'",
            ]
            if cfg["idis"]:
                lines.append(f"Bdis{n} x{n}.x1.np 0 i = '{cfg['idis']}*v(ud{tag})'")
            lines.append("")
    return "\n".join(lines)


def measurement_cards(histories: list[str]) -> list[dict]:
    out: list[dict] = []

    def add(name: str, body: str, unit: str, unreached: bool = False) -> None:
        card = {"name": name, "spice": f".meas tran {name} {body}", "unit": unit}
        if unreached:
            card["on_unreached"] = "null"
        out.append(card)

    add("vdd_meas", "find v(vdd) at=1n", "V")
    add("temp_meas", "find v(tcheck) at=1n", "C")
    add("vcm_meas", "find v(cm) at=1n", "V")
    add("cs_pf", "find v(cspf) at=1n", "pF")
    add("vfo", "find v(vfo) at=1n", "V")
    for history in histories:
        cfg = HISTORIES[history]
        ta, tb = times(history, 0), times(history, 1)
        for group in (0, 1):
            # the clock each probe of this schedule receives, read in the run
            tag, pulses = f"{history}{group}", 3 if cfg["s2"] else 2
            ck = f"v(ckn{tag})"
            add(f"ck{tag}_max", f"max v(ck{tag}) from=0 to={t(tstop(histories))}", "V")
            add(f"ck{tag}_min", f"min v(ck{tag}) from=0 to={t(tstop(histories))}", "V")
            add(f"ck{tag}_rise", f"trig {ck} val=0.1 rise={pulses} targ {ck} val=0.9 "
                f"rise={pulses}", "s")
            add(f"ck{tag}_fall", f"trig {ck} val=0.9 fall={pulses} targ {ck} val=0.1 "
                f"fall={pulses}", "s")
            add(f"ck{tag}_high", f"trig {ck} val=0.5 rise={pulses} targ {ck} val=0.5 "
                f"fall={pulses}", "s")
            add(f"ck{tag}_space", f"trig {ck} val=0.5 rise={pulses - 1} targ {ck} val=0.5 "
                f"rise={pulses}", "s")
            add(f"ck{tag}_low", f"trig {ck} val=0.5 fall={pulses - 1} targ {ck} val=0.5 "
                f"rise={pulses}", "s")
        for k in (0, 1):
            add(f"{history}_sh{k}", f"find v(sh{history}{k}) at={t(ta['t0'] + CAPTURE)}", "V")
        add(f"{history}_est", f"find v(est{history}) at={t(tb['t0'] - LEAD)}", "V")
        add(f"{history}_est_max", f"max v(est{history}) from={t(tb['t0'] - LEAD)} "
            f"to={t(tb['t0'] + HIGH)}", "V")
        add(f"{history}_est_min", f"min v(est{history}) from={t(tb['t0'] - LEAD)} "
            f"to={t(tb['t0'] + HIGH)}", "V")
        add(f"{history}_ttrk", f"when v(trk{history})=0.5 fall=1 td={t(ta['t0'])}",
            "s", unreached=True)
        for arm in arms(history):
            n, tag = arm["name"], f"{history}{arm['group']}"
            tm = times(history, arm["group"])
            t0, s1, s2 = tm["t0"], tm["s1"], tm["s2"]
            lp, ln = f"v(x{n}.x1.lp)", f"v(x{n}.x1.ln)"
            add(f"{n}_d_t0", f"find v(d{n}) at={t(t0)}", "V")
            add(f"{n}_d_still", f"find v(d{n}) at={t(t0 - STILL)}", "V")
            add(f"{n}_prog", f"find v(p{n}) at={t(t0)}", "V")
            add(f"{n}_vp_t0", f"find v({n}p) at={t(t0)}", "V")
            add(f"{n}_vn_t0", f"find v({n}n) at={t(t0)}", "V")
            add(f"{n}_lp_t0", f"find {lp} at={t(t0)}", "V")
            add(f"{n}_ln_t0", f"find {ln} at={t(t0)}", "V")
            add(f"{n}_lp_cap", f"find {lp} at={t(t0 + CAPTURE)}", "V")
            add(f"{n}_ln_cap", f"find {ln} at={t(t0 + CAPTURE)}", "V")
            add(f"{n}_do_cap", f"find v(do{n}) at={t(t0 + CAPTURE)}", "V")
            add(f"{n}_dob_cap", f"find v(dob{n}) at={t(t0 + CAPTURE)}", "V")
            add(f"{n}_do_hold", f"find v(do{n}) at={t(t0 + HOLD)}", "V")
            add(f"{n}_dob_hold", f"find v(dob{n}) at={t(t0 + HOLD)}", "V")
            add(f"{n}_do_t0", f"find v(do{n}) at={t(t0)}", "V")
            add(f"{n}_dob_t0", f"find v(dob{n}) at={t(t0)}", "V")
            add(f"{n}_lp_s1", f"find {lp} at={t(s1 + CAPTURE)}", "V")
            add(f"{n}_ln_s1", f"find {ln} at={t(s1 + CAPTURE)}", "V")
            add(f"{n}_do_s1", f"find v(do{n}) at={t(s1 + CAPTURE)}", "V")
            add(f"{n}_dob_s1", f"find v(dob{n}) at={t(s1 + CAPTURE)}", "V")
            add(f"{n}_d_s1", f"find v(d{n}) at={t(s1)}", "V")
            add(f"{n}_vp_s1", f"find v({n}p) at={t(s1)}", "V")
            add(f"{n}_vn_s1", f"find v({n}n) at={t(s1)}", "V")
            add(f"{n}_tres", f"when v(sep{n})=0.5 rise=1 td={t(t0)}", "s", unreached=True)
            add(f"{n}_cal_max", f"max v(cal{tag}) from={t(t0 - STILL)} to={t(t0 + HIGH)}", "V")
            for pin in "pn":
                for bound in ("max", "min"):
                    add(f"{n}_s{pin}_{bound}", f"{bound} v(s{pin}{n}) "
                        f"from={t(t0 - STILL)} to={t(t0 + HIGH)}", "V")
            if cfg["s2"]:
                add(f"{n}_d_s2", f"find v(d{n}) at={t(s2)}", "V")
                add(f"{n}_vp_s2", f"find v({n}p) at={t(s2)}", "V")
                add(f"{n}_vn_s2", f"find v({n}n) at={t(s2)}", "V")
                add(f"{n}_lp_pre_s2", f"find {lp} at={t(s2)}", "V")
                add(f"{n}_ln_pre_s2", f"find {ln} at={t(s2)}", "V")
                add(f"{n}_do_pre_s2", f"find v(do{n}) at={t(s2)}", "V")
                add(f"{n}_dob_pre_s2", f"find v(dob{n}) at={t(s2)}", "V")
                add(f"{n}_lp_s2", f"find {lp} at={t(s2 + CAPTURE)}", "V")
                add(f"{n}_ln_s2", f"find {ln} at={t(s2 + CAPTURE)}", "V")
                add(f"{n}_do_s2", f"find v(do{n}) at={t(s2 + CAPTURE)}", "V")
                add(f"{n}_dob_s2", f"find v(dob{n}) at={t(s2 + CAPTURE)}", "V")
                add(f"{n}_cal_s2_max", f"max v(cal{tag}) from={t(s2 - STILL)} "
                    f"to={t(s2 + HIGH)}", "V")
                for pin in "pn":
                    for bound in ("max", "min"):
                        add(f"{n}_s{pin}_s2_{bound}", f"{bound} v(s{pin}{n}) "
                            f"from={t(s2 - STILL)} to={t(s2 + HIGH)}", "V")
            if cfg["idis"]:
                add(f"{n}_sink_reset", f"min v(ud{tag}) from={t(t0 - DISTURB_LEAD + DISTURB_RAMP)} "
                    f"to={t(t0 - DISTURB_RAMP)}", "V")
                add(f"{n}_sink_s3", f"max v(ud{tag}) from={t(t0)} to={t(t0 + HOLD)}", "V")
                add(f"{n}_vp_still", f"find v({n}p) at={t(t0 - STILL)}", "V")
                add(f"{n}_vn_still", f"find v({n}n) at={t(t0 - STILL)}", "V")
                add(f"{n}_np_on", f"find v(x{n}.x1.np) at={t(t0 - DISTURB_RAMP)}", "V")
                add(f"{n}_nn_on", f"find v(x{n}.x1.nn) at={t(t0 - DISTURB_RAMP)}", "V")
                add(f"{n}_np_t0", f"find v(x{n}.x1.np) at={t(t0)}", "V")
                add(f"{n}_nn_t0", f"find v(x{n}.x1.nn) at={t(t0)}", "V")
    return out


def tstop(histories: list[str]) -> float:
    return max(times(h, 1)["t0"] for h in histories) + HOLD + 0.1


def tran(histories: list[str]) -> str:
    return f"{TSTEP_PS}p {t(tstop(histories))} 0 {TMAX_PS:g}p"


def body_for(name: str, histories: list[str], dut: dut_mod.Dut) -> str:
    return "\n".join([
        f"* {name} -- GENERATED by sim/kltsim/reset_memory.py; do not edit",
        f"* DUT sim/dut.json id={dut.dut_id} sha256={dut.netlist_sha256}",
        "", *dut.param_lines(), "", dut.netlist_bytes.decode(), circuit(histories)])


#: bench bring-up on the fleet: three corners at two cases. Not graded.
PILOT_UNITS = [(p, v, tc, c, m)
               for p, v, tc in (("tt", 1.2, 27), ("ss", 1.08, -40), ("ff", 1.32, 125))
               for c, m in ((10.15, 0.5), (12.0, 0.7))]


def unit_list(units: list[tuple]) -> dict:
    return {"units": [{"process": f"mos_{p}", "supply_v": {"vsup": v}, "temperature_c": tc,
                       "params": {"cs": c * 1e-12, "dut_vcm": m}} for p, v, tc, c, m in units]}


def request_for(name: str, histories: list[str], hosts: int) -> dict:
    pin = json.loads((REPO / "sim" / "pdk.json").read_text())
    return {
        "engine": "ngspice",
        "netlist": f"{name}.body.spice",
        "netlist_source": "schematic",
        "backend": "batch",
        "models": {
            "pdk": pin["pdk"],
            "lib": pin["model_lib"],
            "pdk_expect": {"stamp_sha256": hashlib.sha256(pin["revision"].encode()).hexdigest()},
        },
        "corners": {
            "process": [f"mos_{p}" for p in PROCESSES],
            "supply_v": {"vsup": SUPPLIES},
            "temperature_c": TEMPERATURES,
            "params": {"cs": [c * 1e-12 for c, _ in CASES],
                       "dut_vcm": [v for _, v in CASES]},
        },
        "analysis": {"kind": "tran", "args": tran(histories)},
        "measurements": measurement_cards(histories),
        "options": {
            "require_pdk_match": True,
            "timeout_s": 1500,
            "keep_artifacts": True,
            "osdi_preload": [{"pdk_relative": rel} for rel in pin["osdi_preload"]],
        },
        "remote": {"hosts": hosts},
    }


def local_probe(request: dict, process: str, vdd: float, temp: float,
                cs_pf: float, vcm: float) -> dict:
    """One unit on this machine, without the batch worker's PDK checks."""
    models = dict(request["models"])
    options = dict(request["options"])
    models.pop("pdk_expect", None)
    options.pop("require_pdk_match", None)
    out = dict(request, backend="local", models=models, options=options,
               corners={"process": [f"mos_{process}"], "supply_v": {"vsup": [vdd]},
                        "temperature_c": [temp],
                        "params": {"cs": [cs_pf * 1e-12], "dut_vcm": [vcm]}})
    out.pop("remote", None)
    return out


#: jobs per run. A job runs eight units at a time and must end inside the
#: fleet's one-hour ceiling.
HOSTS = {"memory": 5, "long": 6}


@contextmanager
def ungraded_campaign(campaign: Path):
    """Serialize input changes with grading, from the first read through publication."""
    fd = os.open(campaign, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SystemExit(f"{campaign} is busy. Retry when the current operation finishes.") from exc
        results = campaign / "results.json"
        if results.exists() or results.is_symlink():
            raise SystemExit(f"{results} exists. Use a new campaign directory.")
        yield
    finally:
        os.close(fd)


def build(outdir: Path, probe: tuple | None = None, pilot: bool = False) -> int:
    outdir.mkdir(parents=True, exist_ok=True)
    with ungraded_campaign(outdir):
        dut = dut_mod.load()
        for name, histories in RUNS.items():
            (outdir / f"{name}.body.spice").write_text(body_for(name, histories, dut))
            request = request_for(name, histories, HOSTS[name])
            if probe:
                request = local_probe(request, *probe)
            if pilot:
                request["corners"] = unit_list(PILOT_UNITS)
                request["remote"] = {"hosts": 1}
            (outdir / f"{name}.request.json").write_text(json.dumps(request, indent=2) + "\n")
            print(outdir / f"{name}.request.json")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "build":
        probe = None
        if len(argv) == 8 and argv[2] == "--probe":
            probe = (argv[3], float(argv[4]), float(argv[5]), float(argv[6]), float(argv[7]))
        elif argv[2:] not in ([], ["--pilot"]):
            raise SystemExit(__doc__)
        return build(Path(argv[1]), probe, pilot=argv[2:] == ["--pilot"])
    if len(argv) == 2 and argv[0] == "grade":
        from kltsim import reset_memory_grade
        return reset_memory_grade.grade(Path(argv[1]).resolve())
    if len(argv) == 2 and argv[0] in ("check-resume", "check-retry"):
        from kltsim import reset_memory_evidence
        try:
            summary = json.load(sys.stdin)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Cannot read the batch set summary ({exc})") from exc
        if argv[0] == "check-retry":
            reset_memory_evidence.check_summary(Path.cwd(), summary, int(argv[1]))
        else:
            reset_memory_evidence.check_resume(Path(argv[1]), summary)
        return 0
    if len(argv) == 3 and argv[0] == "reduce":
        from kltsim import reset_memory_grade
        print(reset_memory_grade.reduce_envelope(Path(argv[1]), Path(argv[2])))
        return 0
    raise SystemExit(__doc__)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
