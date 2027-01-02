"""Reset-memory (R7) bench and grader, without a simulator.

Run from the repo root:  python3 -m unittest discover -s sim/tests
"""

import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kltsim import reset_memory as rm
from kltsim import reset_memory_evidence as evidence
from kltsim import reset_memory_grade as grade

REPO = rm.REPO
VDD, VCM = 1.2, 0.6
VFO = rm.full_overdrive(VDD, VCM)


def pin_readings(stage, differential, vcm=VCM):
    return {f"d_{stage}": differential, f"vp_{stage}": vcm + differential / 2,
            f"vn_{stage}": vcm - differential / 2}


def arm(level_uv, decision, s2=0):
    """Measurements of one qualifying probe that decides as named."""
    rails = {"high": (VDD, 0.0), "low": (0.0, VDD), "unresolved": (0.6, 0.55)}[decision]
    # before the probed strobe the outputs hold S1's decision, or S2's where there is one
    out = {**pin_readings("t0", level_uv * 1e-6), "prog": level_uv * 1e-6,
           "lp_t0": VDD, "ln_t0": VDD, "do_t0": VDD if s2 > 0 else 0.0,
           "dob_t0": 0.0 if s2 > 0 else VDD,
           "lp_s1": 0.0, "ln_s1": VDD, "do_s1": 0.0, "dob_s1": VDD,
           **pin_readings("s1", -VFO), "cal_max": 0.0, "sp_max": VCM, "sp_min": VCM, "sn_max": VCM,
           "sn_min": VCM, "lp_cap": rails[0], "ln_cap": rails[1], "do_cap": rails[0],
           "dob_cap": rails[1], "do_hold": rails[0], "dob_hold": rails[1], "tres": 1e-9}
    if s2:
        up, down = (VDD, 0.0) if s2 > 0 else (0.0, VDD)
        out.update({"lp_pre_s2": VDD, "ln_pre_s2": VDD, "do_pre_s2": 0.0, "dob_pre_s2": VDD,
                    **pin_readings("s2", s2 * VFO), "lp_s2": up, "ln_s2": down,
                    "do_s2": up, "dob_s2": down,
                    "cal_s2_max": 0.0, "sp_s2_max": VCM, "sp_s2_min": VCM,
                    "sn_s2_max": VCM, "sn_s2_min": VCM})
    return out


def history_values(name, threshold_uv, levels=(-20, -2, -0.5, 0.5, 2, 20), edit=None, clock=None,
                   estimate_uv=None):
    """Envelope values of a history whose threshold sits at ``threshold_uv``.

    The bracket probes are placed around ``estimate_uv``, the threshold itself
    unless given, so an estimate that missed can be built.
    """
    estimate_uv = threshold_uv if estimate_uv is None else estimate_uv
    values = {card["name"]: 0.0 for card in rm.measurement_cards([name])}
    values.update({f"{name}_est": estimate_uv * 1e-6, f"{name}_est_max": estimate_uv * 1e-6,
                   f"{name}_est_min": estimate_uv * 1e-6})
    cfg = rm.HISTORIES[name]
    spacing = 6.25e-9 * ((1 if cfg["s2"] else 2) + cfg["long"])
    for group in (0, 1):
        values.update({f"ck{name}{group}_{k}": v for k, v in (
            ("max", VDD), ("min", 0.0), ("rise", 80e-12), ("fall", 80e-12),
            ("high", 3.125e-9), ("space", spacing), ("low", spacing - 3.125e-9))})
    if clock:
        values.update(clock)
    specs = rm.arms(name)
    order = [specs[0], *specs[2:4], *specs[4:], specs[1]]
    for spec, offset in zip(order, levels):
        level = offset if spec["group"] == 0 else estimate_uv + offset
        probe = arm(level, "high" if level > threshold_uv else "low", rm.HISTORIES[name]["s2"])
        if cfg["idis"]:
            # the released sink moves the pins by mV at t0; the level is read before it starts
            probe.update({**pin_readings("still", level * 1e-6),
                          **pin_readings("t0", level * 1e-6 + 2e-3),
                          "sink_reset": 1.0, "sink_s3": 0.0, "np_on": VDD - 0.1, "nn_on": VDD,
                          "np_t0": VDD - 0.05, "nn_t0": VDD})
        if edit:
            edit(spec["name"], probe)
        values.update({f"{spec['name']}_{k}": v for k, v in probe.items()})
    return values


def history(name, threshold_uv, **kwargs):
    values = history_values(name, threshold_uv, **kwargs)
    return grade.grade_history(values, name, VDD, VFO, VCM)


def run_values(run, **thresholds):
    """A complete, qualified tt/27/1.20/10.15/0.600 corner."""
    values = {}
    for h in rm.RUNS[run]:
        values.update(history_values(h, thresholds.get(h, -30 if h == "dis" else 0)))
    values.update(vdd_meas=VDD, temp_meas=27.0, vcm_meas=VCM, cs_pf=10.15, vfo=1.02219)
    return values


class FullOverdriveTest(unittest.TestCase):
    def test_matches_the_consumers_table(self):
        table = {(1.08, 0.5): 0.92, (1.08, 0.7): 0.76, (1.2, 0.5): 1.0, (1.2, 0.6): 1.0222,
                 (1.2, 0.7): 1.0, (1.32, 0.5): 1.0, (1.32, 0.6): 1.1244, (1.32, 0.7): 1.1244}
        for (vdd, vcm), expected in table.items():
            self.assertAlmostEqual(rm.full_overdrive(vdd, vcm), expected, places=4)


class BracketTest(unittest.TestCase):
    def test_single_transition(self):
        b = grade.bracket([(-20, "low"), (-0.5, "low"), (0.5, "high"), (20, "high")])
        self.assertTrue(b["valid"])
        self.assertEqual((b["low"], b["high"]), (-0.5, 0.5))

    def test_unresolved_probe_inside_widens_the_bracket(self):
        b = grade.bracket([(-2, "low"), (-0.5, "unresolved"), (0.5, "high")])
        self.assertTrue(b["valid"])
        self.assertEqual((b["low"], b["high"]), (-2, 0.5))

    def test_reasons_for_no_bracket(self):
        cases = {
            "no probe decided high": [(-2, "low"), (2, "low")],
            "no probe decided low": [(-2, "high"), (2, "high")],
            "transitions repeat": [(-2, "low"), (-1, "high"), (1, "low"), (2, "high")],
            "unresolved probe lies outside": [(-3, "unresolved"), (-2, "low"), (2, "high")],
            "wider than": [(-20, "low"), (20, "high")],
        }
        for reason, probes in cases.items():
            with self.subTest(reason=reason):
                b = grade.bracket(probes)
                self.assertFalse(b["valid"])
                self.assertIn(reason, b["reason"])

    def test_an_open_width_still_needs_one_transition(self):
        wide = grade.bracket([(-34, "low"), (-30, "low"), (-20, "high")], None)
        self.assertTrue(wide["valid"])
        self.assertEqual(wide["high"] - wide["low"], 10)
        self.assertFalse(grade.bracket([(-34, "low"), (-30, "low")], None)["valid"])
        self.assertFalse(grade.bracket(
            [(-34, "low"), (-25, "unresolved"), (-20, "high"), (-10, "unresolved")],
            None)["valid"])


class ChangeTest(unittest.TestCase):
    """The worked examples of spec/grading-examples.md."""

    def test_worked_examples(self):
        for after, expected in (((0, 10), (0, 10)), ((20, 30), (10, 30)), ((-30, -20), (20, 40))):
            c = grade.change((0, 10), after)
            self.assertEqual((c["L"], c["U"]), expected)

    def test_signed_interval(self):
        self.assertEqual(grade.change((0, 10), (20, 30))["signed"], [10, 30])


class DecisionTest(unittest.TestCase):
    def test_pin_checks_allow_rounding_and_the_common_mode_boundary(self):
        probe = arm(1, "high", s2=1)
        for stage, sign in (("s1", -1), ("s2", 1)):
            pins = pin_readings(stage, sign * VFO, VCM + grade.PIN_CM_V)
            probe.update(pins)
            self.assertEqual(grade.arm_checks(probe, "pos", VDD, VFO, VCM), [])
            probe.update({k: float(f"{v:.6g}") for k, v in pin_readings(stage, sign * VFO).items()})
            self.assertEqual(grade.arm_checks(probe, "pos", VDD, VFO, VCM), [])

    def test_ground_limited_ff_probe_qualifies(self):
        # Pin readings of posb2 from the ff, 125 °C, 1.32 V, 10.15 pF memory deck.
        vdd, vcm = 1.32, 0.5
        probe = arm(0.401401, "high", s2=1)
        probe.update(vp_s1=-2.97304e-6, vn_s1=0.999995, d_s1=-0.999998)
        probe.update(vp_s2=0.999996, vn_s2=-2.56957e-6, d_s2=0.999998)
        probe.update(vp_t0=0.500001, vn_t0=0.500000)
        self.assertEqual(grade.arm_checks(probe, "pos", vdd, rm.full_overdrive(vdd, vcm), vcm), [])

    def test_conditioning_levels_at_both_rails(self):
        for vcm, direction in ((0.5, -1), (0.7, 1)):
            vfo = rm.full_overdrive(VDD, vcm)
            for name, sign in (("pos", 1), ("neg", -1)):
                probe = arm(1, "high", s2=sign)
                probe.update(pin_readings("t0", 1e-6, vcm))
                probe.update(pin_readings("s1", -vfo, vcm))
                probe.update(pin_readings("s2", sign * vfo, vcm))
                self.assertEqual(grade.arm_checks(probe, name, VDD, vfo, vcm), [])
                for stage in ("s1", "s2"):
                    error = f"{stage.upper()} pin outside the supply rails"
                    for shift, expected in ((1e-6, []), (10e-6, []), (11e-6, [error]), (20e-6, [error])):
                        with self.subTest(vcm=vcm, name=name, stage=stage, shift=shift):
                            moved = dict(probe)
                            for pin in ("vp", "vn"):
                                moved[f"{pin}_{stage}"] += direction * shift
                            self.assertEqual(grade.arm_checks(moved, name, VDD, vfo, vcm), expected)

    def test_decision_needs_latch_and_outputs(self):
        self.assertEqual(grade.decide(arm(1, "high"), VDD), "high")
        self.assertEqual(grade.decide(arm(1, "low"), VDD), "low")
        stale = arm(1, "high")
        stale.update(do_cap=0.0, dob_cap=VDD)       # the output kept its old polarity
        self.assertEqual(grade.decide(stale, VDD), "unresolved")

    def test_checks_name_the_failure(self):
        cases = {
            "initialising pin level": {"d_s1": -0.9 * VFO},
            "pin readings disagree": {"vp_s1": VCM, "vn_s1": VCM},
            "did not leave dout low": {"do_s1": VDD},
            "trim on": {"cal_max": 1.0},
            "source moved": {"sp_max": VCM + 2e-6},   # two units of the sixth digit
            "from the common mode": {"vp_t0": VCM + 2e-3},
            "not reset": {"ln_t0": 0.5},
            "preceding pin level": {"d_s2": 0.9 * VFO},
            "preceding decision": {"lp_s2": 0.0, "ln_s2": VDD},
            "outputs did not hold": {"do_t0": 0.0},
            "d_t0 missing": {"d_t0": None},
        }
        for reason, edit in cases.items():
            with self.subTest(reason=reason):
                probe = arm(1, "high", s2=1)
                probe.update(edit)
                self.assertTrue(any(reason in m for m in grade.arm_checks(probe, "pos", VDD, VFO, VCM)))
        self.assertEqual(grade.arm_checks(arm(1, "high", s2=1), "pos", VDD, VFO, VCM), [])
        self.assertEqual(grade.arm_checks(arm(1, "high", s2=-1), "neg", VDD, VFO, VCM), [])
        low = arm(1, "high")
        low.update(do_t0=VDD)                 # dout high before a probe that follows S1 alone
        self.assertTrue(grade.arm_checks(low, "ref", VDD, VFO, VCM))


class UnitTest(unittest.TestCase):
    def runs(self, ref=0.1, neg=0.2, pos=-0.3, dis=-60.0, lneg=0.1, lpos=0.1, again=0.1):
        memory = {"ref": history("ref", ref), "neg": history("neg", neg),
                  "pos": history("pos", pos), "dis": history("dis", dis)}
        long = {"ref": history("ref", again), "lref": history("lref", 0.1),
                "lneg": history("lneg", lneg),
                "lpos": history("lpos", lpos)}
        return memory, long

    def test_bounds_take_the_larger_sign(self):
        unit = grade.grade_unit(*self.runs())
        self.assertEqual(unit["withheld"], [])
        self.assertEqual(unit["L_uv"], max(unit["neg"]["L"], unit["pos"]["L"]))
        self.assertEqual(unit["U_uv"], max(unit["neg"]["U"], unit["pos"]["U"]))
        self.assertGreater(unit["U_uv"], 0)

    def test_the_spread_between_the_signs_is_reported_and_not_graded(self):
        unit = grade.grade_unit(*self.runs(neg=-0.3, pos=0.3))
        spread = unit["spread"]
        # negative bracket (-0.8, 0.2), positive bracket (-0.2, 0.8)
        self.assertAlmostEqual(spread["signed"][0], -0.4)
        self.assertAlmostEqual(spread["signed"][1], 1.6)
        self.assertEqual(spread["L"], 0.0)
        self.assertAlmostEqual(spread["U"], 1.6)
        self.assertEqual(unit["withheld"], [])
        self.assertEqual(unit["L_uv"], max(unit["neg"]["L"], unit["pos"]["L"]))

    def test_identical_brackets_bound_the_change_by_their_width(self):
        unit = grade.grade_unit(*self.runs(ref=0.1, neg=0.1, pos=0.1))
        self.assertEqual(unit["L_uv"], 0)
        self.assertAlmostEqual(unit["U_uv"], 1.0)

    def test_a_blind_bench_gives_no_value(self):
        unit = grade.grade_unit(*self.runs(dis=-0.3))
        self.assertIsNone(unit["U_uv"])
        self.assertTrue(any("disturbance control" in w for w in unit["withheld"]))

    def test_an_offset_applied_during_evaluation_cannot_qualify_the_unit(self):
        cases = {"evaluation only": ({"sink_reset": 0.0, "sink_s3": 1.0}, "still on during the probed"),
                 "never released": ({"sink_s3": 1.0}, "still on during the probed"),
                 "never applied": ({"sink_reset": 0.0}, "not fully on during reset"),
                 "no state at t0": ({"np_t0": VDD}, "no readable imbalance at t0"),
                 "wrong side": ({"np_t0": VDD + 0.05}, "no readable imbalance at t0")}
        for name, (edit, reason) in cases.items():
            with self.subTest(case=name):
                memory, long = self.runs()
                # the threshold still moves by -60 uV, which alone would pass
                memory["dis"] = history("dis", -60.0, edit=lambda _, p, e=edit: p.update(e))
                unit = grade.grade_unit(memory, long)
                self.assertIsNone(unit["L_uv"])
                self.assertIsNone(unit["U_uv"])
                self.assertIn(reason, unit["withheld"][0])

    def test_a_pin_transient_at_release_is_not_a_threshold_shift(self):
        def kicked(_, probe):
            probe.update(pin_readings("t0", probe["d_still"] - 60e-6))

        memory, long = self.runs()
        memory["dis"] = history("dis", -0.3, edit=kicked)
        unit = grade.grade_unit(memory, long)
        self.assertEqual(unit["controls"]["disturbed"]["L"], 0)
        self.assertIsNone(unit["U_uv"])
        self.assertIn("disturbance control", unit["withheld"][0])

    def test_a_disturbance_within_the_resolution_gives_no_value(self):
        unit = grade.grade_unit(*self.runs(dis=-4.0))
        self.assertGreater(unit["controls"]["disturbed"]["L"], 0)
        self.assertIsNone(unit["U_uv"])

    def test_memory_that_survives_a_long_reset_keeps_the_full_nominal_shift(self):
        # the consumer's reading: long reset is a diagnostic, the nominal shift is R7
        unit = grade.grade_unit(*self.runs(pos=5.0, lpos=5.0))
        self.assertEqual(unit["withheld"], [])
        self.assertEqual(unit["notes"], [])
        self.assertAlmostEqual(unit["L_uv"], 3.9)
        self.assertGreater(unit["controls"]["long_pos"]["L"], 0)
        difference = unit["long_removed"]["pos"]
        self.assertLess(difference[0], 0)
        self.assertGreater(difference[1], 0)              # consistent with no change

    def test_signed_difference_uses_nominal_minus_delayed(self):
        unit = grade.grade_unit(*self.runs(pos=5.0))
        self.assertEqual(unit["controls"]["long_pos"]["L"], 0)
        differences = unit["long_removed"]
        self.assertGreater(differences["pos"][0], 0)
        self.assertGreater(differences["pos"][0], differences["neg"][1])
        self.assertLessEqual(abs(unit["controls"]["long_pos"]["signed"][0]), 1.0)

    def test_a_long_reset_history_without_a_bracket_is_a_note_not_a_withholding(self):
        memory, long = self.runs()
        long["lpos"] = history("lpos", 0.1, levels=(20, 20, 20, 20, 20, 20))
        self.assertEqual(long["lpos"]["reason"], "no probe decided low")
        unit = grade.grade_unit(memory, long)
        self.assertIsNotNone(unit["U_uv"])
        self.assertTrue(any("long run, lpos" in n for n in unit["notes"]))
        self.assertNotIn("pos", unit["long_removed"])

    def test_long_shifts_use_only_the_age_matched_reference(self):
        memory, long = self.runs(lneg=6, lpos=6)
        long["lref"] = history("lref", 6)
        unit = grade.grade_unit(memory, long)
        self.assertEqual(unit["withheld"], [])
        self.assertEqual(unit["controls"]["repeat"]["L"], 0)
        for key in ("long_neg", "long_pos"):
            self.assertAlmostEqual(unit["controls"][key]["U"], 1)
        long["lref"] = history("lref", 0.1, levels=(20,) * 6)
        unit = grade.grade_unit(memory, long)
        self.assertIsNotNone(unit["U_uv"])
        self.assertIsNone(unit["controls"]["long_pos"])
        self.assertIsNone(unit["controls"]["long_neg"])
        self.assertEqual(unit["long_removed"], {})
        self.assertIn("long run, lref", unit["notes"][0])

    def test_a_nominal_repeat_without_a_bracket_withholds_the_unit(self):
        memory, long = self.runs()
        long["ref"] = history("ref", 0.1, levels=(20, 20, 20, 20, 20, 20))
        unit = grade.grade_unit(memory, long)
        self.assertIsNone(unit["U_uv"])
        self.assertTrue(any(w.startswith("long run, ref") for w in unit["withheld"]))

    def test_width_limit_applies_to_all_nominal_brackets_including_the_repeat(self):
        for run, name in (("memory", "ref"), ("memory", "neg"), ("memory", "pos"), ("long", "ref")):
            with self.subTest(run=run, history=name):
                memory, long = self.runs()
                target = memory if run == "memory" else long
                target[name] = history(name, -24, estimate_uv=-30)
                unit = grade.grade_unit(memory, long)
                self.assertIsNone(unit["U_uv"])
                self.assertIn("wider than 4 uV", unit["withheld"][0])

    def test_wide_delayed_brackets_keep_both_diagnostics_without_changing_r7(self):
        memory, long = self.runs(ref=0, neg=0, pos=0, again=0)
        long["lref"] = history("lref", 0)
        long["lneg"] = history("lneg", -24, estimate_uv=-30)
        long["lpos"] = history("lpos", 24, estimate_uv=30)
        unit = grade.grade_unit(memory, long)
        self.assertEqual(unit["notes"], [])
        self.assertEqual((unit["L_uv"], unit["U_uv"]), (0, 1))
        self.assertEqual(unit["controls"]["long_neg"]["signed"], [-28.5, -19.5])
        self.assertEqual(unit["controls"]["long_pos"]["signed"], [19.5, 28.5])
        self.assertEqual(unit["long_removed"], {"neg": [18.5, 29.5], "pos": [-29.5, -18.5]})
        long["lref"] = history("lref", -24, estimate_uv=-30)
        unit = grade.grade_unit(memory, long)
        self.assertEqual(unit["controls"]["long_neg"]["signed"], [-8, 8])
        self.assertEqual(unit["controls"]["long_pos"]["signed"], [40, 56])
        self.assertEqual((unit["L_uv"], unit["U_uv"]), (0, 1))

    def test_wide_delayed_bracket_still_requires_one_transition(self):
        def repeated(name, probe):
            if name == "lnegb0":
                probe.update(lp_cap=VDD, ln_cap=0, do_cap=VDD, dob_cap=0, do_hold=VDD, dob_hold=0)

        memory, long = self.runs()
        long["lneg"] = history("lneg", -24, estimate_uv=-30, edit=repeated)
        unit = grade.grade_unit(memory, long)
        self.assertIn("transitions repeat", unit["notes"][0])
        self.assertIsNone(unit["controls"]["long_neg"])
        self.assertNotIn("neg", unit["long_removed"])
        self.assertIsNotNone(unit["U_uv"])

    def test_a_disturbance_bracketed_widely_still_controls_the_point(self):
        # the estimate missed by 6 uV: the finders at -20 and +20 uV both decide
        # high and the four bracket probes around -30 uV all decide low, so the
        # interval is one resolved transition 8 uV wide
        memory, long = self.runs()
        memory["dis"] = history("dis", -24.0, estimate_uv=-30.0)
        unit = grade.grade_unit(memory, long)
        self.assertEqual(unit["withheld"], [])
        self.assertTrue(unit["disturbed_wide"])
        self.assertEqual(unit["memory"]["dis"]["width_uv"], 8.0)
        self.assertGreater(unit["controls"]["disturbed_excess_uv"], grade.RESOLUTION_UV)
        self.assertIsNotNone(unit["U_uv"])
        self.assertFalse(grade.grade_unit(*self.runs())["disturbed_wide"])

    def test_a_disturbance_without_a_transition_gives_no_value(self):
        memory, long = self.runs()
        memory["dis"] = history("dis", 30.0, levels=(-20, -35, -30, -25, -20, 20))
        self.assertEqual(memory["dis"]["reason"], "no probe decided high")
        unit = grade.grade_unit(memory, long)
        self.assertIsNone(unit["U_uv"])
        self.assertTrue(any(w.startswith("dis: no probe decided high") for w in unit["withheld"]))

    def test_outputs_that_do_not_hold_the_preceding_decision_withhold_the_history(self):
        def flipped(name, probe):
            if name == "posb2":
                probe.update(do_t0=0.0)           # dout fell although S2 decided high
        memory, long = self.runs()
        memory["pos"] = history("pos", -0.3, edit=flipped)
        unit = grade.grade_unit(memory, long)
        self.assertIsNone(unit["L_uv"])
        self.assertTrue(any("outputs did not hold" in w for w in unit["withheld"]))

    def test_negative_s2_must_reset_even_when_it_repeats_s1(self):
        memory, long = self.runs()
        for field, value in (("lp_s1", VDD), ("ln_s1", 0), ("lp_pre_s2", 0),
                             ("ln_pre_s2", 0), ("do_pre_s2", VDD), ("dob_pre_s2", 0),
                             ("dob_t0", 0)):
            with self.subTest(field=field):
                def stale(name, probe, field=field, value=value):
                    if name == "negb1":
                        probe[field] = value
                memory["neg"] = history("neg", 0.2, edit=stale)
                unit = grade.grade_unit(memory, long)
                self.assertIsNone(unit["U_uv"])
                self.assertIn("negb1", unit["withheld"][0])

    def test_s3_needs_both_held_outputs_with_and_without_s2(self):
        for name in rm.HISTORIES:
            with self.subTest(history=name):
                def wrong_complement(_, probe):
                    probe["dob_t0"] = probe["do_t0"]
                h = history(name, 0, edit=wrong_complement)
                self.assertFalse(h["valid"])
                self.assertIn("outputs did not hold", h["reason"])

    def test_runs_that_disagree_on_the_reference_give_no_value(self):
        unit = grade.grade_unit(*self.runs(again=3.0))
        self.assertIsNone(unit["U_uv"])
        self.assertTrue(any("repeat check" in w for w in unit["withheld"]))

    def test_a_failed_preceding_decision_withholds_the_unit(self):
        def wrong(name, probe):
            if name == "posb1":
                probe.update(lp_s2=0.0, ln_s2=VDD)
        memory, long = self.runs()
        memory["pos"] = history("pos", -0.3, edit=wrong)
        unit = grade.grade_unit(memory, long)
        self.assertIsNone(unit["L_uv"])
        self.assertTrue(any("preceding decision" in w for w in unit["withheld"]))

    def test_a_wrong_clock_withholds_the_history(self):
        slow = history("neg", 0.2, clock={"ckneg1_high": 3.0e-9})
        self.assertFalse(slow["valid"])
        self.assertIn("clock neg1: high", slow["reason"])

    def test_a_missing_run_is_not_a_pass(self):
        memory, _ = self.runs()
        unit = grade.grade_unit(memory, None)
        self.assertIsNone(unit["U_uv"])
        self.assertIn("long run missing", unit["withheld"])


class EnvelopeTest(unittest.TestCase):
    """A corner as klt reports it: values printed to six digits."""

    UNIT = ("tt", 1.2, 27, 10.15, 0.6)

    def corner(self, **edit):
        values = run_values("memory")
        values.update(edit)
        return {"status": "pass", "exit": 0, "values": values}

    def test_six_digit_full_overdrive_is_accepted(self):
        graded, why = grade.grade_run("memory", self.corner(), self.UNIT)
        self.assertIsNone(why)
        self.assertEqual(sorted(graded), sorted(rm.RUNS["memory"]))
        self.assertTrue(all(h["valid"] for h in graded.values()))

    def test_common_shift_with_correct_overdrive_withholds_the_unit(self):
        repeat, _ = grade.grade_run("long", {"status": "pass", "exit": 0,
                                             "values": run_values("long")}, self.UNIT)
        for probe, stage in (("refb1", "s1"), ("posf0", "s2"), ("negb2", "s2")):
            with self.subTest(probe=probe, stage=stage):
                corner = self.corner()
                for pin in ("vp", "vn"):
                    corner["values"][f"{probe}_{pin}_{stage}"] += 0.00591
                memory, why = grade.grade_run("memory", corner, self.UNIT)
                self.assertIsNone(why)
                unit = grade.grade_unit(memory, repeat)
                self.assertIsNone(unit["U_uv"])
                self.assertIn(f"{probe}: {stage.upper()} pin common mode", unit["withheld"][0])

    def test_wrong_corner_or_missing_unit_has_a_reason(self):
        for edit, reason in (({"vdd_meas": 1.08}, "corner not applied"),
                             ({"vfo": 1.0}, "full overdrive"),
                             ({"vdd_meas": None}, "missing or non-finite measurements: vdd_meas")):
            with self.subTest(reason=reason):
                graded, why = grade.grade_run("memory", self.corner(**edit), self.UNIT)
                self.assertIsNone(graded)
                self.assertIn(reason, why)
        self.assertEqual(grade.grade_run("memory", None, self.UNIT),
                         (None, "absent from the envelope"))

    def test_a_failed_corner_cannot_use_even_complete_measurements(self):
        for edits in ({"status": "error"}, {"status": "fail", "exit": None}, {"exit": None},
                      {"exit": 1}, {"codes": ["error diagnostic"]}):
            with self.subTest(edits=edits):
                corner = self.corner()
                corner.update(edits)
                histories, why = grade.grade_run("memory", corner, self.UNIT)
                self.assertIsNone(histories)
                self.assertIn("no simulation result", why)

    def test_bad_readings_are_missing_evidence_not_unresolved_probes(self):
        for name in ("refb1_lp_cap", "refb2_dob_hold", "negb1_ln_pre_s2", "disf1_ln_s1",
                     "refb1_vp_s1", "posf0_vn_s2",
                     "posb2_dob_t0", "vfo", "temp_meas", "ckpos1_low", "ref_est_min"):
            for bad in (None, float("nan"), float("inf"), float("-inf"), False, "0", "absent"):
                with self.subTest(measurement=name, bad=bad):
                    corner = self.corner(**{name: bad})
                    if bad == "absent":
                        del corner["values"][name]
                    histories, why = grade.grade_run("memory", corner, self.UNIT)
                    self.assertIsNone(histories)
                    self.assertIn(name, why)

    def test_finite_midrail_probe_and_unreached_timing_are_distinct_from_missing_data(self):
        corner = self.corner(refb1_lp_cap=0.55, refb1_tres=None, ref_ttrk=None)
        histories, why = grade.grade_run("memory", corner, self.UNIT)
        self.assertIsNone(why)
        self.assertTrue(histories["ref"]["valid"])
        self.assertEqual(histories["ref"]["unresolved"], [-0.5])

    def test_a_unit_that_never_ran_names_the_diagnostic(self):
        envelope = {"corners": [{
            "process": "mos_tt", "supply_v": {"vsup": 1.2}, "temperature_c": 27,
            "params": {"cs": 1.015e-11, "dut_vcm": 0.6}, "status": "error",
            "engine_exit_code": None,
            "diagnostics": [{"severity": "error", "code": "lost_shard", "message": "x"},
                            {"severity": "info", "code": "measurement_not_reached"}],
            "measurements": [{"name": "vdd_meas", "value": None}]}]}
        corner = grade.corner_values(envelope)[grade.unit_key(*self.UNIT)]
        self.assertEqual(grade.grade_run("memory", corner, self.UNIT),
                         (None, "no simulation result (lost_shard)"))

    def test_a_held_level_is_compared_at_the_printed_resolution(self):
        # one unit of the sixth digit apart: the same level printed twice
        self.assertFalse(grade.moved(-0.00109215, -0.00109216))
        self.assertFalse(grade.moved(0.499748, 0.499748))
        self.assertFalse(grade.moved(4.79353e-08, 4.79353e-08))
        # a step the printed digits do show
        self.assertFalse(grade.moved(0.6 + 5e-9, 0.6))      # below what six digits show
        self.assertTrue(grade.moved(0.499750, 0.499748))
        self.assertTrue(grade.moved(-0.00109215, -0.00109240))
        self.assertTrue(grade.moved(4.9e-08, 4.7e-08))

    def test_a_reduced_envelope_grades_like_the_full_one(self):
        full = {"status": "pass", "environment": {"netlist_sha256": "ab"}, "provenance": {"k": 1},
                "coverage": {"big": [1, 2, 3]}, "measurements": [{"name": "vfo"}],
                "corners": [{"process": "mos_tt", "supply_v": {"vsup": 1.2}, "temperature_c": 27,
                             "params": {"cs": 1.015e-11, "dut_vcm": 0.6}, "status": "pass",
                             "engine_exit_code": 0, "diagnostics": [], "artifacts": {"log": "x"},
                             "job_id": "j", "measurements": [
                                 {"name": "vfo", "value": 1.02219, "unit": "V", "status": "pass"},
                                 {"name": "vdd_meas", "value": 1.2, "margin": None}]}]}
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "report.json", Path(tmp) / "memory.envelope.json.gz"
            source.write_text(json.dumps(full))
            digest = grade.reduce_envelope(source, target)
            self.assertEqual(digest, hashlib.sha256(source.read_bytes()).hexdigest())
            reduced, stored_digest = grade.load_envelope(Path(tmp), "memory")
            self.assertEqual(stored_digest, hashlib.sha256(target.read_bytes()).hexdigest())
            again = Path(tmp) / "again.gz"
            grade.reduce_envelope(source, again)
            self.assertEqual(target.read_bytes(), again.read_bytes())
        self.assertEqual(grade.corner_values(reduced), grade.corner_values(full))
        self.assertEqual(reduced["environment"], full["environment"])
        self.assertEqual(reduced["reduced_from"]["sha256"], digest)
        self.assertNotIn("coverage", reduced)
        self.assertEqual(reduced["corners"][0]["job_id"], "j")
        self.assertEqual(reduced["corners"][0]["measurements"][0]["status"], "pass")

    def test_unit_keys_cover_the_grid_once(self):
        keys = [grade.unit_key(*u) for u in grade.units()]
        self.assertEqual(len(keys), 270)
        self.assertEqual(len(set(keys)), 270)


class CampaignTest(unittest.TestCase):
    """Production requests with one synthetic completed unit on the 270-unit grid."""

    KEY = "tt/27/1.20/10.15/0.600"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        patch = mock.patch.object(rm, "EXPERIMENT", root)
        patch.start()
        self.addCleanup(patch.stop)
        self.campaign = root / "campaigns" / "new"
        self.results = self.campaign / "results.json"
        self.record = root / "records" / "new.md"
        with mock.patch("builtins.print"):
            rm.build(self.campaign)
        self.reports = {run: self.report(run) for run in rm.RUNS}

    def report(self, run):
        request = json.loads((self.campaign / f"{run}.request.json").read_text())
        body = (self.campaign / f"{run}.body.spice").read_bytes()
        digest = hashlib.sha256(body).hexdigest()
        corner = evidence.requested_corners(request)[self.KEY]
        corner.update(status="pass", job_id="job", diagnostics=[], engine_exit_code=0,
                      measurements=[{"name": k, "value": v, "status": "pass"}
                                    for k, v in run_values(run).items()])
        pin = json.loads((REPO / "sim" / "pdk.json").read_text())
        pdk = {"variant": pin["pdk"], "stamp_text": f"store:{pin['revision']}",
               "stamp_sha256": request["models"]["pdk_expect"]["stamp_sha256"],
               "stamp_scheme": "store-version-sha256", "stamp_scope": "executed"}
        job = {"job_id": "job", "state": "done", "exit_code": "0",
               "provider": "aws-batch-fleet", "corner_ids": [corner["corner_id"]],
               "runner_netlist_closure": [{"sha256": digest}], "worker_environment": {"pdk": pdk}}
        env = {"engine": "ngspice", "engine_host": "worker", "netlist_source": "schematic",
               "backend": {"resolved": "batch"},
               "remote": {"fleet": [job], "run": {"total_units": 270}},
               "netlist_sha256": digest, "request_identity": evidence.request_identity(request)}
        return {"environment": env, "corners": [corner], "corner_count": 1, "errored": 0}

    def write_reports(self):
        for run, report in self.reports.items():
            (self.campaign / f"{run}.envelope.json").write_text(json.dumps(report))

    def test_s3_rounding_keeps_direct_differential_but_contradictions_withhold(self):
        measures = self.reports["memory"]["corners"][0]["measurements"]
        # Both pins print as 0.600000 V for the inner pair at ±0.5 µV.
        for m in measures:
            if m["name"].endswith(("_vp_t0", "_vn_t0")):
                m["value"] = float(f"{m['value']:.6g}")
        unit = grade.evaluate(self.campaign, self.reports)["units"][self.KEY]
        self.assertEqual((unit["L_uv"], unit["U_uv"]), (0, 1))
        for m in measures:
            if m["name"].startswith("neg") and m["name"].endswith("_d_t0"):
                m["value"] += 100e-6
        unit = grade.evaluate(self.campaign, self.reports)["units"][self.KEY]
        self.assertIsNone(unit["L_uv"])
        self.assertIsNone(unit["U_uv"])
        self.assertIn("negf0: S3 pin readings disagree", unit["withheld"][0])

    def test_record_reports_signed_differences_for_both_histories(self):
        # Both magnitudes increase, while nominal minus delayed has opposite signs.
        for run, changes in (("memory", {"neg": -5, "pos": 5}), ("long", {"lneg": -10, "lpos": 10})):
            values = run_values(run, **changes)
            for m in self.reports[run]["corners"][0]["measurements"]:
                m["value"] = values[m["name"]]
        self.write_reports()
        with mock.patch("builtins.print"):
            grade.grade(self.campaign)
        unit = json.loads(self.results.read_text())["units"][self.KEY]
        record = self.record.read_text()
        for sign, title, expected in (("neg", "negative", [3, 7]), ("pos", "positive", [-7, -3])):
            self.assertGreater(unit["controls"][f"long_{sign}"]["L"], unit[sign]["U"])
            for actual, want in zip(unit["long_removed"][sign], expected):
                self.assertAlmostEqual(actual, want)
            self.assertIn(f"**Signed difference, {title} history**", record)
            self.assertIn(f"[{expected[0]:.3f}, {expected[1]:.3f}] µV", record)
        self.assertNotIn("took part of the shift away", record)

    def test_grade_publishes_both_and_refused_regrade_changes_neither(self):
        self.write_reports()
        with mock.patch("builtins.print"):
            self.assertEqual(grade.grade(self.campaign), 0)
        before = self.results.read_bytes(), self.record.read_bytes()
        units = json.loads(before[0])["units"]
        self.assertEqual(len(units), 270)
        self.assertEqual(units[self.KEY]["U_uv"], 1.0)
        self.assertIn("1 of 270 units have an R7 value", before[1].decode())
        self.reports["memory"]["corners"] = []
        self.write_reports()
        with self.assertRaisesRegex(SystemExit, "exists"):
            grade.grade(self.campaign)
        self.assertEqual(before, (self.results.read_bytes(), self.record.read_bytes()))

    def test_reduction_cannot_swap_the_evidence_under_a_grade(self):
        source = self.campaign / "report.json"
        memory = self.campaign / "memory.envelope.json.gz"
        long = self.campaign / "long.envelope.json"
        source.write_text(json.dumps(self.reports["memory"]))
        grade.reduce_envelope(source, memory)
        long.write_text(json.dumps(self.reports["long"]))
        expected = {run: hashlib.sha256(path.read_bytes()).hexdigest()
                    for run, path in (("memory", memory), ("long", long))}
        self.reports["memory"]["corners"][0].update(status="error", engine_exit_code=4)
        source.write_text(json.dumps(self.reports["memory"]))
        load = grade.load_envelope

        def race(campaign, run):
            snapshot = load(campaign, run)
            if run == "memory":
                with self.assertRaisesRegex(SystemExit, "busy"):
                    grade.reduce_envelope(source, memory)
            return snapshot

        with mock.patch.object(grade, "load_envelope", race), mock.patch("builtins.print"):
            self.assertEqual(grade.grade(self.campaign), 0)
        result = json.loads(self.results.read_text())
        self.assertEqual(result["units"][self.KEY]["U_uv"], 1.0)
        self.assertEqual(result["envelope_sha256"], expected)
        for digest in expected.values():
            self.assertIn(digest, self.record.read_text())
        with self.assertRaisesRegex(SystemExit, "results.json exists"):
            grade.reduce_envelope(source, memory)
        self.assertEqual(hashlib.sha256(memory.read_bytes()).hexdigest(), expected["memory"])

    def test_digest_and_measurements_share_one_read_of_each_envelope(self):
        self.write_reports()
        full = self.campaign / "memory.envelope.json"
        reduced = self.campaign / "long.envelope.json.gz"
        grade.reduce_envelope(self.campaign / "long.envelope.json", reduced)
        (self.campaign / "long.envelope.json").unlink()
        expected = {full: full.read_bytes(), reduced: reduced.read_bytes()}
        read = Path.read_bytes
        seen = set()

        def read_once(path):
            if path in expected:
                self.assertNotIn(path, seen)
                seen.add(path)
            return read(path)

        with mock.patch.object(Path, "read_bytes", read_once), mock.patch("builtins.print"):
            grade.grade(self.campaign)
        self.assertEqual(seen, set(expected))
        self.assertEqual(json.loads(self.results.read_text())["envelope_sha256"],
                         {p.name.split(".")[0]: hashlib.sha256(b).hexdigest()
                          for p, b in expected.items()})

    def test_either_existing_output_blocks_publication(self):
        self.record.parent.mkdir()
        for existing, other in ((self.record, self.results), (self.results, self.record)):
            with self.subTest(existing=existing):
                existing.write_bytes(b"keep")
                with self.assertRaisesRegex(SystemExit, "exists"):
                    grade.grade(self.campaign)
                self.assertEqual(existing.read_bytes(), b"keep")
                self.assertFalse(other.exists())
                existing.unlink()

    def test_record_render_error_leaves_no_outputs(self):
        self.write_reports()
        fail = mock.patch("kltsim.reset_memory_record.render", side_effect=ValueError("invalid"))
        with fail, self.assertRaisesRegex(ValueError, "invalid"):
            grade.grade(self.campaign)
        self.assertFalse(self.results.exists())
        self.assertFalse(self.record.exists())

    def test_a_competing_publication_is_never_overwritten(self):
        self.write_reports()
        link = os.link
        for competing, other in ((self.record, self.results), (self.results, self.record)):
            def race(source, target, competing=competing):
                if target == competing:
                    competing.write_bytes(b"winner")
                link(source, target)

            with self.subTest(competing=competing), mock.patch.object(os, "link", race):
                with self.assertRaisesRegex(SystemExit, "exists"):
                    grade.grade(self.campaign)
                self.assertEqual(competing.read_bytes(), b"winner")
                self.assertFalse(other.exists())
                competing.unlink()

    def test_pilot_and_local_requests_cannot_reuse_production_bodies(self):
        self.write_reports()
        for options in ({"pilot": True}, {"probe": EnvelopeTest.UNIT}):
            with self.subTest(options=options), mock.patch("builtins.print"):
                rm.build(self.campaign, **options)
                with self.assertRaisesRegex(SystemExit, "production batch bench"):
                    grade.grade(self.campaign)
                self.assertFalse(self.results.exists())
                self.assertFalse(self.record.exists())

    def test_edited_measurement_or_deck_cannot_be_authorized_by_matching_hash(self):
        report = self.reports["memory"]
        path = self.campaign / "memory.request.json"
        request = json.loads(path.read_text())
        request["measurements"][0]["spice"] += "0"
        path.write_text(json.dumps(request))
        report["environment"]["request_identity"] = evidence.request_identity(request)
        with self.assertRaisesRegex(SystemExit, "production batch bench"):
            evidence.validate(self.campaign, "memory", report)
        with mock.patch("builtins.print"):
            rm.build(self.campaign)
        path = self.campaign / "memory.body.spice"
        path.write_text(path.read_text().replace("cout=10f", "cout=1f"))
        report["environment"]["netlist_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.assertRaisesRegex(SystemExit, "bound DUT"):
            evidence.validate(self.campaign, "memory", report)

    def test_success_requires_exact_corner_worker_and_request(self):
        report = self.reports["memory"]
        env = report["environment"]
        job = env["remote"]["fleet"][0]
        corner = report["corners"][0]
        cases = [(env, "request_identity", "other"), (env, "netlist_sha256", "other"),
                 (env, "engine_host", "client"), (env["backend"], "resolved", "local"),
                 (env["remote"]["run"], "total_units", 6),
                 (env["remote"]["run"], "declared_hosts", 1),
                 (job, "runner_netlist_closure", []), (job, "corner_ids", []),
                 (job["worker_environment"]["pdk"], "stamp_sha256", "wrong"),
                 (job["worker_environment"]["pdk"], "stamp_scope", "client"),
                 (corner, "job_id", "unknown"), (corner, "process_sections", ["mos_ss"]),
                 (corner["params"], "dut_vcm", VCM + 1e-6),
                 (report, "corners", [corner, corner]),
                 (corner, "measurements", corner["measurements"] * 2)]
        for obj, name, bad in cases:
            change = mock.patch.dict(obj, {name: bad})
            with self.subTest(name=name), change, self.assertRaises(SystemExit):
                evidence.validate(self.campaign, "memory", report)

    def mixed_job(self):
        report = self.reports["memory"]
        job = report["environment"]["remote"]["fleet"][0]
        request = json.loads((self.campaign / "memory.request.json").read_text())
        timeout = evidence.requested_corners(request)["tt/27/1.20/10.15/0.700"]
        timeout.update(status="error", job_id=job["job_id"], engine_exit_code=None,
                       diagnostics=[{"severity": "error", "code": "timeout"}], measurements=[])
        job.update(state="failed", exit_code="4")
        job["corner_ids"].append(timeout["corner_id"])
        report["corners"].append(timeout)
        report.update(status="error", corner_count=2, passed=1, errored=1)
        return job

    def test_collected_job_timeout_withholds_only_the_errored_corner(self):
        self.mixed_job()
        self.write_reports()
        with mock.patch("builtins.print"):
            self.assertEqual(grade.grade(self.campaign), 0)
        results = json.loads(self.results.read_text())
        self.assertEqual(results["worker_jobs"]["memory"], ["job"])
        valid = results["units"][self.KEY]
        self.assertEqual((valid["L_uv"], valid["U_uv"], valid["withheld"]), (0, 1, []))
        timeout = results["units"]["tt/27/1.20/10.15/0.700"]
        self.assertIsNone(timeout["L_uv"])
        self.assertIsNone(timeout["U_uv"])
        self.assertIn("timeout", timeout["withheld"][0])
        self.assertIn("no simulation result (timeout)", self.record.read_text())

    def test_collected_job_still_requires_worker_evidence_and_engine_success(self):
        job = self.mixed_job()
        for bad in ({"worker_environment": {}}, {"runner_netlist_closure": []},
                    {"corner_ids": job["corner_ids"][1:]}, {"provider": "other"},
                    {"state": "timeout"}, {"exit_code": "1"}, {"exit_code": None}):
            with self.subTest(bad=bad), mock.patch.dict(job, bad):
                self.write_reports()
                with self.assertRaises(SystemExit):
                    grade.grade(self.campaign)
                self.assertFalse(self.results.exists() or self.record.exists())
        self.reports["memory"]["corners"][0]["engine_exit_code"] = 1
        unit = grade.evaluate(self.campaign, self.reports)["units"][self.KEY]
        self.assertIsNone(unit["U_uv"])
        self.assertIn("exit 1", unit["withheld"][0])

    def test_collected_measurement_failure_also_keeps_passing_corners(self):
        job = self.mixed_job()
        job["exit_code"] = 3
        report = self.reports["memory"]
        report.update(status="fail", failed=1, errored=0)
        report["corners"][1].update(status="fail", diagnostics=[], engine_exit_code=0)
        units = grade.evaluate(self.campaign, self.reports)["units"]
        self.assertEqual(units[self.KEY]["U_uv"], 1)
        self.assertIn("status fail", units["tt/27/1.20/10.15/0.700"]["withheld"][0])

    def test_failed_and_incomplete_corners_are_withheld_individually(self):
        corner = self.reports["memory"]["corners"][0]
        measures = corner["measurements"]
        cases = [({"status": "error", "diagnostics": [{"severity": "error", "code": "bad"}]},
                  "bad"),
                 ({"diagnostics": [{"severity": "error"}]}, "error diagnostic"),
                 ({"measurements": [m for m in measures if m["name"] != "refb1_lp_cap"]},
                  "refb1_lp_cap"),
                 ({"measurements": [dict(m, status="error") if m["name"] == "refb1_lp_cap"
                                    else m for m in measures]}, "refb1_lp_cap status error")]
        for edits, reason in cases:
            with self.subTest(reason=reason), mock.patch.dict(corner, edits):
                results = grade.evaluate(self.campaign, self.reports)["units"]
                self.assertIsNone(results[self.KEY]["U_uv"])
                self.assertIn(reason, results[self.KEY]["withheld"][0])
                self.assertEqual(len(results), 270)
                self.assertIn("absent", next(iter(results.values()))["withheld"][0])


class ResumeTest(unittest.TestCase):
    """Run the real wrapper with a scratch PDK tree and a stub batch client."""

    archive = rm.EXPERIMENT / "campaigns" / "20270101-214757-67a5bf3"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / "resume.log"
        pin = json.loads((REPO / "sim" / "pdk.json").read_text())
        (self.root / pin["pdk"] / "libs.tech/ngspice").mkdir(parents=True)
        (self.root / pin["sibling"] / "libs.tech/ngspice/models").mkdir(parents=True)
        (self.root / ".pdk-revision").write_text(pin["revision"])
        self.client = self.root / "klt"
        self.client.write_text('#!/bin/bash\necho "$SUMMARY"\nexit "$STATUS"\n')
        self.client.chmod(0o755)
        self.summary = {"status": "pass", "requests": [
            {"request": f"{run}.request.json", "report": f"artifacts/{run}/report.json",
             "status": "pass", "exit_code": 0}
            for run in rm.RUNS]}

    def reports(self, partial=(), retry=()):
        for run in rm.RUNS:
            for suffix in (".request.json", ".body.spice"):
                name = run + suffix
                (self.root / name).symlink_to(self.archive / name)
            target = self.root / "artifacts" / run
            target.mkdir(parents=True)
            history = "batch-run-history.json"
            (target / history).symlink_to(self.archive / "artifacts" / run / history)
            source = self.archive / "partial" if run in partial else self.archive
            with gzip.open(source / f"{run}.envelope.json.gz") as envelope:
                name = "retry.json" if run in retry else "report.json"
                (target / name).write_bytes(envelope.read())

    def resume(self, status=0):
        env = dict(os.environ, PDK_ROOT=str(self.root), PATH=f"{self.root}:{os.environ['PATH']}",
                   STATUS=str(status), SUMMARY=json.dumps(self.summary))
        return subprocess.run([rm.EXPERIMENT / "resume-until-done.sh", self.root, "+1 minute"],
                              env=env, text=True, capture_output=True, check=False, timeout=10)

    def test_environment_refusal_stops_before_the_client(self):
        (self.root / ".pdk-revision").write_text("wrong")
        result = self.resume()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PDK_REVISION_MISMATCH", result.stderr)
        self.assertFalse(self.log.exists())

    def test_failed_client_propagates_its_exit_despite_stale_reports(self):
        self.reports(partial=rm.RUNS)
        self.assertEqual(self.resume(status=4).returncode, 4)
        log = self.log.read_text()
        self.assertIn("resume exit 4", log)
        self.assertNotIn("resume exit 0", log)
        self.assertNotIn("both requests complete", log)

    def first_failure(self, summary, status=4):
        """A retry would pass. Count invocations independently of the wrapper log."""
        sleep = self.root / "sleep"
        sleep.write_text("#!/bin/bash\nexit 0\n")
        sleep.chmod(0o755)
        (self.root / "calls").write_text("")
        (self.root / "first.json").write_text(json.dumps(summary))
        self.client.write_text("""#!/bin/bash
echo call >> calls
if [[ $(wc -l < calls) == 1 ]]; then
  cat first.json
  exit "$STATUS"
fi
for dir in artifacts/*; do
  if [[ -f "$dir/retry.json" ]]; then cp "$dir/retry.json" "$dir/report.json"; fi
done
echo "$SUMMARY"
""")
        result = self.resume(status)
        return result.returncode, (self.root / "calls").read_text().count("call")

    def refused_memory(self):
        memory, long = self.summary["requests"]
        return {"status": "error", "refused_codes": ["batch_no_capacity"], "requests": [
            dict(memory, status="error", exit_code=4, refused_codes=["batch_no_capacity"]), long]}

    def refusal_report(self, *other_errors):
        capacity = {"severity": "error", "code": "lost_shard", "cause_code": "batch_no_capacity"}
        corners = [{"status": "pass", "engine_exit_code": 0, "diagnostics": []}]
        for diagnostics in ([capacity], *other_errors):
            corners.append({"status": "error", "engine_exit_code": None, "diagnostics": diagnostics})
        return {"status": "error", "corner_count": len(corners), "passed": 1,
                "errored": len(corners) - 1, "failed": 0, "inconclusive": 0, "corners": corners}

    def test_only_a_capacity_refusal_retries(self):
        self.reports(retry=("memory",))
        path = self.root / "artifacts/memory/report.json"
        report = self.refusal_report([{"severity": "error", "code": "batch_no_capacity"}])
        path.write_text(json.dumps(report))
        self.assertEqual(self.first_failure(self.refused_memory()), (0, 2), self.log.read_text())
        self.assertEqual(re.findall("resume exit ([0-9]+)", self.log.read_text()), ["4", "0"])

    def test_capacity_cannot_hide_a_timeout_or_interruption_in_the_same_request(self):
        self.reports(retry=("memory",))
        path = self.root / "artifacts/memory/report.json"
        for code in ("timeout", "batch_job_interrupted"):
            with self.subTest(code=code):
                summary = self.refused_memory()
                if code == "batch_job_interrupted":
                    summary["requests"][0]["interrupted_retries"] = 1
                path.write_text(json.dumps(self.refusal_report([{"severity": "error", "code": code}])))
                self.assertEqual(self.first_failure(summary), (4, 1), self.log.read_text())
                self.assertIn(code, self.log.read_text())
        self.assertNotIn("both requests complete", self.log.read_text())

    def test_collected_refusal_requires_a_readable_matching_report(self):
        self.reports(retry=("memory",))
        path = self.root / "artifacts/memory/report.json"
        self.assertEqual(self.first_failure(self.refused_memory()), (4, 1))
        path.write_text("{")
        self.assertEqual(self.first_failure(self.refused_memory()), (4, 1))
        path.write_bytes(path.with_name("retry.json").read_bytes())  # stale success
        self.assertEqual(self.first_failure(self.refused_memory()), (4, 1))

    def test_every_error_must_have_a_capacity_cause(self):
        path = self.root / "artifacts/memory/report.json"
        path.parent.mkdir(parents=True)
        capacity = {"severity": "error", "code": "batch_no_capacity"}
        timeout = {"severity": "error", "code": "timeout"}
        for diagnostics in (None, [], [{}], [{"severity": "error", "code": "lost_shard"}],
                            [dict(capacity, severity="info")], [capacity, timeout],
                            [dict(timeout, cause_code="batch_no_capacity")],
                            [dict(capacity, cause_code="timeout")]):
            with self.subTest(diagnostics=diagnostics), self.assertRaises(SystemExit):
                path.write_text(json.dumps(self.refusal_report(diagnostics)))
                evidence.check_summary(self.root, self.refused_memory(), 4)

    def test_retry_requires_matching_counts_and_codes_and_no_other_failures(self):
        path = self.root / "artifacts/memory/report.json"
        path.parent.mkdir(parents=True)
        report = self.refusal_report()
        for changes in ({"errored": 2}, {"corner_count": 3}, {"failed": 1}, {"inconclusive": 1},
                        {"environment": {"remote": {"interrupted": True}}}, {"environment": "bad"},
                        {"diagnostics": [{"severity": "error", "code": "timeout"}]}):
            with self.subTest(changes=changes), self.assertRaises(SystemExit):
                path.write_text(json.dumps(dict(report, **changes)))
                evidence.check_summary(self.root, self.refused_memory(), 4)
        report = self.refusal_report([{"severity": "error", "code": "batch_concurrency_cap"}])
        path.write_text(json.dumps(report))
        summary = self.refused_memory()
        with self.assertRaises(SystemExit):
            evidence.check_summary(self.root, summary, 4)
        codes = ["batch_concurrency_cap", "batch_no_capacity"]
        summary["requests"][0]["refused_codes"] = summary["refused_codes"] = codes
        evidence.check_summary(self.root, summary, 4)

    def test_capacity_in_one_request_cannot_hide_an_interrupted_sibling(self):
        self.reports(retry=("memory",))
        (self.root / "artifacts/memory/report.json").write_text(json.dumps(self.refusal_report()))
        summary = self.refused_memory()
        summary["requests"][1] = dict(summary["requests"][1], status="error", exit_code=4,
                                      interrupted=True)
        self.assertEqual(self.first_failure(summary), (4, 1), self.log.read_text())
        self.assertIn("long.request.json: client interrupted", self.log.read_text())
        self.assertNotIn("both requests complete", self.log.read_text())

    def test_launch_refusal_and_collected_capacity_errors_can_retry_together(self):
        self.reports(retry=rm.RUNS)
        (self.root / "artifacts/long/report.json").write_text(json.dumps(self.refusal_report()))
        memory, long = self.summary["requests"]
        summary = {"status": "error", "refused_codes": ["batch_concurrency_cap", "batch_no_capacity"],
                   "requests": [
                       dict(memory, status="error", exit_code=1, report=None,
                            error={"code": "batch_concurrency_cap"}),
                       dict(long, status="error", exit_code=4, refused_codes=["batch_no_capacity"])]}
        self.assertEqual(self.first_failure(summary), (0, 2), self.log.read_text())

    def test_launch_refusal_without_a_report_can_retry(self):
        self.reports(retry=("memory",))
        memory, long = self.summary["requests"]
        summary = {"status": "error", "refused_codes": ["batch_no_capacity"], "requests": [
            dict(memory, status="error", exit_code=1, report=None,
                 error={"code": "batch_no_capacity"}), long]}
        self.assertEqual(self.first_failure(summary, status=1), (0, 2), self.log.read_text())

    def test_aggregate_capacity_code_without_members_cannot_retry(self):
        summary = {"status": "error", "refused_codes": ["batch_no_capacity"]}
        self.assertEqual(self.first_failure(summary), (4, 1), self.log.read_text())

    def test_retry_needs_consistent_capacity_evidence_for_each_failure(self):
        codes = ["batch_no_capacity"]
        memory, long = [dict(m, status="error", exit_code=4) for m in self.summary["requests"]]
        memory["refused_codes"] = codes
        for member in (memory, long):
            path = self.root / member["report"]
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(self.refusal_report()))
        for second in (memory, long, dict(long, error={"code": None}),
                       dict(long, refused_codes=codes, report=None),
                       dict(long, refused_codes=codes, exit_code=1),
                       dict(long, error={"code": "batch_no_capacity"}, report=None),
                       dict(long, refused_codes=codes, interrupted=True),
                       dict(long, refused_codes=codes, error={"code": "set_interrupted"}),
                       dict(long, refused_codes=["engine_error"]), dict(long, refused_codes="invalid"),
                       dict(long, refused_codes=codes, report=memory["report"]),
                       dict(long, refused_codes=codes, exit_code=None)):
            with self.subTest(member=second), self.assertRaises(SystemExit):
                evidence.check_summary(self.root, {"status": "error", "refused_codes": codes,
                                                   "requests": [memory, second]}, 4)

    def test_retry_checks_the_set_against_its_members_and_the_client_exit(self):
        memory, long = self.summary["requests"]
        refused = dict(memory, status="error", exit_code=1, report=None,
                       error={"code": "batch_no_capacity"})
        summary = {"status": "error", "refused_codes": ["batch_no_capacity"], "refused": 1,
                   "request_count": 2, "requests": [long, refused]}
        evidence.check_summary(self.root, summary, 1)
        with self.assertRaises(SystemExit):
            evidence.check_summary(self.root, summary, 130)
        for change in ({"requests": [refused]}, {"refused": 2}, {"request_count": 3},
                       {"refused_codes": []}, {"status": "pass"}, {"interrupted": True},
                       {"error": {"code": None}}):
            with self.subTest(change=change), self.assertRaises(SystemExit):
                evidence.check_summary(self.root, dict(summary, **change), 1)

    def test_even_a_successful_client_cannot_accept_a_partial_second_report(self):
        self.reports(partial=("long",))
        self.assertNotEqual(self.resume().returncode, 0)
        self.assertIn("long: incomplete batch report", self.log.read_text())
        self.assertNotIn("both requests complete", self.log.read_text())

    def test_both_requests_must_have_completed_in_the_current_set(self):
        self.reports()
        with mock.patch.dict(self.summary, requests=self.summary["requests"][:1]):
            self.assertNotEqual(self.resume().returncode, 0)
        with mock.patch.dict(self.summary["requests"][1], report="artifacts/memory/report.json"):
            self.assertNotEqual(self.resume().returncode, 0)
        self.assertNotIn("both requests complete", self.log.read_text())
        self.assertEqual(self.resume().returncode, 0, self.log.read_text())
        self.assertIn("both requests complete", self.log.read_text())


class ArchivedCampaignTest(unittest.TestCase):
    campaign = rm.EXPERIMENT / "campaigns" / "20270101-214757-67a5bf3"

    def test_compressed_completion_files_preserve_original_bytes(self):
        # SHA-256 of the uncompressed batch-complete.json files at b895fe7.
        digests = {
            "memory": "ee199e9b742420dafdbf3b44c77998988830afa21ca5c9594f0bff577c1bf65d",
            "long": "4475f49bd452af6f11aba49d90aa1466ef0db66034f669f286a2ceb197b8b586",
        }
        for run, expected in digests.items():
            path = self.campaign / "artifacts" / run / "batch-complete.json.gz"
            with self.subTest(run=run), gzip.open(path) as evidence_file:
                self.assertEqual(hashlib.sha256(evidence_file.read()).hexdigest(), expected)

    def test_withdrawal_covers_every_saved_corner_including_resumed_jobs(self):
        campaign = self.campaign
        correction = json.loads((campaign / "results.json").read_text())
        prior = (campaign / "results.withdrawn.json").read_bytes()
        self.assertEqual(hashlib.sha256(prior).hexdigest(), correction["supersedes_sha256"])
        keys = {grade.unit_key(*u) for u in grade.units()}
        self.assertEqual(set(correction["units"]), keys)
        for run, count in (("memory", 10), ("long", 9)):
            env, digest_on_disk = grade.load_envelope(campaign, run)
            self.assertEqual(digest_on_disk, correction["envelope_sha256"][run])
            req = json.loads((campaign / f"{run}.request.json").read_text())
            body = (campaign / f"{run}.body.spice").read_bytes()
            digest = hashlib.sha256(body).hexdigest()
            jobs = evidence.check_envelope(campaign, run, req, digest, env)
            self.assertEqual(len(jobs), count)
            self.assertEqual(jobs, correction["worker_jobs"][run])
            with self.assertRaisesRegex(SystemExit, "production batch bench"):
                evidence.validate(campaign, run, env)
            values = grade.corner_values(env)
            self.assertEqual(set(values), keys)
            for unit in grade.units():
                key = grade.unit_key(*unit)
                histories, reason = grade.grade_run(run, values[key], unit)
                self.assertIsNone(histories)
                for missing in ("refb1_lp_s1", "refb1_ln_s1", "refb1_dob_t0", "refb1_vp_s1",
                                "posf0_vn_s2" if run == "memory" else "lposf0_vn_s2",
                                "negb1_lp_pre_s2" if run == "memory" else "lrefb1_d_t0"):
                    self.assertIn(missing, reason)
                row = correction["units"][key]
                self.assertIsNone(row["L_uv"])
                self.assertIsNone(row["U_uv"])
                self.assertTrue(row["withheld"])
                self.assertFalse(row["controls"])


class DeckTest(unittest.TestCase):
    def test_fresh_decision_cards_sample_the_correct_instance_and_time(self):
        for histories in rm.RUNS.values():
            cards = rm.measurement_cards(histories)
            lines = {m["name"]: m["spice"] for m in cards}
            self.assertEqual(len(lines), len(cards))
            for h in histories:
                for arm_spec in rm.arms(h):
                    name = arm_spec["name"]
                    tm = rm.times(h, arm_spec["group"])
                    for stage in ("s1", "s2", "t0"):
                        for pin in "pn":
                            card = f"{name}_v{pin}_{stage}"
                            if stage == "s2" and not rm.HISTORIES[h]["s2"]:
                                self.assertNotIn(card, lines)
                            else:
                                self.assertEqual(lines[card], f".meas tran {card} find v({name}{pin}) "
                                                 f"at={rm.t(tm[stage])}")
                    nodes = {"lp": f"x{name}.x1.lp", "ln": f"x{name}.x1.ln",
                             "do": f"do{name}", "dob": f"dob{name}"}
                    samples = {"s1": tm["s1"] + rm.CAPTURE, "t0": tm["t0"],
                               "cap": tm["t0"] + rm.CAPTURE}
                    if rm.HISTORIES[h]["s2"]:
                        samples.update(pre_s2=tm["s2"], s2=tm["s2"] + rm.CAPTURE)
                    for stage, time in samples.items():
                        for field, node in nodes.items():
                            card = f"{name}_{field}_{stage}"
                            self.assertEqual(lines[card], f".meas tran {card} find v({node}) "
                                             f"at={rm.t(time)}")

    def test_long_reset_delays_all_three_probes_and_trims_but_not_the_repeat(self):
        deck = rm.circuit(rm.RUNS["long"]).splitlines()
        for group in (0, 1):
            nominal = rm.times("ref", group)
            self.assertEqual(nominal["t0"] - nominal["s1"], 12.5)
            for h in ("lref", "lneg", "lpos"):
                tag = f"{h}{group}"
                tm = rm.times(h, group)
                self.assertEqual(tm["s1"], nominal["s1"])
                self.assertEqual(tm["s2"], nominal["s2"])
                self.assertEqual(tm["t0"] - nominal["t0"], 31.25)
                ramps = [tm["s1"]] + ([] if h == "lref" else [tm["s2"]]) + [tm["t0"]]
                self.assertIn(f"vck{tag} cku{tag} 0 {rm.clock(ramps)}", deck)
                self.assertIn(f"vu3{tag} u3{tag} 0 {rm.step(tm['t0'] - 3)}", deck)
                cal = next(line for line in deck if line.startswith(f"vcal{tag} "))
                self.assertIn(f"{rm.t(tm['t0'] - 3)} 0", cal)
                self.assertTrue(cal.endswith(f"{rm.t(tm['t0'] - 1)} 0)"))

    def test_the_disturbance_acts_during_reset_and_is_zero_from_t0(self):
        deck = rm.circuit(rm.RUNS["memory"]).splitlines()
        lines = {m["name"]: m["spice"] for m in rm.measurement_cards(rm.RUNS["memory"])}
        for group in (0, 1):
            tm = rm.times("dis", group)
            source = next(line for line in deck if line.startswith(f"vuddis{group} "))
            tokens = source.split("pwl(")[1].rstrip(")").split()
            points = [(float(a[:-1]), float(b)) for a, b in zip(tokens[::2], tokens[1::2])]
            active = [time for time, level in points if level]
            self.assertEqual(len(active), 2)
            # after S2 has fallen and the trim has stopped, before the probed rise
            self.assertGreater(points[1][0], tm["s2"] + rm.HIGH + rm.EDGE)
            self.assertGreater(points[1][0], tm["t0"] - rm.STILL)
            self.assertLess(max(active), tm["t0"])
            self.assertEqual(points[-1], (tm["t0"], 0))
            for spec in rm.arms("dis"):
                if spec["group"] == group:
                    n = spec["name"]
                    self.assertIn(f"Bdis{n} x{n}.x1.np 0 i = '{rm.DISTURB_A}*v(uddis{group})'", deck)
                    self.assertEqual(
                        lines[f"{n}_sink_s3"], f".meas tran {n}_sink_s3 max v(uddis{group}) "
                        f"from={rm.t(tm['t0'])} to={rm.t(tm['t0'] + rm.HOLD)}")
        for name in ("ref", "neg", "pos"):
            self.assertFalse([line for line in deck if line.startswith(f"Bdis{name}")])

    def test_disturbed_levels_scale_with_the_estimate(self):
        scales = [a["scale"] for a in rm.arms("dis") if a["group"] == 1]
        self.assertLess(min(scales), 1)
        self.assertGreater(max(scales), 1)
        for name in ("ref", "neg", "pos", "lref", "lneg", "lpos"):
            self.assertEqual({a["scale"] for a in rm.arms(name) if a["group"] == 1}, {1.0})

    def test_a_pin_meets_only_its_source_and_its_dut(self):
        histories = rm.RUNS["memory"] + rm.RUNS["long"][1:]
        deck = rm.circuit(histories)
        for spec in (a for h in histories for a in rm.arms(h)):
            for pin in (f"{spec['name']}p", f"{spec['name']}n"):
                users = [line.split()[0] for line in deck.splitlines()
                         if re.search(rf"(?<![\w.]){pin}(?![\w.])", line)
                         and not line.startswith((".", "*"))]
                kinds = sorted(u[:3].lower() if u[0] == "X" and u[1] == "s" else u[0].lower()
                               for u in users)
                # the source, the DUT, and the probe that reads the difference
                self.assertEqual(len(users), 3, (pin, users))
                self.assertEqual(sorted(k[0] for k in kinds), ["b", "x", "x"], (pin, users))

    def test_the_source_has_no_dc_path_to_the_pin(self):
        source = rm.HEADER.split(".subckt pinsrc")[1].split(".ends")[0]
        touching = [line.split()[0] for line in source.splitlines()[1:]
                    if " pin " in f" {line} " and not line.startswith("B")]
        self.assertEqual(touching, ["Cs"])

    def test_every_history_has_finders_on_both_sides_and_a_bracket_pair(self):
        for name in rm.HISTORIES:
            specs = rm.arms(name)
            self.assertEqual(len(specs), 6)
            self.assertLess(min(rm.FINDER_LEVELS), 0)
            self.assertGreater(max(rm.FINDER_LEVELS), 0)
        inner = sorted(abs(o) for o in rm.BRACKET_OFFSETS)
        self.assertLessEqual(2 * inner[-1] * 1e6, rm.MAX_WIDTH_UV)

    def test_clock_has_the_profile_timing(self):
        tm = rm.times("pos", 0)
        self.assertAlmostEqual(tm["t0"] - tm["s2"], 6.25)
        self.assertAlmostEqual(rm.times("lpos", 0)["t0"] - rm.times("lpos", 0)["s2"],
                               6.25 * (1 + rm.LONG_PERIODS))
        self.assertIn("3.225n 1 6.25n 1 6.35n 0", rm.clock([3.125]))


if __name__ == "__main__":
    unittest.main()
