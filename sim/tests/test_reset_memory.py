"""Reset-memory (R7) bench and grader, without a simulator.

Run from the repo root:  python3 -m unittest discover -s sim/tests
"""

import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))

from kltsim import reset_memory as rm  # noqa: E402
from kltsim import reset_memory_grade as grade  # noqa: E402

VDD, VCM = 1.2, 0.6
VFO = rm.full_overdrive(VDD, VCM)


def arm(level_uv, decision, s2=0):
    """Measurements of one qualifying probe that decides as named."""
    rails = {"high": (VDD, 0.0), "low": (0.0, VDD), "unresolved": (0.6, 0.55)}[decision]
    out = {"d_t0": level_uv * 1e-6, "prog": level_uv * 1e-6, "vp_t0": VCM, "vn_t0": VCM,
           "lp_t0": VDD, "ln_t0": VDD, "do_t0": 0.0, "do_s1": 0.0, "dob_s1": VDD,
           "d_s1": -VFO, "cal_max": 0.0, "sp_max": VCM, "sp_min": VCM, "sn_max": VCM,
           "sn_min": VCM, "lp_cap": rails[0], "ln_cap": rails[1], "do_cap": rails[0],
           "dob_cap": rails[1], "do_hold": rails[0], "dob_hold": rails[1], "tres": 1e-9}
    if s2:
        up, down = (VDD, 0.0) if s2 > 0 else (0.0, VDD)
        out.update({"d_s2": s2 * VFO, "lp_s2": up, "ln_s2": down, "do_s2": up, "dob_s2": down,
                    "cal_s2_max": 0.0, "sp_s2_max": VCM, "sp_s2_min": VCM,
                    "sn_s2_max": VCM, "sn_s2_min": VCM})
    return out


def history(name, threshold_uv, levels=(-20, -2, -0.5, 0.5, 2, 20), edit=None, clock=None):
    """Envelope values of a history whose threshold sits at ``threshold_uv``."""
    values = {f"{name}_est": threshold_uv * 1e-6, f"{name}_est_max": threshold_uv * 1e-6,
              f"{name}_est_min": threshold_uv * 1e-6}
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
        level = offset if spec["group"] == 0 else threshold_uv + offset
        probe = arm(level, "high" if level > threshold_uv else "low", rm.HISTORIES[name]["s2"])
        if edit:
            edit(spec["name"], probe)
        values.update({f"{spec['name']}_{k}": v for k, v in probe.items()})
    return grade.grade_history(values, name, VDD, VFO, VCM)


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


class ChangeTest(unittest.TestCase):
    """The worked examples of spec/grading-examples.md."""

    def test_worked_examples(self):
        for after, expected in (((0, 10), (0, 10)), ((20, 30), (10, 30)), ((-30, -20), (20, 40))):
            c = grade.change((0, 10), after)
            self.assertEqual((c["L"], c["U"]), expected)

    def test_signed_interval(self):
        self.assertEqual(grade.change((0, 10), (20, 30))["signed"], [10, 30])


class DecisionTest(unittest.TestCase):
    def test_decision_needs_latch_and_outputs(self):
        self.assertEqual(grade.decide(arm(1, "high"), VDD), "high")
        self.assertEqual(grade.decide(arm(1, "low"), VDD), "low")
        stale = arm(1, "high")
        stale.update(do_cap=0.0, dob_cap=VDD)       # the output kept its old polarity
        self.assertEqual(grade.decide(stale, VDD), "unresolved")

    def test_checks_name_the_failure(self):
        cases = {
            "initialising pin level": {"d_s1": -0.9 * VFO},
            "did not leave dout low": {"do_s1": VDD},
            "trim on": {"cal_max": 1.0},
            "source moved": {"sp_max": VCM + 2e-6},   # two units of the sixth digit
            "from the common mode": {"vp_t0": VCM + 2e-3},
            "not reset": {"ln_t0": 0.5},
            "preceding pin level": {"d_s2": 0.9 * VFO},
            "preceding decision": {"lp_s2": 0.0, "ln_s2": VDD},
            "d_t0 missing": {"d_t0": None},
        }
        for reason, edit in cases.items():
            with self.subTest(reason=reason):
                probe = arm(1, "high", s2=1)
                probe.update(edit)
                self.assertTrue(any(reason in m for m in grade.arm_checks(probe, "pos", VDD, VFO, VCM)))
        self.assertEqual(grade.arm_checks(arm(1, "high", s2=1), "pos", VDD, VFO, VCM), [])


class UnitTest(unittest.TestCase):
    def runs(self, ref=0.1, neg=0.2, pos=-0.3, dis=-60.0, lneg=0.1, lpos=0.1, again=0.1):
        memory = {"ref": history("ref", ref), "neg": history("neg", neg),
                  "pos": history("pos", pos), "dis": history("dis", dis)}
        long = {"ref": history("ref", again), "lneg": history("lneg", lneg),
                "lpos": history("lpos", lpos)}
        return memory, long

    def test_bounds_take_the_larger_sign(self):
        unit = grade.grade_unit(*self.runs())
        self.assertEqual(unit["withheld"], [])
        self.assertEqual(unit["L_uv"], max(unit["neg"]["L"], unit["pos"]["L"]))
        self.assertEqual(unit["U_uv"], max(unit["neg"]["U"], unit["pos"]["U"]))
        self.assertGreater(unit["U_uv"], 0)

    def test_identical_brackets_bound_the_change_by_their_width(self):
        unit = grade.grade_unit(*self.runs(ref=0.1, neg=0.1, pos=0.1))
        self.assertEqual(unit["L_uv"], 0)
        self.assertAlmostEqual(unit["U_uv"], 1.0)

    def test_a_blind_bench_gives_no_value(self):
        unit = grade.grade_unit(*self.runs(dis=-0.3))
        self.assertIsNone(unit["U_uv"])
        self.assertTrue(any("disturbance control" in w for w in unit["withheld"]))

    def test_a_disturbance_within_the_resolution_gives_no_value(self):
        unit = grade.grade_unit(*self.runs(dis=-4.0))
        self.assertGreater(unit["controls"]["disturbed"]["L"], 0)
        self.assertIsNone(unit["U_uv"])

    def test_memory_that_survives_a_long_reset_gives_no_value(self):
        unit = grade.grade_unit(*self.runs(lpos=5.0))
        self.assertIsNone(unit["U_uv"])
        self.assertTrue(any("long-reset control (long_pos)" in w for w in unit["withheld"]))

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
        values = {"vdd_meas": 1.2, "temp_meas": 27.0, "vcm_meas": 0.6, "cs_pf": 10.15,
                  "vfo": 1.02219}
        values.update(edit)
        return {"status": "pass", "exit": 0, "values": values}

    def test_six_digit_full_overdrive_is_accepted(self):
        graded, why = grade.grade_run("memory", self.corner(), self.UNIT)
        self.assertIsNone(why)
        self.assertEqual(sorted(graded), sorted(rm.RUNS["memory"]))

    def test_wrong_corner_or_missing_unit_has_a_reason(self):
        for edit, reason in (({"vdd_meas": 1.08}, "corner not applied"),
                             ({"vfo": 1.0}, "full overdrive"),
                             ({"vdd_meas": None}, "no simulation result (status pass)")):
            with self.subTest(reason=reason):
                graded, why = grade.grade_run("memory", self.corner(**edit), self.UNIT)
                self.assertIsNone(graded)
                self.assertIn(reason, why)
        self.assertEqual(grade.grade_run("memory", None, self.UNIT),
                         (None, "absent from the envelope"))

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
        import gzip, hashlib, json, tempfile
        from pathlib import Path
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
            reduced = grade.load_envelope(Path(tmp), "memory")
            again = Path(tmp) / "again.gz"
            grade.reduce_envelope(source, again)
            self.assertEqual(target.read_bytes(), again.read_bytes())
        self.assertEqual(grade.corner_values(reduced), grade.corner_values(full))
        self.assertEqual(reduced["environment"], full["environment"])
        self.assertEqual(reduced["reduced_from"]["sha256"], digest)
        self.assertNotIn("coverage", reduced)
        self.assertEqual(reduced["corners"][0]["job_id"], "j")

    def test_unit_keys_cover_the_grid_once(self):
        keys = [grade.unit_key(*u) for u in grade.units()]
        self.assertEqual(len(keys), 270)
        self.assertEqual(len(set(keys)), 270)


class DeckTest(unittest.TestCase):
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
