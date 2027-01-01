"""The array-source kickback bench and its grading rules. No PDK needed."""

import copy
import dataclasses
import gzip
import hashlib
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
    array_against_note as note,
    array_grade as g,
    array_kickback as ak,
    array_record,
)

CIRCUIT = ak.BENCH.read_text()
ARCHIVE = ak.EXPERIMENT / "campaigns" / "20270101-182110-83d5164"
KEY = "tt/27/1.20/10.15/0.600"


def subckt_elements(name: str) -> list[list[str]]:
    body = re.search(rf"^\.subckt {name} .*?^\.ends", CIRCUIT, flags=re.M | re.S).group(0)
    return [ln.split() for ln in body.splitlines()[1:-1] if ln and ln[0] not in "*."]


def good_unit() -> dict:
    """A unit in which every graded run qualifies, R5 reads 2 mV and R9 40 fF."""
    m = {"temp_meas": 27.0, "vdd_meas": 1.2, "vcm_meas": 0.6, "cs_pf": 10.15,
         "vfs": ak.full_overdrive(1.2, 0.6), "cal_hold_max": 0.0, "c_dout_end": 1.0}
    for arm, cfg in ak.ARMS.items():
        m.update({
            f"{arm}_prog": cfg["x"], f"{arm}_prog_max": cfg["x"], f"{arm}_prog_min": cfg["x"],
            f"{arm}_prog_pre": -m["vfs"], f"{arm}_err_pre": 1e-6,
            f"{arm}_err_t0": 0.01 * cfg["x"], f"{arm}_err_cap": -1e-6,
            f"{arm}_dout_s1": 0.0, f"{arm}_dout_pre": 0.0, f"{arm}_dout_m1": 0.0,
            f"{arm}_dout_t0": 0.0, f"{arm}_dout_end": 1.0,
            f"{arm}_doutb_t0": 1.0, f"{arm}_doutb_end": 0.0,
            f"{arm}_td": 1.2e-9, f"{arm}_tdb": 1.1e-9,
        })
        if cfg["trim"]:
            for pin in "pn":
                m[f"{arm}_trim{pin}_max"] = m[f"{arm}_trim{pin}_min"] = 1e-4
        if cfg["s2"]:
            m[f"{arm}_lp_pre"], m[f"{arm}_ln_pre"] = 0.001, 1.2
    for arm in ak.R5_ARMS:
        for pin in "pn":
            m[f"{arm}_dep{pin}_t0"] = 1e-7
            for label, hi, lo in (("gdep", 1.5e-3, -2.0e-3), ("udep", 1.5e-3, -2.2e-3),
                                  ("gq", 1e-3, -15e-3), ("uq", 1e-3, -20e-3),
                                  ("rdep", 25e-3, -18e-3)):
                m[f"{arm}_{label}{pin}_max"], m[f"{arm}_{label}{pin}_min"] = hi, lo
    for pair in ak.R6_PAIRS:
        m[f"r6{pair}_t0"], m[f"r6{pair}_cap"] = 1e-6, 5e-6
    m["r6b_cap"] = -9e-6
    set_r9(m, 40, 40, drift=0.1)
    return m


def set_r9(m: dict, cp: float, cn: float, drift: float = 0) -> None:
    """Linear capacitors (fF) with steady charge leaving each pin (fC/ns)."""
    levels = {"p": [1, 1, -1, 1, 1, -1, 1, 1], "n": [-1, -1, 1, -1, 1, -1, 1, 1]}
    for pin, cap in (("p", cp), ("n", cn)):
        for k, level in enumerate(levels[pin]):
            v = m["vcm_meas"] + 0.05 * level
            m[f"c_v{pin}_{k}"] = v
            m[f"c_q{pin}_{k}"] = (-cap * v + drift * k) / 1e3
            if 1 <= k <= 6:
                m[f"c_i{pin}_{k}"] = -drift * 1e-6
                m[f"c_v{pin}_early_{k}"] = v
                m[f"c_q{pin}_early_{k}"] = (-cap * v + drift * (k - 0.4)) / 1e3


def good_controls() -> dict:
    controls = {}
    for key in g.grid_keys(control=True):
        _, _, vdd, cs, vcm = g.split_key(key)
        m = good_unit()
        m.update(vdd_meas=vdd, vcm_meas=vcm, cs_pf=cs, vfs=ak.full_overdrive(vdd, vcm))
        for arm in ak.ARMS:
            m[f"{arm}_prog_pre"] = -m["vfs"]
        m.update(g.control_expected(cs))
        for w, wo, _ in ak.R6_PAIRS.values():
            m[f"{w}_err_t0"] = m["r6s_t0"]
            m[f"{wo}_err_cap"] = m["a_err_cap"]
            m[f"{w}_err_cap"] = m["a_err_cap"] + m["r6s_cap"]
        set_r9(m, 50, 80)
        controls[key] = m
    return controls


class BenchTest(unittest.TestCase):
    def test_each_pin_meets_its_source_and_its_dut_only(self):
        pins = ak.pin_elements(CIRCUIT)
        self.assertEqual(len(pins), 14)           # seven arms, two pins each
        for pin, elements in pins.items():
            fixtures = [e for e in elements if re.match(r"X[sf]", e)]
            duts = [e for e in elements if e not in fixtures]
            self.assertEqual((len(fixtures), len(duts)), (1, 1), (pin, elements))
        # inside the fixture the pin meets the 0 V ammeter and nothing else
        on_pin = [e[0] for e in subckt_elements("pinfix") if "pin" in e[1:3]]
        self.assertEqual(on_pin, ["vk"])
        # the trim reads the pin in an expression and drives only its own node
        self.assertFalse([e for e in subckt_elements("trim") if "pin" in e[1:3]])
        for e in subckt_elements("trimmed"):
            if "p" in e[1:-1] or "n" in e[1:-1]:
                self.assertIn(e[-1], ("trim", "pinfix"), e)

    def test_no_switch_no_helper_and_initial_conditions_only_on_pins(self):
        names = [ln.split()[0].lower() for ln in CIRCUIT.splitlines()
                 if ln and ln[0] not in "*."]
        self.assertFalse([n for n in names if n[0] in "sw"])
        resistors = [ln.split() for ln in CIRCUIT.splitlines() if ln[:1] in ("R", "r")]
        self.assertEqual({r[0] for r in resistors}, {"Rs", "Rq", "Ri"})
        ic = re.findall(r"v\((\w+)\)=", "\n".join(
            ln for ln in CIRCUIT.splitlines() if ln.startswith(".ic")))
        self.assertEqual(sorted(ic), sorted(ak.pin_elements(CIRCUIT)))
        self.assertNotIn("uic", ak.TRAN + ak.TRAN_HALF)

    def test_control_replaces_every_dut(self):
        control = ak.control_circuit(CIRCUIT)
        self.assertEqual(len(re.findall(r"\bctl_dut\b", control)), 7)
        self.assertNotIn("comparator_dut", "\n".join(
            ln for ln in control.splitlines() if not ln.startswith("*")))

    def test_requests_cover_the_grid(self):
        request = ak.request_for("array", False, ak.TRAN)
        corners = request["corners"]
        units = (len(corners["process"]) * len(corners["supply_v"]["vsup"])
                 * len(corners["temperature_c"]) * len(corners["params"]["cs"]))
        self.assertEqual(units, 270)
        self.assertEqual(len(g.grid_keys()), 270)
        self.assertEqual(sorted(set(zip(corners["params"]["cs"], corners["params"]["dut_vcm"]))),
                         sorted((c * 1e-12, v) for c, v in ak.CASES))
        self.assertEqual(len(g.grid_keys(control=True)), 18)
        names = [m["name"] for m in request["measurements"]]
        self.assertEqual(len(names), len(set(names)))
        control = [m["name"] for m in ak.measurement_cards(control=True)]
        self.assertEqual(sorted(set(names) - set(control)),
                         sorted(f"{arm}_{node}_pre" for arm in ("a", "b", "ws", "wb")
                                for node in ("lp", "ln")))

    def test_full_overdrive_table_of_the_record(self):
        table = {(1.08, 0.5): 0.920, (1.08, 0.6): 0.920, (1.08, 0.7): 0.760,
                 (1.20, 0.5): 1.000, (1.20, 0.6): 1.022, (1.20, 0.7): 1.000,
                 (1.32, 0.5): 1.000, (1.32, 0.6): 1.124, (1.32, 0.7): 1.124}
        for (vdd, vcm), want in table.items():
            self.assertAlmostEqual(ak.full_overdrive(vdd, vcm), want, places=3)
        self.assertIn("min({a_top}*v(vdd), 2*min(v(cm), v(vdd)-v(cm)))", CIRCUIT)
        self.assertIn(f".param a_top={ak.A_TOP}", CIRCUIT)


class ControlTest(unittest.TestCase):
    def test_expected_values_include_the_resistor(self):
        exp = g.control_expected(10.15)
        self.assertAlmostEqual(exp["a_gdepp_max"] * 1e3, 8.954, places=3)
        self.assertAlmostEqual(exp["a_gdepn_min"] * 1e3, -5.969, places=3)
        self.assertAlmostEqual(exp["a_gqp_max"] * 1e3, 30.0)
        self.assertAlmostEqual(exp["a_gqn_min"] * 1e3, -20.0)
        self.assertAlmostEqual(exp["r6b_cap"] * 1e6, 492.6, places=1)
        exp = g.control_expected(12.0)
        self.assertAlmostEqual(exp["a_gdepp_max"] * 1e3, 8.499, places=3)
        self.assertAlmostEqual(exp["r6s_t0"] * 1e6, 416.7, places=1)
        # charge alone would read 2.954 mV, not 8.954 mV
        self.assertAlmostEqual(ak.CTL_IP * ak.RS_OHM * 1e3, 6.0)

    def test_failed_control_invalidates_its_row_for_that_case(self):
        control = good_controls()
        self.assertEqual({k: v for k, v in g.control_failures(control).items() if v}, {})
        control["tt/27/1.32/12.00/0.700"]["a_gdepp_max"] *= 1.02      # 2 % off
        self.assertEqual({k: v for k, v in g.control_failures(control).items() if v},
                         {(12.0, 0.7): {"R5"}})
        del control["tt/27/1.08/10.15/0.500"]
        self.assertEqual(g.control_failures(control)[(10.15, 0.5)], {"R5", "R6", "R9"})
        graded = g.grade_unit(good_unit(), KEY, {"R5"})
        self.assertEqual(graded["r5"]["a"]["verdict"], "no verdict")
        self.assertEqual(graded["r9"]["verdict"], "pass")

    def test_control_faults_withhold_only_the_affected_row_and_case(self):
        for row, name, value in (
                ("R5", "a_gdepp_min", -0.030), ("R5", "b_gdepn_max", 0.030),
                ("R5", "b_gqp_min", -0.031), ("R5", "a_gqn_max", 0.021),
                ("R5", "a_gqn_max", None), ("R5", "b_dout_end", 0),
                ("R6", "ws_err_pre", 5e-6), ("R6", "nb_err_pre", None),
                ("R6", "ws_err_cap", 0), ("R6", "r6b_t0", None),
                ("R9", "c_dout_end", 0), ("R9", "c_ip_5", 2e-6),
                ("R9", "c_qn_early_2", None), ("R9", "c_vp_2", 0.65)):
            with self.subTest(name=name, value=value):
                controls = good_controls()
                controls[KEY][name] = value
                invalid = g.control_failures(controls)
                self.assertEqual({k: v for k, v in invalid.items() if v}, {(10.15, 0.6): {row}})
                unit = g.grade_unit(good_unit(), KEY, invalid[(10.15, 0.6)])
                for arm in ak.R5_ARMS:
                    self.assertEqual(unit["r5"][arm]["verdict"],
                                     "no verdict" if row == "R5" else "pass")
                self.assertEqual(unit["r6_term_uv"] is None, row == "R6")
                self.assertEqual(unit["r9"]["verdict"], "no verdict" if row == "R9" else "pass")

    @unittest.skipUnless(shutil.which("ngspice"), "ngspice unavailable")
    def test_ngspice_slow_load_cannot_pass_as_a_small_capacitance(self):
        # Single nominal control, no PDK. A slow 200 fF branch is almost
        # invisible to the 0.8 ns samples but still draws current there.
        body = ak.body_for("array_control", True, ak.dut_mod.load())
        cards = [card["spice"] for card in ak.measurement_cards(control=True)]
        with tempfile.TemporaryDirectory() as tmp:
            deck = Path(tmp) / "control.spice"
            for extra in ("", "Rtest cp stub 50k\nCtest stub 0 200f"):
                deck.write_text("\n".join([body, extra, ".tran " + ak.TRAN, *cards, ".end", ""]))
                run = subprocess.run(["ngspice", "-b", str(deck)], cwd=tmp, text=True,
                                     capture_output=True, check=True, timeout=30)
                m = {name: float(v) for name, v in re.findall(
                    r"^(\w+)\s+=\s+([-+.0-9eE]+)", run.stdout, re.MULTILINE)}
                failed = [ln for ln in g.check_control(m, KEY) if not ln["ok"]]
                if not extra:
                    self.assertEqual(failed, [])
                    self.assertEqual(g.r9(m)["verdict"], "pass")
                else:
                    block = g.r9(m)
                    self.assertLess(block["graded_ff"] + block["drift_bound_ff"], ak.LIMIT_R9_FF)
                    self.assertEqual(block["verdict"], "no verdict")
                    self.assertIn("settling failed", " ".join(block["unqualified"]))
                    self.assertEqual({ln["row"] for ln in failed}, {"R9"})


class GradingTest(unittest.TestCase):
    def test_good_unit_qualifies_and_grades(self):
        unit = g.grade_unit(good_unit(), KEY, set())
        for arm in ak.R5_ARMS:
            self.assertEqual(unit["r5"][arm]["unqualified"], [])
            self.assertEqual(unit["r5"][arm]["verdict"], "pass")
            self.assertAlmostEqual(unit["r5"][arm]["graded_mv"], 2.0)
            self.assertAlmostEqual(unit["r5"][arm]["p"]["signed_fc"], -15.0)
            self.assertAlmostEqual(unit["r5"][arm]["decision_ns"], 1.2)
        self.assertEqual(unit["r6"]["s"]["unqualified"], [])
        self.assertAlmostEqual(unit["r6"]["s"]["diff_uv"], 5.0)
        self.assertAlmostEqual(unit["r6_term_uv"], -9.0)      # larger magnitude, signed

    def test_limit_is_inclusive_and_a_miss_is_a_miss(self):
        m = good_unit()
        m["a_gdepp_min"] = -2.4e-3
        self.assertEqual(g.r5(m, "a")["verdict"], "pass")
        m["a_gdepn_max"] = 2.4001e-3
        self.assertEqual(g.r5(m, "a")["verdict"], "miss")

    def test_each_failed_check_withholds_the_verdict(self):
        cases = {
            "pin differential": {"b_err_t0": 0.021 * 0.1},
            "not low before t0": {"b_dout_t0": 0.2},
            "did not cross": {"b_td": None},
            "after the clock fell": {"b_tdb": 3.08e-9},
            "not high at the end": {"b_doutb_end": 0.5},
            "trim control not off": {"cal_hold_max": 1e-3},
            "source p moved": {"b_trimp_max": 1e-4 + 2e-9},
            "programme moved": {"b_prog_max": 0.1 + 2e-9},
            "S1 did not": {"b_dout_s1": 0.9},
            "preceding pin differential": {"b_err_pre": 0.03},
            "latch nodes": {"b_lp_pre": 1.2, "b_ln_pre": 0.0},
            "no value": {"b_dout_m1": None},
        }
        for reason, change in cases.items():
            m = good_unit()
            m.update(change)
            block = g.r5(m, "b")
            self.assertEqual(block["verdict"], "no verdict", reason)
            self.assertTrue(any(reason in why for why in block["unqualified"]),
                            (reason, block["unqualified"]))
        # exactly 2 % is inside
        m = good_unit()
        m["b_err_t0"] = -0.02 * 0.1
        self.assertEqual(g.qualify(m, "b"), [])

    def test_with_arm_is_checked_against_the_sources_it_shares(self):
        m = good_unit()
        m["ns_trimn_min"] -= 1e-6
        self.assertTrue(any("source n moved" in why for why in g.qualify(m, "ws")))
        self.assertEqual(g.qualify(m, "wb"), [])

    def test_residue_on_the_with_arm_is_reported_and_keeps_the_point(self):
        m = good_unit()
        m["ws_err_t0"] = 5e-6                      # 5 % of 0.1 mV
        self.assertTrue(any("pin differential" in why for why in g.qualify(m, "ws")))
        unit = g.grade_unit(m, KEY, set())
        self.assertEqual(unit["r6"]["s"]["unqualified"], [])
        self.assertTrue(unit["r6"]["s"]["with_outside_2pct"])
        self.assertAlmostEqual(unit["r6"]["s"]["with_departure_t0_uv"], 5.0)
        self.assertIsNotNone(unit["r6_term_uv"])

    def test_one_last_digit_of_a_held_trim_is_not_a_moved_source(self):
        # Both pairs are exactly 1 nV apart as reported; in binary floating
        # point one difference is above 1e-9 and the other below.
        for hi, lo in ((0.000207063, 0.000207062), (0.000183494, 0.000183493)):
            m = good_unit()
            m["b_trimp_max"], m["b_trimp_min"] = hi, lo
            self.assertEqual(g.qualify(m, "b"), [])
        m = good_unit()
        m["b_trimp_max"], m["b_trimp_min"] = 0.000207064, 0.000207062
        self.assertEqual(g.qualify(m, "b"), ["source p moved"])

    def test_arms_must_agree_before_the_preceding_strobe(self):
        m = good_unit()
        m["ws_err_pre"] = m["ns_err_pre"] + 2e-6
        why = g.r6(m, "s")["unqualified"]
        self.assertEqual(len(why), 1)
        self.assertIn("arms differ before the preceding strobe", why[0])

    def test_r6_term_needs_both_pairs(self):
        m = good_unit()
        m["ns_err_t0"] = 5e-6                      # the run without: 5 % of 0.1 mV
        unit = g.grade_unit(m, KEY, set())
        self.assertTrue(unit["r6"]["s"]["unqualified"])
        self.assertEqual(unit["r6"]["b"]["unqualified"], [])
        self.assertIsNone(unit["r6_term_uv"])
        self.assertAlmostEqual(unit["r6"]["s"]["diff_uv"], 5.0)   # still reported

    def test_r6_readings_and_early_reading_flag(self):
        m = good_unit()
        block = g.r6(m, "b")
        self.assertAlmostEqual(block["with_v"], 0.1 - 1e-6)
        self.assertFalse(block["read_before_decision"])
        m["nb_td"] = 2.06e-9
        self.assertTrue(g.r6(m, "b")["read_before_decision"])

    def test_r9_cancels_steady_drift_and_uses_the_drift_bound(self):
        block = g.r9(good_unit())
        for pin in "pn":
            self.assertAlmostEqual(block[pin]["antiphase_ff"], 40.0, places=6)
            self.assertAlmostEqual(block[pin]["common_ff"], 40.0, places=6)
        self.assertAlmostEqual(block["drift_bound_ff"], 1.0, places=6)   # 0.1 fC / 0.1 V
        self.assertEqual(block["verdict"], "pass")
        m = good_unit()
        set_r9(m, 99.5, 99.5, drift=0.1)
        self.assertEqual(g.r9(m)["verdict"], "no verdict")
        set_r9(m, 103, 103, drift=0.1)
        self.assertEqual(g.r9(m)["verdict"], "miss")

    def test_r9_requires_each_endpoint_and_dwell_comparison(self):
        for pin in "pn":
            for k in range(1, 7):
                for name, fault in ((f"c_i{pin}_{k}", 2e-6), (f"c_i{pin}_{k}", None),
                                    (f"c_q{pin}_early_{k}", 0.0),
                                    (f"c_v{pin}_early_{k}", None)):
                    with self.subTest(name=name, fault=fault):
                        m = good_unit()
                        m[name] = fault
                        block = g.r9(m)
                        self.assertEqual(block["verdict"], "no verdict")
                        self.assertIn("settling", " ".join(block["unqualified"]))

    def test_zero_span_withholds_one_row_without_aborting_campaign(self):
        for pin in "pn":
            for phase in ("", "early_"):
                for step in (1, 2, 4, 5):
                    m = good_unit()
                    stem = f"c_v{pin}_{phase}"
                    m[stem + str(step + 1)] = m[stem + str(step)]
                    unit = g.grade_run({KEY: m}, {}, {})[KEY]
                    self.assertEqual(unit["r9"]["verdict"], "no verdict")
                    self.assertIn("zero", " ".join(unit["r9"]["unqualified"]))
                    self.assertEqual(unit["r5"]["a"]["verdict"], "pass")
                    self.assertIsNotNone(unit["r6_term_uv"])

    def test_corner_not_applied_withholds_everything(self):
        m = good_unit()
        m["vcm_meas"] = 0.5
        unit = g.grade_unit(m, KEY, set())
        self.assertEqual({unit["r5"]["a"]["verdict"], unit["r5"]["b"]["verdict"],
                          unit["r9"]["verdict"]}, {"no verdict"})
        self.assertIsNone(unit["r6_term_uv"])

    def test_missing_or_errored_unit_is_not_a_pass(self):
        data = {k: good_unit() for k in [KEY]}
        run = g.grade_run(data, {}, {})
        self.assertEqual(run[KEY]["r5"]["a"]["verdict"], "pass")
        other = "ss/-40/1.08/12.00/0.500"
        self.assertEqual(run[other]["r5"]["a"]["verdict"], "no verdict")
        self.assertEqual(run[other]["r9"]["verdict"], "no verdict")
        run = g.grade_run(data, {KEY: "timeout"}, {})
        self.assertIn("did not complete", run[KEY]["r9"]["unqualified"][0])

    def test_verdict_that_depends_on_the_step_is_withdrawn(self):
        main = {k: g.grade_unit(good_unit(), KEY, set()) for k in g.grid_keys()}
        half = copy.deepcopy(main)
        half[KEY]["r5"]["a"].update(graded_mv=2.5, verdict="miss")
        steps = g.step_check(main, half, g.grid_keys())
        self.assertEqual([(c["point"], c["row"]) for c in steps["verdict_changes"]],
                         [(KEY, "R5 0.1 mV")])
        self.assertEqual(steps["units_not_run"], [])
        # a unit the half-step run did not complete is not compared, and says so
        partial = g.step_check(main, half, [k for k in g.grid_keys() if k != KEY])
        self.assertEqual(partial["verdict_changes"], [])
        self.assertEqual(partial["units_not_run"], [KEY])
        self.assertEqual(partial["units_compared"], 269)
        self.assertAlmostEqual(
            steps["tolerance"]["R5 0.1 mV, larger pin (mV)"]["max_abs_change"], 0.5)
        g.withdraw(main, steps["verdict_changes"])
        self.assertEqual(main[KEY]["r5"]["a"]["verdict"], "no verdict")
        self.assertEqual(main[KEY]["r5"]["b"]["verdict"], "pass")


class ConsumerNoteTest(unittest.TestCase):
    def test_counts_only_eligible_results(self):
        controls = good_controls()
        controls[KEY]["c_dout_end"] = 0
        invalid = g.control_failures(controls)
        points = {}
        for k in g.grid_keys():
            _, temp, vdd, cs, vcm = g.split_key(k)
            m = good_unit()
            m.update(temp_meas=temp, vdd_meas=vdd, vcm_meas=vcm, cs_pf=cs,
                     vfs=ak.full_overdrive(vdd, vcm))
            for arm in ak.ARMS:
                m[f"{arm}_prog_pre"] = -m["vfs"]
            set_r9(m, 40, 40)
            if k == KEY:
                m["r6s_cap"] = None
                m["a_depp_t0"] = None
            points[k] = g.grade_unit(m, k, invalid[cs, vcm])
        points[KEY]["r6"]["b"]["unqualified"] = ["control failed"]
        report = note.render({"campaign": "example", "points": points})
        self.assertIn("45 pass, 0 miss and 45 have no verdict", report)
        self.assertIn("| 0.1 mV | 2.00 to 2.00 mV | 269 | 0 | 1 |", report)
        self.assertEqual(report.count("269/270 pairs qualify"), 2)
        self.assertIn("269 of 269 comparable points", report)

    def test_empty_and_withdrawn_results_never_claim_grid_coverage(self):
        for points in ({}, {KEY: g.missing_unit("missing")},
                       {KEY: g.grade_unit(good_unit(), KEY, {"R5", "R6", "R9"})}):
            report = note.render({"campaign": "example", "points": points})
            self.assertIn("0 pass, 0 miss and 90 have no verdict", report)
            self.assertIn("0/270 pairs qualify", report)
            self.assertIn("| 100 mV | no eligible readings | 0 | 0 | 270 |", report)

    def test_own_start_can_change_the_verdict(self):
        m = good_unit()
        m.update(a_gdepp_min=-2.4e-3, a_depp_t0=1e-6)
        report = note.render({"campaign": "example", "points": {KEY: g.grade_unit(m, KEY, set())}})
        self.assertIn("reference changes 1 R5 verdict", report)


class CampaignTest(unittest.TestCase):
    def test_build_preserves_graded_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign = Path(tmp)
            (campaign / "results.json").write_text("{}")
            with self.assertRaisesRegex(SystemExit, "already graded"):
                ak.build(campaign)
            self.assertFalse((campaign / "array.request.json").exists())

    def test_archive_preserves_kickback_and_withholds_unverified_load(self):
        original = json.loads((ARCHIVE / "results.json").read_bytes())
        result = g.evaluate(ARCHIVE)
        self.assertEqual(result["step_check"]["units_compared"], 270)
        self.assertEqual(result["control_invalidates"],
                         {f"{cs:.2f}/{vcm:.3f}": ["R9"] for cs, vcm in ak.CASES})
        for key, point in result["points"].items():
            for field in ("r5", "r6", "r6_term_uv"):
                self.assertEqual(point[field], original["points"][key][field])
            self.assertEqual(point["r9"]["verdict"], "no verdict")
            self.assertIn("settling unverified", " ".join(point["r9"]["unqualified"]))
        for record in (result, original):
            report = note.render(record)
            self.assertIn("0 pass, 0 miss and 90 have no verdict", report)
            self.assertIn("6.85 µV. The R5 verdicts are unchanged", report)
        # The archive ran the port. sim/dut.json has bound another DUT since (DR-0005).
        self.assertNotEqual(result["dut"]["netlist_sha256"], ak.dut_mod.load().netlist_sha256)
        for field in ("id", "netlist_sha256", "params"):
            self.assertEqual(result["dut"][field], original["dut"][field])
        record = array_record.render(result)
        self.assertIn("settling unverified", record)
        self.assertIn("12 cards for 12 core devices, `ng=1`, no junction geometry", record)
        with self.assertRaisesRegex(ValueError, "predate R9"):
            array_record.render(original)

    def test_run_must_match_request_and_body(self):
        envelope = json.loads(g.envelope_bytes(ARCHIVE, "array"))
        with self.assertRaisesRegex(SystemExit, "netlist"):
            g.provenance(ARCHIVE, "array_halfstep", envelope)
        with tempfile.TemporaryDirectory() as tmp:
            campaign = Path(tmp)
            for suffix in ("body.spice", "request.json"):
                shutil.copy(ARCHIVE / f"array.{suffix}", campaign)
            path = campaign / "array.request.json"
            request = json.loads(path.read_bytes())
            request["analysis"]["args"] = ak.TRAN_HALF
            path.write_text(json.dumps(request))
            with self.assertRaisesRegex(SystemExit, "request"):
                g.provenance(campaign, "array", envelope)
            (campaign / "array.body.spice").write_text("* wrong bench")
            with self.assertRaisesRegex(SystemExit, "netlist"):
                g.provenance(campaign, "array", envelope)
        envelope["environment"]["request_identity"] = "wrong"
        with self.assertRaisesRegex(SystemExit, "request identity"):
            g.provenance(ARCHIVE, "array", envelope)

    def test_stale_gzip_cannot_hide_a_resumed_half_step(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ak, "EXPERIMENT", Path(tmp)):
            campaign = Path(tmp) / "resumed"
            campaign.mkdir()
            for run in ak.RUNS:
                for suffix in ("body.spice", "request.json", "envelope.json.gz"):
                    shutil.copy(ARCHIVE / f"{run}.{suffix}", campaign)

            # A newly completed half-step unit changes the main R5 verdict.
            run = "array_halfstep"
            raw = g.envelope_bytes(campaign, run)
            plain = campaign / f"{run}.envelope.json"
            plain.write_bytes(raw)
            self.assertEqual(g.envelope_bytes(campaign, run), raw)
            envelope = json.loads(raw)
            key = "tt/-40/1.08/10.15/0.500"
            unit = next(c for c in envelope["corners"] if g.unit_key(c) == key)
            next(m for m in unit["measurements"] if m["name"] == "a_dout_end")["value"] = 0
            plain.write_text(json.dumps(envelope))

            # The stale gzip predates the launch of that unit's entire shard.
            remote = envelope["environment"]["remote"]
            fleet = remote["fleet"]
            job = next(j for j in fleet if j["job_id"] == unit["job_id"])
            fleet[fleet.index(job)] = None
            remote["unlaunched_shards"] = 1
            for corner in envelope["corners"]:
                if corner["job_id"] == job["job_id"]:
                    corner.update(status="error", measurements=[], job_id=None)
            envelope.update(errored=60, passed=210)
            packed = campaign / f"{run}.envelope.json.gz"
            packed.write_bytes(gzip.compress(json.dumps(envelope).encode(), compresslevel=1))
            with self.assertRaisesRegex(SystemExit, "array_halfstep.*conflicting"):
                g.grade(campaign)
            self.assertFalse((campaign / "results.json").exists())
            self.assertFalse((ak.EXPERIMENT / "records" / "resumed.md").exists())
            packed.rename(campaign / "partial.gz")
            result = g.evaluate(campaign)
            self.assertEqual(result["step_check"]["units_compared"], 270)
            self.assertEqual(result["points"][key]["r5"]["a"]["verdict"], "no verdict")

    def test_process_swap_on_a_complete_grid_is_refused(self):
        envelope = json.loads(g.envelope_bytes(ARCHIVE, "array"))
        points = {g.unit_key(c): c for c in envelope["corners"]}
        ss = points["ss/-40/1.08/12.00/0.500"]
        tt = points["tt/-40/1.08/12.00/0.500"]
        ss["process"], tt["process"] = tt["process"], ss["process"]
        self.assertCountEqual((g.unit_key(c) for c in envelope["corners"]), g.grid_keys())
        with self.assertRaisesRegex(SystemExit, "corner ID"):
            g.provenance(ARCHIVE, "array", envelope)

    def test_process_bundle_cannot_hide_behind_the_assigned_id(self):
        envelope = json.loads(g.envelope_bytes(ARCHIVE, "array"))
        key = "tt/-40/1.08/12.00/0.500"
        corner = next(c for c in envelope["corners"] if g.unit_key(c) == key)
        # A bundle can use the same library, process label and ID as a bare
        # mos_tt corner while selecting the mos_ss section of that library.
        digest = envelope["environment"]["models_lib_sha256"]
        for fields in ({"process_sections": ["mos_ss"], "process_section_lib_sha256": [digest]},
                       {"process_sections": ["mos_ss"]}, {"process_section_lib_sha256": [digest]}):
            with self.subTest(fields=fields), mock.patch.dict(corner, fields):
                self.assertRaisesRegex(SystemExit, "process_section",
                                       g.provenance, ARCHIVE, "array", envelope)

    def test_rounded_key_does_not_establish_corner_identity(self):
        envelope = json.loads(g.envelope_bytes(ARCHIVE, "array_control"))
        corner = next(c for c in envelope["corners"] if g.unit_key(c) == KEY)
        for field, value in (("process", "tt"), ("temperature_c", 27.01),
                             ("supply_v", {"vsup": 1.2001}),
                             ("params", {**corner["params"], "cs": 10.151e-12}),
                             ("params", {**corner["params"], "dut_vcm": 0.6001})):
            with self.subTest(field=field, value=value), mock.patch.dict(corner, {field: value}):
                self.assertEqual(g.unit_key(corner), KEY)
                with self.assertRaisesRegex(SystemExit, "corner ID"):
                    g.provenance(ARCHIVE, "array_control", envelope)

    def test_new_campaign_names_the_bound_dut(self):
        with tempfile.TemporaryDirectory() as tmp:
            ak.build(Path(tmp))
            dut = g.campaign_dut(Path(tmp))
        bound = ak.dut_mod.load()
        for field in ("dut_id", "netlist_sha256", "netlist_bytes", "params"):
            self.assertEqual(getattr(dut, field), getattr(bound, field))

    def test_batch_requests_pin_the_worker_without_a_local_store_marker(self):
        pin = json.loads((REPO / "sim/pdk.json").read_text())
        digest = hashlib.sha256(pin["revision"].encode()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict("os.environ", PDK_ROOT=tmp):
            campaign = Path(tmp) / "campaign"
            ak.build(campaign)
            for run in ak.RUNS:
                with self.subTest(run=run):
                    request = json.loads((campaign / f"{run}.request.json").read_bytes())
                    self.assertEqual(request["models"].get("pdk_expect"), {"stamp_sha256": digest})
                    self.assertIs(request["options"].get("require_pdk_match"), True)

    def test_only_the_original_measurements_allow_an_unpinned_request(self):
        run = "array_control"
        original = json.loads((ARCHIVE / f"{run}.request.json").read_bytes())
        current = ak.request_for(run, *ak.RUNS[run])
        self.assertEqual(g.validate_request(run, original), g.validate_request(run, current))
        for fields in (("models",), ("options",), ("models", "options")):
            # Drop the expected digest, the match flag or both, keeping
            # the new settling probes. None is the original request.
            altered = dict(current, **{field: original[field] for field in fields})
            with self.subTest(fields=fields), self.assertRaisesRegex(SystemExit, "request"):
                g.validate_request(run, altered)
        for invalid in (False, 1):
            current["options"]["require_pdk_match"] = invalid
            with self.subTest(invalid=invalid), self.assertRaisesRegex(SystemExit, "request"):
                g.validate_request(run, current)

    def test_all_decks_must_hold_the_graded_dut(self):
        """Each deck below matches its envelope's hash and is still refused."""
        bound = ak.dut_mod.load()
        other_bias = dataclasses.replace(bound, params={**bound.params, "dut_ib": 1e-5})
        altered = (ARCHIVE / "array.body.spice").read_text().replace("w=12u", "w=13u")
        cases = {
            "array_halfstep": (ak.body_for("array_halfstep", False, bound), "graded DUT"),
            "array_control": (ak.body_for("array_control", True, other_bias), "graded DUT"),
            "array": (altered, "cannot read the DUT netlist"),
        }
        for run, (deck, reason) in cases.items():
            with self.subTest(run=run), tempfile.TemporaryDirectory() as tmp:
                campaign = Path(tmp)
                shutil.copy(ARCHIVE / "array.body.spice", campaign)
                (campaign / f"{run}.body.spice").write_text(deck)
                envelope = {"environment": {
                    "netlist_sha256": hashlib.sha256(deck.encode()).hexdigest()}}
                with self.assertRaisesRegex(SystemExit, reason):
                    g.provenance(campaign, run, envelope)

    def test_decks_from_before_the_renumbering_differ_in_two_comments(self):
        dut = g.campaign_dut(ARCHIVE)
        for run, (control, _) in ak.RUNS.items():
            with self.subTest(run=run):
                archived = (ARCHIVE / f"{run}.body.spice").read_text().splitlines()
                current = ak.body_for(run, control, dut).splitlines()
                self.assertEqual(len(archived), len(current))
                changed = [pair for pair in zip(archived, current) if pair[0] != pair[1]]
                self.assertEqual(len(changed), 2)
                for old, new in changed:
                    self.assertTrue(old.startswith("* ") and new.startswith("* "))
                    self.assertIn("0006", new)
                    self.assertEqual(old, new.replace("0006", "0004"))

    def test_only_the_renumbered_comments_may_differ(self):
        """ngspice runs ``*#`` lines, so a comment is not ignored in general."""
        archived = (ARCHIVE / "array.body.spice").read_text()
        for extra in ("* a note\n", "*# set temp=27\n"):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as tmp:
                deck = archived + extra
                (Path(tmp) / "array.body.spice").write_text(deck)
                envelope = {"environment": {
                    "netlist_sha256": hashlib.sha256(deck.encode()).hexdigest()}}
                with self.assertRaisesRegex(SystemExit, "graded DUT"):
                    g.provenance(Path(tmp), "array", envelope)

    def test_every_contributing_job_requires_a_pinned_worker(self):
        envelope = json.loads(g.envelope_bytes(ARCHIVE, "array_halfstep"))
        fleet = envelope["environment"]["remote"]["fleet"]
        resumed = next(b for b in fleet if b.get("resumed"))
        worker = resumed.pop("worker_environment")
        with self.assertRaisesRegex(SystemExit, "worker PDK"):
            g.provenance(ARCHIVE, "array_halfstep", envelope)
        resumed["worker_environment"] = worker
        for field, value in (("stamp_sha256", "0" * 64), ("stamp_text", "wrong"),
                             ("stamp_scheme", "sources-sha256"), ("stamp_scope", "image"),
                             ("variant", "ihp-sg13g2")):
            with self.subTest(field=field), mock.patch.dict(worker["pdk"], {field: value}):
                self.assertRaisesRegex(SystemExit, f"worker PDK {field}",
                                       g.provenance, ARCHIVE, "array_halfstep", envelope)
        fleet.remove(resumed)
        with self.assertRaisesRegex(SystemExit, "no matching stamped worker"):
            g.provenance(ARCHIVE, "array_halfstep", envelope)
        single = json.loads(g.envelope_bytes(ARCHIVE, "array_control"))
        single["corners"][1]["corner_id"] = single["corners"][0]["corner_id"]
        with self.assertRaisesRegex(SystemExit, "no matching stamped worker"):
            g.provenance(ARCHIVE, "array_control", single)
        del single["environment"]["remote"]["worker_environment"]
        with self.assertRaisesRegex(SystemExit, "worker PDK"):
            g.provenance(ARCHIVE, "array_control", single)

    def test_unlaunched_shard_cannot_contribute_a_point(self):
        envelope = json.loads(g.envelope_bytes(ARCHIVE, "array"))
        remote = envelope["environment"]["remote"]
        skipped = remote["fleet"][0]["job_id"]
        remote["fleet"][0] = None
        remote["unlaunched_shards"] = 1
        with self.assertRaisesRegex(SystemExit, "no matching stamped worker"):
            g.provenance(ARCHIVE, "array", envelope)
        for c in envelope["corners"]:
            if c["job_id"] == skipped:
                c.update(status="error", measurements=[], job_id=None)
        evidence = g.provenance(ARCHIVE, "array", envelope)
        self.assertEqual(evidence["unlaunched_shards"], 1)
        self.assertEqual(len(evidence["job_ids"]), 2)
        self.assertEqual(len(g.unit_errors(envelope)), 90)


class AlignTest(unittest.TestCase):
    def test_a_pure_delay_between_the_arms_aligns_to_zero(self):
        from kltsim import array_align
        ts = [i * 1e-12 for i in range(4000)]

        def ring(t):  # any waveform; the "without" arm is the same one, 100 ps later
            return 0.0 if t < 1e-9 else (t - 1e-9) * 1e6 * 2.718281828 ** (-(t - 1e-9) / 1e-10)

        with_d = [ring(t) for t in ts]
        without_d = [ring(t - 100e-12) + 3e-6 for t in ts]  # plus 3 µV of real residue
        raw, lined = array_align.aligned(ts, with_d, without_d, 100e-12, 1.2e-9)
        self.assertGreater(abs(raw), 1e-5)
        self.assertAlmostEqual(lined, -3e-6, delta=1e-9)


if __name__ == "__main__":
    unittest.main()
