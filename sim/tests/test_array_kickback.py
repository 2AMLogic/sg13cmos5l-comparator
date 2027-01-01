"""The array-source kickback bench and its grading rules. No PDK needed."""

import copy
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))

from kltsim import array_grade as g  # noqa: E402
from kltsim import array_kickback as ak  # noqa: E402

CIRCUIT = ak.BENCH.read_text()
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
    # R9: 40 fF on each pin plus a steady 0.1 fC/ns of charge leaving the pin
    levels = {"p": [1, 1, -1, 1, 1, -1, 1, 1], "n": [-1, -1, 1, -1, 1, -1, 1, 1]}
    for pin in "pn":
        for k, level in enumerate(levels[pin]):
            v = 0.6 + 0.05 * level
            m[f"c_v{pin}_{k}"] = v
            m[f"c_q{pin}_{k}"] = -(40e-15 * v) / 1e-12 + 1e-4 * k
    return m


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
        unit = good_unit()
        for name, value in g.control_expected(10.15).items():
            unit[name] = value
        for pin, cap in (("p", ak.CTL_CKP), ("n", ak.CTL_CKN)):
            for k in range(8):
                unit[f"c_q{pin}_{k}"] = -cap * unit[f"c_v{pin}_{k}"] / 1e-12
        unit["ws_err_t0"] = g.control_expected(10.15)["r6s_t0"]
        control = {}
        for key in g.grid_keys(control=True):
            _, _, vdd, cs, vcm = g.split_key(key)
            u = copy.deepcopy(unit)
            u.update(vdd_meas=vdd, vcm_meas=vcm, cs_pf=cs, vfs=ak.full_overdrive(vdd, vcm))
            for arm in ak.ARMS:
                u[f"{arm}_prog_pre"] = -u["vfs"]
            for name, value in g.control_expected(cs).items():
                u[name] = value
            u["ws_err_t0"] = g.control_expected(cs)["r6s_t0"]
            control[key] = u
        self.assertEqual({k: v for k, v in g.control_failures(control).items() if v}, {})
        control["tt/27/1.32/12.00/0.700"]["a_gdepp_max"] *= 1.02      # 2 % off
        self.assertEqual({k: v for k, v in g.control_failures(control).items() if v},
                         {(12.0, 0.7): {"R5"}})
        del control["tt/27/1.08/10.15/0.500"]
        self.assertEqual(g.control_failures(control)[(10.15, 0.5)], {"R5", "R6", "R9"})
        graded = g.grade_unit(good_unit(), KEY, {"R5"})
        self.assertEqual(graded["r5"]["a"]["verdict"], "no verdict")
        self.assertEqual(graded["r9"]["verdict"], "pass")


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
        for pin in "pn":
            for k in range(8):
                m[f"c_q{pin}_{k}"] = -(99.5e-15 * m[f"c_v{pin}_{k}"]) / 1e-12 + 1e-4 * k
        self.assertEqual(g.r9(m)["verdict"], "no verdict")    # 99.5 + 1.0 > 100
        for pin in "pn":
            for k in range(8):
                m[f"c_q{pin}_{k}"] = -(102e-15 * m[f"c_v{pin}_{k}"]) / 1e-12 + 1e-4 * k
        self.assertEqual(g.r9(m)["verdict"], "miss")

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
