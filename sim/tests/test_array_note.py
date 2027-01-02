"""The array-source bench of DR-0007 and its grading rules. No PDK needed."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))

from kltsim import (  # noqa: E402
    array_note as an,
    array_note_grade as g,
    array_note_record as record,
)

R56 = an.r56_circuit(False)
R9 = an.r9_circuit(False)
COMMON = an.COMMON.read_text()
KEY = "tt/27/1.20/10.15/0.600"
CAMPAIGN = an.EXPERIMENT / "campaigns" / "20270102-013849-48dc779"
D9 = 0.05


def subckt_elements(name: str) -> list[list[str]]:
    body = re.search(rf"^\.subckt {name} .*?^\.ends", COMMON, flags=re.M | re.S).group(0)
    return [ln.split() for ln in body.splitlines()[1:-1] if ln and ln[0] not in "*."]


def good_unit(key: str = KEY) -> dict:
    """An R5 and R6 unit in which every run qualifies and R5 reads 2 mV."""
    _, temp, vdd, cs, vcm = g.split_key(key)
    m = {"temp_meas": float(temp), "vdd_meas": vdd, "vcm_meas": vcm, "cs_pf": cs,
         "vh0": an.history(0, vdd, vcm), "vh1": an.history(1, vdd, vcm), "cal_hold_max": 0.0}
    for arm, cfg in an.ARMS.items():
        x = cfg["sign"] * an.X[cfg["lvl"]]
        if cfg["trim"]:
            m.update({f"{arm}_prog": x, f"{arm}_prog_max": x, f"{arm}_prog_min": x,
                      f"{arm}_prog_pre": -cfg["sign"] * m[f"vh{cfg['hist']}"]})
            for pin in "pn":
                m[f"{arm}_trim{pin}_max"] = m[f"{arm}_trim{pin}_min"] = 1e-4
        m.update({
            f"{arm}_err_pre": 1e-6, f"{arm}_err_t0": 0.01 * x, f"{arm}_err_cap": -1e-6,
            f"{arm}_yp_s1": 0.0, f"{arm}_yp_pre": 0.0, f"{arm}_yp_m1": 0.0,
            f"{arm}_yp_t0": 0.0, f"{arm}_ym_t0": 1.0, f"{arm}_yp_end": 1.0,
            f"{arm}_ym_end": 0.0, f"{arm}_td": 1.2e-9, f"{arm}_tdb": 1.1e-9,
        })
        low, high = ("lp", "ln") if cfg["sign"] > 0 else ("ln", "lp")
        if cfg["s2"]:       # reset, then a decision of the other sign
            m.update({f"{arm}_lp_fresh": vdd, f"{arm}_ln_fresh": vdd,
                      f"{arm}_{low}_pre": 0.001, f"{arm}_{high}_pre": vdd})
        if not cfg["trim"]:  # the next decision, of the sign of the next trial
            m.update({f"{arm}_{high}_end": 0.001, f"{arm}_{low}_end": vdd})
    for arm in an.R5_ARMS:
        for pin in "pn":
            m[f"{arm}_set{pin}_t0"], m[f"{arm}_own{pin}_t0"] = 5e-7, 0.0
            for label, hi, lo in (("gdep", 1.5e-3, -2.0e-3), ("udep", 1.5e-3, -2.2e-3),
                                  ("gq", 1e-3, -15e-3), ("uq", 1e-3, -20e-3),
                                  ("rdep", 25e-3, -18e-3)):
                m[f"{arm}_{label}{pin}_max"], m[f"{arm}_{label}{pin}_min"] = hi, lo
    for pair, (_, _, _, sign, h) in an.R6_PAIRS.items():
        m[f"r6_{pair}_pre"] = 0.0
        m[f"r6_{pair}_t0"] = sign * 1e-7
        m[f"r6_{pair}_cap"] = sign * (5e-6 if h == 0 else 2e-6)
    m["r6_sm0_cap"] = -7e-6      # the negative 0.1 mV trial is the larger one
    return m


def r9_unit(key: str = KEY, charge=None, drift: float = 0.0, arm: str = "c") -> dict:
    """An R9 unit from a charge function Q(pin, v) in fC and a steady drift
    (fC/ns leaving each pin). The default load is 40 fF on both pins."""
    _, temp, vdd, cs, vcm = g.split_key(key)
    charge = charge or (lambda pin, v: 40.0 * v)
    m = {"temp_meas": float(temp), "vdd_meas": vdd, "vcm_meas": vcm, "cs_pf": cs,
         "vh0": an.history(0, vdd, vcm), "vh1": an.history(1, vdd, vcm),
         f"{arm}_yp_end": 1.0}
    for pin in "pn":
        for k, level in enumerate(an.R9_LEVELS[pin]):
            v = vcm + D9 * level
            m[f"{arm}_v{pin}_{k}"] = v
            m[f"{arm}_q{pin}_{k}"] = (-charge(pin, v) + drift * k) / 1e3
            if 1 <= k <= 8:
                m[f"{arm}_v{pin}_early_{k}"] = v
                m[f"{arm}_q{pin}_early_{k}"] = (-charge(pin, v) + drift * (k - 0.4)) / 1e3
                m[f"{arm}_i{pin}_{k}"] = -drift * 1e-6
    return m


def split_load(vcm: float):
    """vinp: 40 fF below the common mode and 140 fF above; vinn the reverse."""
    def charge(pin: str, v: float) -> float:
        over = max(v - vcm, 0.0) if pin == "p" else min(v - vcm, 0.0)
        return 40.0 * v + 100.0 * over
    return charge


class BenchTest(unittest.TestCase):
    def test_each_pin_meets_its_source_and_its_dut_only(self):
        pins = an.pin_elements(R56)
        self.assertEqual(len(pins), 40)           # twenty arms, two pins each
        for pin, elements in pins.items():
            fixtures = [e for e in elements if re.match(r"X(s|fp|fn)_", e)]
            duts = [e for e in elements if re.match(r"X_", e)]
            holds = [e for e in elements if e.startswith("Xh_")]
            self.assertEqual((len(fixtures), len(duts)), (1, 1), (pin, elements))
            self.assertEqual(sorted(elements), sorted(fixtures + duts + holds))
            self.assertEqual(len(holds), 1 if pin[:-2] in an.R5_ARMS else 0)
        self.assertEqual(sorted(an.pin_elements(R9)), ["c_n", "c_p"])
        for elements in an.pin_elements(R9).values():
            self.assertEqual(len(elements), 2)
        # inside the fixture the pin meets the 0 V ammeter and nothing else
        self.assertEqual([e[0] for e in subckt_elements("pinfix") if "pin" in e[1:3]], ["vk"])
        # the trim and the hold read the pin in an expression only
        for name in ("trim", "hold"):
            self.assertFalse([e for e in subckt_elements(name) if "pin" in e[1:3]])
        for e in subckt_elements("trimmed"):
            if "p" in e[1:-1] or "n" in e[1:-1]:
                self.assertIn(e[-1], ("trim", "pinfix"), e)

    def test_no_switch_no_helper_and_initial_conditions_only_on_pins(self):
        for circuit in (R56, R9):
            names = [ln.split()[0].lower() for ln in circuit.splitlines()
                     if ln and ln[0] not in "*."]
            self.assertFalse([n for n in names if n[0] in "sw"])
            resistors = {ln.split()[0] for ln in circuit.splitlines() if ln[:1] in ("R", "r")}
            self.assertEqual(resistors, {"Rs", "Rq", "Ri", "Rh"})
            ic = re.findall(r"v\((\w+)\)=", "\n".join(
                ln for ln in circuit.splitlines() if ln.startswith(".ic")))
            self.assertEqual(sorted(ic), sorted(an.pin_elements(circuit)))
        for _, _, tran, _, _ in an.RUNS.values():
            self.assertNotIn("uic", tran)

    def test_a_pair_differs_only_in_the_strobe_one_period_earlier(self):
        lines = R56.splitlines()
        for pair, (w, n, lvl, sign, h) in an.R6_PAIRS.items():
            with self.subTest(pair=pair):
                dut = {arm: next(ln for ln in lines if ln.startswith(f"X_{arm} "))
                       for arm in (w, n)}
                self.assertEqual(dut[w].replace(w, "@").replace(" clk ", " CLOCK "),
                                 dut[n].replace(n, "@").replace(" clkb ", " CLOCK "))
                # both arms hang on the sources of the arm without the strobe
                for pin in "pn":
                    self.assertIn(f"Xf{pin}_{w} {w}_{pin} s_{n}_{pin} q_{w}_{pin} win pinfix", lines)
                self.assertFalse([ln for ln in lines if ln.startswith(f"Xs_{w} ")])
                # the programme: history of the other sign, then the next trial
                x = "{x_small}" if lvl == "s" else "{x_big}"
                self.assertIn(f"Bp_{n} p_{n} 0 v = '-({sign})*v(vh{h})*v(u1)*(1-v(u2)) "
                              f"+ ({sign})*{x}*v(u2)'", lines)
        clk, clkb = (re.search(rf"^{name} .*pwl\((.*)\)", COMMON, flags=re.M).group(1)
                     for name in ("vclku", "vclkbu"))
        self.assertEqual(clk.replace(" 9.375n 0 9.475n 1 12.5n 1 12.6n 0", ""), clkb)

    def test_a_negative_next_trial_is_timed_on_the_mirrored_outputs(self):
        self.assertIn("Byp_nsm0 yp_nsm0 0 v = 'v(doutb_nsm0)/v(vdd)'", R56)
        self.assertIn("Bym_nsm0 ym_nsm0 0 v = 'v(dout_nsm0)/v(vdd)'", R56)
        self.assertIn("Byp_nsp0 yp_nsp0 0 v = 'v(dout_nsp0)/v(vdd)'", R56)

    def test_histories(self):
        for vdd, want in ((1.08, 0.4600), (1.20, 0.5111), (1.32, 0.5622)):
            self.assertAlmostEqual(an.first_step(vdd), want, places=4)
            for vcm in an.COMMON_MODES:       # never held by a rail on this grid
                self.assertLess(an.first_step(vdd), an.full_overdrive(vdd, vcm))
                self.assertLessEqual(vcm + an.first_step(vdd) / 2, vdd)
        self.assertIn("Bvh1 vh1 0 v = '0.5*{a_top}*v(vdd)'", COMMON)
        self.assertIn("Bvh0 vh0 0 v = 'min({a_top}*v(vdd), 2*min(v(cm), v(vdd)-v(cm)))'", COMMON)

    def test_r9_readings_follow_the_last_fall_with_no_clock_edge_between(self):
        self.assertAlmostEqual(an.T_FALL_END, 18.85)
        self.assertAlmostEqual(an.T_R9[1] - an.T_FALL_END, 6.15)
        self.assertAlmostEqual(an.T_R9[8] - an.T_FALL_END, 13.15)
        edges = re.findall(r"([\d.]+)n", re.search(r"^vclku .*", COMMON, flags=re.M).group(0))
        self.assertEqual(max(map(float, edges)), 18.85)
        # the same-direction sweep turns at the common mode
        for pin in "pn":
            self.assertEqual(an.R9_LEVELS[pin][4:9], [1, 0, -1, 0, 1])
        self.assertIn("vcpu cpu 0 pwl(0 1 25.1n 1 25.2n -1 26.1n -1 26.2n 1 28.1n 1 28.2n 0 "
                      "29.1n 0 29.2n -1 30.1n -1 30.2n 0 31.1n 0 31.2n 1)", R9)
        for span, passes in an.R9_SPANS.items():
            for pin in "pn":
                for i, j in passes[pin]:
                    step = (an.R9_LEVELS[pin][j] - an.R9_LEVELS[pin][i]) * 50
                    self.assertEqual(abs(step), 100 if span in ("antiphase", "same") else 50)

    def test_control_replaces_every_dut_and_keeps_every_card(self):
        control = an.r56_circuit(True)
        self.assertEqual(len(re.findall(r"^X_\w+ .* ctl_dut ", control, flags=re.M)), 20)
        self.assertEqual(len(re.findall(r"^X_\w+ .* ctl_dut ", an.r9_circuit(True), flags=re.M)), 3)
        for text in (control, an.r9_circuit(True)):
            self.assertNotIn("comparator_dut", "\n".join(
                ln for ln in text.splitlines() if not ln.startswith("*")))
        self.assertEqual(an.request_for("array_control")["measurements"],
                         an.request_for("array")["measurements"])
        # each sign and history has its own stimulus
        self.assertIn("ctl_dut ip=3e-05 in=-2e-05", control)
        self.assertIn("X_nsm0 nsm0_p nsm0_n clkb ib_nsm0_n dout_nsm0 doutb_nsm0 vdd 0 "
                      "ctl_dut ip=-3e-05 in=2e-05", control)
        self.assertIn("X_wsm1 wsm1_p wsm1_n clk ib_wsm1_n dout_wsm1 doutb_wsm1 vdd 0 "
                      "ctl_dut ip=-1.5e-05 in=1e-05 s2=0.1", control)

    def test_requests_cover_the_grid(self):
        for run, (_, control, tran, _, _) in an.RUNS.items():
            request = an.request_for(run)
            corners = request["corners"]
            units = (len(corners["process"]) * len(corners["supply_v"]["vsup"])
                     * len(corners["temperature_c"]) * len(corners["params"]["cs"]))
            self.assertEqual(units, 18 if control else 270, run)
            names = [m["name"] for m in request["measurements"]]
            self.assertEqual(len(names), len(set(names)))
            self.assertIs(request["options"]["require_pdk_match"], True)
            self.assertEqual(request["analysis"]["args"], tran)
        self.assertEqual(an.request_for("array_halfstep")["analysis"]["args"].split()[-1], "2p")
        self.assertEqual(an.request_for("array")["analysis"]["args"].split()[-1], "4p")


class GradingTest(unittest.TestCase):
    def test_good_unit_grades_full_overdrive_and_only_reports_the_first_step(self):
        unit = g.grade_r56(good_unit(), KEY, set())
        for arm in an.R5_ARMS:
            self.assertEqual(unit["r5"][arm]["unqualified"], [])
            self.assertAlmostEqual(unit["r5"][arm]["graded_mv"], 2.0)
        self.assertEqual({a: b["verdict"] for a, b in unit["r5"].items()},
                         {"a0": "pass", "b0": "pass", "a1": g.NOT_GRADED, "b1": g.NOT_GRADED})
        m = good_unit()
        for arm in an.R5_ARMS:
            m[f"{arm}_gdepn_min"] = -2.5e-3
        unit = g.grade_r56(m, KEY, set())
        self.assertEqual({a: b["verdict"] for a, b in unit["r5"].items()},
                         {"a0": "miss", "b0": "miss", "a1": g.NOT_GRADED, "b1": g.NOT_GRADED})

    def test_r5_is_read_from_the_pins_own_start(self):
        m = good_unit()
        m["a0_setp_t0"] = 1e-3          # a setting error is not disturbance
        block = g.r5(m, "a0")
        self.assertEqual((block["verdict"], block["graded_mv"]), ("pass", 2.0))
        self.assertAlmostEqual(block["p"]["from_programme_t0_uv"], 1000.0)
        m["a0_ownp_t0"] = 2e-6          # the held reference is off its pin
        self.assertEqual(g.r5(m, "a0")["verdict"], "no verdict")
        self.assertIn("reference of pin p", " ".join(g.r5(m, "a0")["unqualified"]))

    def test_each_failed_check_withholds_the_r5_verdict(self):
        for name, value, why in (
                ("a0_err_t0", 3e-6, "pin differential off"), ("a0_yp_t0", 0.5, "not fresh"),
                ("a0_td", None, "did not cross"), ("a0_tdb", 3.2e-9, "after the clock fell"),
                ("a0_yp_end", 0.5, "not decided"), ("cal_hold_max", 1e-3, "trim control"),
                ("a0_trimp_max", 1.1e-4, "source p moved"), ("a0_yp_s1", 0.5, "S1"),
                ("a0_prog_pre", -0.5, "preceding programme"), ("a0_lp_fresh", 0.5, "not reset"),
                ("a0_lp_pre", 1.2, "preceding decision"), ("a0_prog", 2e-4, "programme"),
                ("a0_gdepp_max", None, "no peak")):
            with self.subTest(name=name):
                m = good_unit()
                m[name] = value
                block = g.r5(m, "a0")
                self.assertEqual(block["verdict"], "no verdict")
                self.assertIn(why, " ".join(block["unqualified"]))
                self.assertEqual(g.r5(m, "b0")["verdict"],
                                 "no verdict" if name == "cal_hold_max" else "pass")

    def test_r6_reads_both_signs_and_r8_takes_the_larger_at_full_overdrive(self):
        unit = g.grade_run({KEY: good_unit()}, {}, {KEY: r9_unit()}, {}, {})[KEY]
        self.assertEqual([p for p, b in unit["r6"].items() if b["unqualified"]], [])
        self.assertAlmostEqual(unit["r6"]["sp0"]["diff_uv"], 5.0)
        self.assertAlmostEqual(unit["r6"]["sm0"]["diff_uv"], -7.0)
        self.assertAlmostEqual(unit["r6"]["sp0"]["diff_t0_uv"], 0.1)
        self.assertAlmostEqual(unit["r8_input_uv"], -7.0)      # signed, larger magnitude
        self.assertIsNone(unit["r8_100mv_larger"])
        self.assertAlmostEqual(unit["r6"]["sm0"]["with_v"] * 1e6, -101.0)

    def test_neither_100_mv_nor_the_first_step_enters_r8(self):
        m = good_unit()
        m.update(r6_bp0_cap=90e-6, r6_sp1_cap=500e-6, r6_bm1_cap=-800e-6)
        unit = g.grade_run({KEY: m}, {}, {KEY: r9_unit()}, {}, {})[KEY]
        self.assertAlmostEqual(unit["r8_input_uv"], -7.0)
        self.assertEqual(unit["r8_100mv_larger"]["pair"], "bp0")
        self.assertAlmostEqual(unit["r8_100mv_larger"]["diff_uv"], 90.0)

    def test_r8_input_needs_both_signs(self):
        for name, value in (("r6_sm0_cap", None), ("nsp0_err_t0", 5e-6), ("r6_sp0_pre", 2e-6),
                            ("wsm0_lp_fresh", 0.2), ("wsp0_ln_end", None)):
            with self.subTest(name=name):
                m = good_unit()
                m[name] = value
                unit = g.grade_run({KEY: m}, {}, {KEY: r9_unit()}, {}, {})[KEY]
                self.assertIsNone(unit["r8_input_uv"])
        m = good_unit()
        m["r6_bm1_cap"] = None          # a first-step or 100 mV pair is not needed
        m["nbp0_err_t0"] = 1.0
        self.assertIsNotNone(g.grade_run({KEY: m}, {}, {KEY: r9_unit()}, {}, {})[KEY]["r8_input_uv"])

    def test_with_arm_residue_and_a_changed_decision_are_reported_and_kept(self):
        m = good_unit()
        m.update(wsp0_err_t0=60e-6, wsp0_td=None, wsp0_tdb=None, wsp0_yp_end=0.0,
                 wsp0_ym_end=1.0, wsp0_lp_end=0.001, wsp0_ln_end=1.2, r6_sp0_cap=-150e-6)
        block = g.r6(m, "sp0")
        self.assertEqual(block["unqualified"], [])
        self.assertTrue(block["with_outside_2pct"])
        self.assertAlmostEqual(block["with_departure_t0_uv"], 60.0)
        self.assertEqual((block["with_decision"], block["changed_decision"]), ("changed", True))
        self.assertIsNone(block["decision_with_ns"])
        self.assertAlmostEqual(block["decision_without_ns"], 1.2)
        self.assertAlmostEqual(g.r8_input({"sp0": block, "sm0": g.r6(m, "sm0")}), -150.0)
        m.update(wsp0_lp_end=0.6, wsp0_ln_end=0.6)
        self.assertEqual(g.r6(m, "sp0")["with_decision"], "none")
        # the arm without the earlier strobe keeps the ±2 % and decision checks
        m = good_unit()
        m["nsp0_td"] = None
        self.assertIn("without: output did not cross", " ".join(g.r6(m, "sp0")["unqualified"]))

    def test_the_earlier_strobe_must_decide_fresh_and_with_the_other_sign(self):
        m = good_unit()
        m.update(wsm0_lp_pre=0.001, wsm0_ln_pre=1.2)      # negative, but +V_FS was applied
        self.assertIn("with: latch nodes do not show the preceding decision",
                      g.r6(m, "sm0")["unqualified"])
        m = good_unit()
        m["wsp0_ln_fresh"] = 0.3
        self.assertIn("with: latch not reset before the preceding strobe",
                      g.r6(m, "sp0")["unqualified"])
        m = good_unit()
        m["nsm1_prog_pre"] = -m["vh1"]                     # wrong sign of history
        self.assertIn("preceding programme", " ".join(g.r6(m, "sm1")["unqualified"]))

    def test_r9_grades_the_inner_half_at_the_edge_common_modes(self):
        for vcm, verdict, at in ((0.5, "miss", "p same_upper"), (0.6, "pass", None),
                                 (0.7, "miss", "n same_lower")):
            with self.subTest(vcm=vcm):
                key = f"tt/27/1.20/10.15/{vcm:.3f}"
                block = g.grade_r9(r9_unit(key, split_load(vcm)), key, set())
                self.assertEqual((block["verdict"], block["unqualified"]), (verdict, []))
                for pin in "pn":        # the whole sweeps read 90 fF everywhere
                    self.assertAlmostEqual(block[pin]["spans"]["same"]["ff"], 90.0)
                    self.assertAlmostEqual(block[pin]["spans"]["antiphase"]["ff"], 90.0)
                self.assertAlmostEqual(block["p"]["spans"]["same_upper"]["ff"], 140.0)
                self.assertAlmostEqual(block["n"]["spans"]["same_upper"]["ff"], 40.0)
                if at:
                    self.assertEqual(block["graded_at"], at)
                    self.assertAlmostEqual(block["graded_ff"], 140.0)
                else:
                    self.assertAlmostEqual(block["graded_ff"], 90.0)
                eligible = {s for s, b in block["p"]["spans"].items() if b["eligible"]}
                self.assertEqual(eligible, set(g.R9_ELIGIBLE[vcm]))

    def test_r9_drift_cancels_in_the_mean_and_sets_the_margin(self):
        block = g.r9(r9_unit(drift=0.02), 0.6)
        self.assertEqual(block["verdict"], "pass")
        self.assertAlmostEqual(block["graded_ff"], 40.0)
        same = block["p"]["spans"]["same"]
        self.assertAlmostEqual(same["drift_ff"], 0.02 * 2 / 0.1)      # 2 ns over 100 mV
        self.assertAlmostEqual(same["settling_ff"], 0.02 * 2 / 0.1)   # endpoint current
        upper = block["p"]["spans"]["same_upper"]
        self.assertAlmostEqual(upper["drift_ff"], 0.02 / 0.05)        # 1 ns over 50 mV
        self.assertNotAlmostEqual(upper["directions"][0]["ff"], upper["directions"][1]["ff"])
        self.assertAlmostEqual(block["margin_ff"], 0.8)

    def test_an_unsettled_or_unverified_load_has_no_verdict(self):
        m = r9_unit()
        m["c_ip_2"] = 2e-7              # 200 nA at an endpoint of the opposite sweep
        block = g.r9(m, 0.6)
        self.assertEqual(block["verdict"], "no verdict")
        self.assertIn("settling failed", " ".join(block["unqualified"]))
        self.assertLess(block["graded_ff"], an.LIMIT_R9_FF)
        m = r9_unit()
        m["c_qp_early_5"] += 1e-4       # 0.1 fC more at the shorter dwell, at E5
        self.assertIn("settling failed (dwell change 2", " ".join(g.r9(m, 0.5)["unqualified"]))
        # a reported span that fails does not withhold the graded ones
        self.assertEqual(g.r9(m, 0.6)["verdict"], "pass")   # E5 bounds only halves there
        self.assertTrue(g.r9(m, 0.6)["p"]["spans"]["same_upper"]["faults"])
        self.assertIn("settling failed", " ".join(g.r9(m, 0.7)["unqualified"]))
        for name, why in (("c_in_3", "settling unverified"), ("c_vn_early_2", "unverified"),
                          ("c_qp_9", "no R9 reading"), ("c_yp_end", "no R9 reading")):
            m = r9_unit()
            m[name] = None
            self.assertEqual(g.r9(m, 0.6)["verdict"], "no verdict", name)
            self.assertIn(why, " ".join(g.r9(m, 0.6)["unqualified"]))
        m = r9_unit()
        m["c_yp_end"] = 0.1
        self.assertIn("did not decide", " ".join(g.r9(m, 0.6)["unqualified"]))
        m = r9_unit()
        m["c_vp_2"] = m["c_vp_1"]
        self.assertIn("zero span", " ".join(g.r9(m, 0.6)["unqualified"]))

    def test_r9_margin_that_overlaps_the_limit_has_no_verdict(self):
        load = lambda pin, v: 99.8 * v                       # noqa: E731
        self.assertEqual(g.r9(r9_unit(charge=load), 0.6)["verdict"], "pass")
        block = g.r9(r9_unit(charge=load, drift=0.02), 0.6)
        self.assertEqual(block["verdict"], "no verdict")
        self.assertIn("overlaps the limit", " ".join(block["unqualified"]))
        over = lambda pin, v: 103.0 * v                      # noqa: E731
        self.assertEqual(g.r9(r9_unit(charge=over, drift=0.02), 0.6)["verdict"], "miss")

    def test_missing_units_and_failed_controls_withhold(self):
        run = g.grade_run({}, {}, {KEY: r9_unit()}, {KEY: "timeout"}, {})
        unit = run[KEY]
        self.assertEqual(unit["r5"]["a0"]["verdict"], "no verdict")
        self.assertEqual(unit["r5"]["a1"]["verdict"], g.NOT_GRADED)
        self.assertEqual(unit["r9"]["verdict"], "no verdict")
        self.assertIn("did not complete: timeout", unit["r9"]["unqualified"][0])
        self.assertIsNone(unit["r8_input_uv"])
        self.assertEqual(len(run), 270)
        invalid = {(10.15, 0.6): {"R6"}}
        unit = g.grade_run({KEY: good_unit()}, {}, {KEY: r9_unit()}, {}, invalid)[KEY]
        self.assertEqual(unit["r5"]["a0"]["verdict"], "pass")
        self.assertEqual(unit["r9"]["verdict"], "pass")
        self.assertIsNone(unit["r8_input_uv"])
        invalid = {(10.15, 0.6): {"R5", "R9"}}
        unit = g.grade_run({KEY: good_unit()}, {}, {KEY: r9_unit()}, {}, invalid)[KEY]
        self.assertEqual((unit["r5"]["b0"]["verdict"], unit["r9"]["verdict"]),
                         ("no verdict", "no verdict"))
        self.assertIsNotNone(unit["r8_input_uv"])

    def test_a_failed_or_missing_control_invalidates_its_rows_for_that_case(self):
        keys = g.grid_keys(control=True)
        good = {"row": "R6", "what": "x", "ok": True}

        def lines(bad_key, row):
            return lambda m, key: [dict(good, row=row, ok=key != bad_key)]
        data = {key: {} for key in keys}
        with mock.patch.object(g, "check_control", lines(None, "R6")), \
                mock.patch.object(g, "check_control_r9", lines(None, "R9")):
            self.assertFalse(any(g.control_failures(data, data).values()))
            missing = {k: v for k, v in data.items() if k != "tt/27/1.32/12.00/0.700"}
            self.assertEqual({k: v for k, v in g.control_failures(missing, data).items() if v},
                             {(12.0, 0.7): {"R5", "R6"}})
            self.assertEqual({k: v for k, v in g.control_failures(data, missing).items() if v},
                             {(12.0, 0.7): {"R9"}})
        with mock.patch.object(g, "check_control", lines(KEY, "R6")), \
                mock.patch.object(g, "check_control_r9", lines(KEY, "R9")):
            self.assertEqual({k: v for k, v in g.control_failures(data, data).items() if v},
                             {(10.15, 0.6): {"R6", "R9"}})
        with mock.patch.object(g, "check_control", lines(KEY, "all")), \
                mock.patch.object(g, "check_control_r9", lines(None, "R9")):
            self.assertEqual(g.control_failures(data, data)[(10.15, 0.6)], {"R5", "R6"})

    def test_r8_step_change_compares_magnitudes_when_a_tie_flips_the_selected_sign(self):
        # At full step the negative trial wins by one digit. At half step
        # the readings tie and the positive trial wins.
        full = dict(good_unit(), r6_sp0_cap=5.45196e-6, r6_sm0_cap=-5.45197e-6)
        half = dict(good_unit(), r6_sp0_cap=5.45347e-6, r6_sm0_cap=-5.45347e-6)
        main = g.grade_run({KEY: full}, {}, {}, {}, {})
        repeat = g.grade_run({KEY: half}, {}, {}, {}, {})
        self.assertAlmostEqual(main[KEY]["r8_input_uv"], -5.45197)
        self.assertAlmostEqual(repeat[KEY]["r8_input_uv"], 5.45347)

        steps = g.step_check(main, repeat, {"r56": [KEY], "r9": []})
        change = steps["tolerance"]["R8 input (uV)"]
        self.assertAlmostEqual(change["max_abs_change"], 0.0015)
        self.assertEqual(change["compared"], 1)
        self.assertEqual(steps["r8_input_changes"], [])

    def test_a_verdict_that_depends_on_the_step_is_withdrawn(self):
        main = g.grade_run({KEY: good_unit()}, {}, {KEY: r9_unit()}, {}, {})
        m = good_unit()
        m["a0_gdepn_min"] = -2.5e-3
        m["wsm0_lp_end"], m["wsm0_ln_end"] = 1.2, 0.001
        half = g.grade_run({KEY: m}, {}, {KEY: r9_unit(charge=lambda p, v: 41.0 * v)}, {}, {})
        steps = g.step_check(main, half, {"r56": [KEY], "r9": [KEY]})
        self.assertEqual([(c["row"], c["main"], c["halfstep"]) for c in steps["verdict_changes"]],
                         [("R5 0.1 mV", "pass", "miss")])
        self.assertEqual([c["pair"] for c in steps["decision_changes"]], ["sm0"])
        self.assertAlmostEqual(
            steps["tolerance"]["R9, largest eligible value (fF)"]["max_abs_change"], 1.0)
        self.assertEqual(len(steps["units_not_run"]["r9"]), 269)
        g.withdraw(main, steps["verdict_changes"])
        self.assertEqual(main[KEY]["r5"]["a0"]["verdict"], "no verdict")
        self.assertEqual(main[KEY]["r5"]["b0"]["verdict"], "pass")


class CampaignTest(unittest.TestCase):
    """The recorded campaign, regraded from its envelopes."""

    def test_build_preserves_graded_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign = Path(tmp)
            (campaign / "results.json").write_text("{}")
            with self.assertRaisesRegex(SystemExit, "already graded"):
                an.build(campaign)
            self.assertFalse((campaign / "array.request.json").exists())

    def test_campaign_regrades_to_its_recorded_results(self):
        original = json.loads((CAMPAIGN / "results.json").read_bytes())
        result = g.evaluate(CAMPAIGN)
        for field in ("dut", "limits", "provenance", "notes", "control", "control_r9",
                      "control_invalidates", "step_check", "points", "halfstep_points"):
            self.assertEqual(json.loads(json.dumps(result[field])), original[field], field)
        self.assertEqual(record.render(original),
                         (an.EXPERIMENT / "records" / f"{CAMPAIGN.name}.md").read_text())
        self.assertEqual(record.directions_csv(original),
                         (CAMPAIGN / "r9_directions.csv").read_text())


class RefusedRunTest(unittest.TestCase):
    REFUSAL = {"schema_version": 1, "error": {"command": "sim", "code": "batch_no_capacity",
                                              "message": "shared vCPU budget exceeded"}}

    def test_a_run_the_fleet_refused_has_no_unit_and_keeps_its_deck_checked(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print"):
            campaign = Path(tmp)
            an.build(campaign)
            block = g.not_obtained(campaign, "array_r9_halfstep", self.REFUSAL)
            self.assertEqual(block["not_obtained"]["code"], "batch_no_capacity")
            self.assertEqual((block["units"], block["job_ids"]), (0, []))
            self.assertIsNone(g.not_obtained(campaign, "array_r9_halfstep",
                                             {"corners": [], "environment": {}}))
            deck = campaign / "array_r9_halfstep.body.spice"
            deck.write_text(deck.read_text() + "* edited\n")
            with self.assertRaises(SystemExit):
                g.not_obtained(campaign, "array_r9_halfstep", self.REFUSAL)

    def test_a_refused_run_leaves_every_unit_missing_and_the_record_says_so(self):
        self.assertEqual(g.values(self.REFUSAL), {})
        self.assertEqual(g.unit_errors(self.REFUSAL), {})
        main = g.grade_run({KEY: good_unit()}, {}, {}, {}, {})
        self.assertEqual(main[KEY]["r9"]["verdict"], "no verdict")
        steps = g.step_check(main, main, {"r56": [KEY], "r9": []})
        self.assertEqual(len(steps["units_not_run"]["r9"]), 270)
        result = {
            "campaign": "example", "commit": "0" * 40, "pdk_revision": "r",
            "dut": {"id": "d", "deck": "array.body.spice", "netlist_sha256": "0" * 64,
                    "params": {"dut_ib": 2e-5}, "core": "core"},
            "r9_times_ns": {"last_fall_ends": an.T_FALL_END, "readings": an.T_R9,
                            "shorter_dwell_earlier_by": an.R9_EARLY_NS},
            "provenance": {"array_r9": {"not_obtained": self.REFUSAL["error"],
                                        "envelope_sha256": "0" * 64}},
            "control": {}, "control_r9": {}, "control_invalidates": {},
            "step_check": steps, "points": main}
        text = record.render(result)
        self.assertIn("| array_r9 | 0 of 270 | | **not run**: the fleet refused it "
                      "(`batch_no_capacity`)", text)
        self.assertIn("**This campaign is incomplete.** Not run: `array_r9`.", text)


def run_deck(body: str, cards: list[dict], tran: str, vcm: float) -> dict:
    body = re.sub(r"^\.param dut_vcm=.*$", f".param dut_vcm={vcm}", body, flags=re.M)
    with tempfile.TemporaryDirectory() as tmp:
        deck = Path(tmp) / "control.spice"
        deck.write_text("\n".join([body, ".tran " + tran, *(c["spice"] for c in cards),
                                   ".end", ""]))
        run = subprocess.run(["ngspice", "-b", str(deck)], cwd=tmp, text=True,
                             capture_output=True, check=True, timeout=120)
    return {name: float(v) for name, v in re.findall(
        r"^(\w+)\s+=\s+([-+.0-9eE]+)", run.stdout, re.MULTILINE)}


@unittest.skipUnless(shutil.which("ngspice"), "ngspice unavailable")
class ControlTest(unittest.TestCase):
    """One stand-in unit per deck and common mode. No PDK: the stand-in has no
    transistor."""

    def test_known_stimuli_read_back_for_every_sign_and_history(self):
        dut = an.dut_mod.load()
        m = run_deck(an.body_for("array_control", dut), an.r56_cards(), an.TRAN, 0.6)
        lines = g.check_control(m, KEY)
        self.assertEqual([ln for ln in lines if not ln["ok"]], [])
        self.assertEqual(len(lines), 81)
        expected = g.control_expected(10.15)
        self.assertAlmostEqual(expected["a0_gdepp"] * 1e3, 8.954, places=3)
        self.assertAlmostEqual(expected["a1_gdepn"] * 1e3, -5.969 / 2, places=3)
        self.assertAlmostEqual(expected["r6_sp0_cap"] * 1e6, 492.6, places=1)
        self.assertAlmostEqual(expected["r6_sm0_cap"] * 1e6, -492.6, places=1)
        self.assertAlmostEqual(expected["r6_bm1_cap"] * 1e6, -246.3, places=1)
        # a stand-in wired to the wrong sign or history cannot pass
        swapped = dict(m, r6_sm0_cap=m["r6_sp0_cap"], r6_sp1_t0=m["r6_sp0_t0"])
        failed = {ln["what"] for ln in g.check_control(swapped, KEY) if not ln["ok"]}
        self.assertEqual(failed, {"r6_sm0_cap", "r6_sp1_t0"})

    def test_split_load_fails_its_inner_half_and_a_slow_load_cannot_pass(self):
        dut = an.dut_mod.load()
        body = an.body_for("array_r9_control", dut)
        for vcm, verdict in ((0.5, "miss"), (0.6, "pass"), (0.7, "miss")):
            with self.subTest(vcm=vcm):
                key = f"tt/27/1.20/10.15/{vcm:.3f}"
                m = run_deck(body, an.r9_cards(True), an.TRAN_R9, vcm)
                lines = g.check_control_r9(m, key)
                self.assertEqual([ln for ln in lines if not ln["ok"]], [])
                split = g.r9(m, vcm, "k")
                self.assertEqual(split["verdict"], verdict)
                for pin in "pn":        # 90 fF over the whole sweep all the same
                    self.assertAlmostEqual(split[pin]["spans"]["same"]["ff"], 90.4, places=0)
                if verdict == "miss":
                    self.assertAlmostEqual(split["graded_ff"], 140.0, places=1)
                slow = g.r9(m, vcm, "u")
                self.assertEqual(slow["verdict"], "no verdict")
                self.assertLess(slow["graded_ff"], an.LIMIT_R9_FF)
                self.assertIn("settling failed", " ".join(slow["unqualified"]))
                self.assertEqual(g.r9(m, vcm, "c")["verdict"], "pass")


class RecordTest(unittest.TestCase):
    def test_a_row_with_a_miss_is_missed_and_one_without_needs_every_verdict(self):
        row = lambda p, m, n: record.row_result(  # noqa: E731
            {"pass": p, "miss": m, "no verdict": n, "n": p + m + n})
        self.assertEqual(row(0, 270, 0), "**MISSED at 270/270**")
        self.assertEqual(row(0, 268, 2), "**MISSED at 268/270**; 2 without a verdict, 0 pass")
        self.assertEqual(row(268, 0, 2), "**no result: 2 without a verdict**, 268 pass")
        self.assertEqual(row(270, 0, 0), "met at the sampled values, 270/270")

    def test_record_renders_from_graded_points(self):
        main = g.grade_run({KEY: good_unit()}, {}, {KEY: r9_unit(drift=0.01)}, {}, {})
        steps = g.step_check(main, main, {"r56": [KEY], "r9": [KEY]})
        result = {
            "campaign": "example", "commit": "0" * 40, "pdk_revision": "r",
            "dut": {"id": "d", "deck": "array.body.spice", "netlist_sha256": "0" * 64,
                    "params": {"dut_ib": 2e-5}, "core": "core"},
            "r9_times_ns": {"last_fall_ends": an.T_FALL_END, "readings": an.T_R9,
                            "shorter_dwell_earlier_by": an.R9_EARLY_NS},
            "provenance": {}, "control": {}, "control_r9": {}, "control_invalidates": {},
            "step_check": steps, "points": main}
        text = record.render(result)
        self.assertIn("E1 at 6.15 ns and E8 at 13.15 ns", text)
        self.assertIn("| 10.15 pF | 80 | 1/135 | 7 |", text)
        self.assertIn("a term at 1/270 points", text)
        self.assertIn(f"| `{KEY}` | `vinp` | same direction, whole | graded | E4→E6 |", text)
        csv = record.directions_csv(result).splitlines()
        self.assertEqual(len(csv), 1 + 2 * 4 * 2)
        json.dumps(result)


if __name__ == "__main__":
    unittest.main()
