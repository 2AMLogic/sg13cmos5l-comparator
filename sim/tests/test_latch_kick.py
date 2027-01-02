"""Guard the kickback bench of the sizing steps and its separate row 9 and row 10 gates."""

import json
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from kltsim import build, compare
from latchgeom import kick, offset, steps

CAMPAIGN = REPO / "sim/latchgeom/campaigns/20270102-steps-30ns"

GOOD = {
    "drv_on": 1.0, "drv_max": 0.0, "drv_min": 0.0,
    **{f"dout_{b}_{k}": v for b in ("1k", "float_small", "float_big")
       for k, v in (("pre", 0.0), ("edge", 0.0), ("rise", 30.5e-9), ("60", 1.0))},
    "bd30": 1e-3, "cd30": 0.1, "bd0": 1e-3, "cd0": 0.1, "bd60": 1e-3, "cd60": 0.1,
    "bd_disp_uv": 0.0, "cd_disp_uv": 0.0, "kick_sigdep_uv": 0.0,
    "qp29": 0.0, "qpmax": 0.0, "qpmin": -0.02, "qn29": 0.0, "qnmax": 0.0, "qnmin": -0.02,
    "qkick_p_fc": 20.0, "qkick_n_fc": 20.0, "qkick_fc": 20.0,
    "kick_1k_peak_mv": 100.0, "kick_1k_vinn_peak_mv": 100.0,
}
PULSE = {"drv_on": 1.0, "drv_max": 0.0, "drv_min": 0.0, "qp_end_fc": 29.985,
         "qn_end_fc": 29.985, "qkick_p_fc": 30.0, "qkick_n_fc": 30.0}


class KickBenchTest(unittest.TestCase):
    def test_only_the_setup_before_29_ns_differs_from_the_base_bench(self):
        base = (build.HERE / "benches/kickback.circuit.spice").read_text().splitlines()
        made = kick.circuit().splitlines()
        self.assertEqual([s for s in base if s not in made],
                         [s for s in base if s in kick.CHANGES and s not in kick.CHANGES[s]])
        added = [s for s in made if s not in base]
        self.assertEqual(sum(s.startswith("Bsw") for s in added), 4)
        self.assertIn("vdrv drv 0 pwl(0 1 28n 1 28.1n 0)", added)
        names = [s.split()[0].lower() for s in made if s and s[0] not in "*.+"]
        self.assertEqual(len(names), len(set(names)), "a repeated element name")

    def test_four_designs_and_the_control_run_at_the_three_offset_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            kick.main(["build", tmp])
            requests = {p.name.split(".")[0]: json.loads(p.read_text())
                        for p in Path(tmp).glob("*.request.json")}
            self.assertEqual(set(requests), {*(f"fresh_{leg}" for leg in steps.TAKEN), kick.CALIBRATION})
            corrected = build.request_for("kickback", "kickback", False, build.STEP)["measurements"]
            for name, req in requests.items():
                points = [(u["process"].removeprefix("mos_"), u["temperature_c"], u["supply_v"]["vsup"])
                          for u in req["corners"]["units"]]
                self.assertEqual(points, offset.POINTS)
                self.assertEqual(req["backend"], "batch")
                self.assertIs(req["options"]["require_pdk_match"], True)
                if name != kick.CALIBRATION:
                    self.assertEqual(req["measurements"][:len(corrected)], corrected)
                    text = steps.legs(only=[name.removeprefix("fresh_")])[name.removeprefix("fresh_")]
                    self.assertIn(text, (Path(tmp) / f"{name}.body.spice").read_text())

    def test_each_row_is_gated_on_its_own_evidence(self):
        self.assertEqual(kick.issues(GOOD, PULSE), {9: [], 10: []})
        for change, rows in (({"dout_1k_pre": 1.0}, {9}), ({"dout_float_big_edge": 1.0}, {10}),
                             ({"dout_1k_rise": 45.1e-9}, {9}), ({"dout_float_small_rise": None}, {10}),
                             ({"cd30": 0.0930352}, {10}), ({"bd_disp_uv": None}, {10}),
                             ({"bd_disp_uv": math.inf}, {10}), ({"cd_disp_uv": -math.inf}, {10}),
                             ({"cd_disp_uv": math.nan}, {10}),
                             ({"qn29": None}, {9}), ({"drv_max": 1e-3}, {9, 10}), ({"drv_on": None}, {9, 10})):
            with self.subTest(change=change):
                found = kick.issues({**GOOD, **change}, PULSE)
                self.assertEqual({row for row, why in found.items() if why}, rows)
        found = kick.issues(GOOD, {**PULSE, "qn_end_fc": -29.985})
        self.assertTrue(found[9])
        self.assertFalse(found[10])

    def test_pulse_tolerance_includes_both_endpoints(self):
        for name in ("qp_end_fc", "qn_end_fc", "qkick_p_fc", "qkick_n_fc"):
            for edge, outside in ((29.7, -math.inf), (30.3, math.inf)):
                with self.subTest(name=name, edge=edge):
                    self.assertEqual(kick.calibration_issues({**PULSE, name: edge}), [])
                    bad = {**PULSE, name: math.nextafter(edge, outside)}
                    self.assertEqual(kick.issues(GOOD, bad), {9: [f"calibration failed {name}"], 10: []})

    def test_verdict_needs_qualification(self):
        self.assertEqual(kick.verdict(9, 20.0, []), "met")
        self.assertEqual(kick.verdict(9, 25.1, []), "missed")
        self.assertIn("no verdict", kick.verdict(9, 20.0, ["failed dout_1k_pre"]))

    def test_corrected_gates_are_those_of_the_shared_reducer(self):
        self.assertEqual(compare.kickback_issues(GOOD), {9: [], 10: []})


class RecordedCampaignTest(unittest.TestCase):
    """The committed tables of 20270102-steps-30ns follow from the committed runs."""

    def test_kickback_tables_reproduce(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "kickback.md"
            kick.main(["reduce", str(CAMPAIGN), str(out)])
            self.assertEqual(out.read_text(), (CAMPAIGN / "kickback.md").read_text())

    def test_offset_tables_reproduce(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "offset.md"
            offset.main(["reduce", str(CAMPAIGN), str(out)])
            self.assertEqual(out.read_text(), (CAMPAIGN / "offset.md").read_text())

    def test_nonfinite_displacement_invalidates_only_dependent_row_10_cells(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in CAMPAIGN.glob("fresh_*"):
                shutil.copy(path, tmp)
            path = Path(tmp) / "fresh_sw2.envelope.json"
            env = json.loads(path.read_bytes())
            tt = next(c for c in env["corners"] if c["process"] == "mos_tt")
            next(m for m in tt["measurements"] if m["name"] == "bd_disp_uv")["value"] = "overflow"
            path.write_text(json.dumps(env).replace('"overflow"', "1e999"))
            lines = kick.report(Path(tmp))
        charge, residue, _ = [s for s in lines if s.startswith("| `sw2` | tt/")]
        self.assertIn("| -2.45 | -2.45 |", charge)
        self.assertTrue(charge.endswith("| met |"))
        self.assertIn("| — | — | no verdict: missing bd_disp_uv |", residue)
        self.assertNotIn("+inf", residue)
        # The next step can still compare against DR-0005.
        self.assertTrue(any(s.startswith("| `mt8_sw2` | tt/") and s.endswith("| +0.19 | — | met |")
                            for s in lines))

    def test_a_run_of_another_design_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in CAMPAIGN.glob("fresh_sw2.*"):
                (Path(tmp) / path.name.replace("sw2", "dr0005")).write_bytes(path.read_bytes())
            with self.assertRaisesRegex(ValueError, "deck differs"):
                kick.load(Path(tmp), "fresh_dr0005")


class OffsetComparisonTest(unittest.TestCase):
    @staticmethod
    def point(mids):
        return {**offset.statistic(list(mids.values())), "midpoints": mids,
                "draws": len(mids), "distinct_vth": len(mids)}

    def test_paired_errors_follow_seeds_even_when_draw_order_changes(self):
        before = self.point({11: 0., 22: 1., 33: 2., 44: 3.})
        after = self.point({44: 6., 33: 4., 22: 2., 11: 0.})
        se_mean, se_sigma = offset.paired_errors(after, before)
        self.assertAlmostEqual(se_mean, math.sqrt(5 / 3) / 2)
        # Removing an endpoint gives Δσ = 1, removing an interior pair gives √(7/3).
        self.assertAlmostEqual(se_sigma, math.sqrt(3 / 4) * (math.sqrt(7 / 3) - 1))

    def test_different_seed_sets_withhold_only_the_unpaired_changes(self):
        a = self.point({i: (-1)**i * 1e-3 for i in range(200)})
        b = self.point({i: (-1)**i * 1e-3 for i in range(1, 201)})
        lines = offset.comparison([{"leg": leg, "points": {"tt": row}} for leg, row in
                                   zip(steps.TAKEN, (a, b, b))])
        self.assertIn("within | within", lines[-1])
        self.assertIn("mismatch seeds differ", lines[-1])
        self.assertTrue(lines[-1].endswith("| +0.0000 ± 0.0000 / +0.000 ± 0.000 |"))

    def test_sigma_interval_matches_the_chi_square_tables(self):
        # chi-square quantiles at 199 degrees of freedom: 161.826 (2.5 %), 239.960 (97.5 %)
        self.assertAlmostEqual(offset.chi_square_quantile(0.025, 199), 161.826, delta=0.02)
        self.assertAlmostEqual(offset.chi_square_quantile(0.975, 199), 239.960, delta=0.02)
        lo, hi = offset.sigma_interval(1.0, 200)
        self.assertAlmostEqual(lo, 0.9107, places=3)
        self.assertAlmostEqual(hi, 1.1089, places=3)

    def test_a_point_without_bounds_gives_no_change_and_no_verdict(self):
        good = self.point(dict(enumerate([-1e-3, 1e-3] * 100)))
        lost = {"draws": 200, "distinct_vth": 200}
        made = offset.comparison([{"leg": leg, "points": {"tt": row}} for leg, row in
                                  zip(steps.TAKEN, (good, good, lost, good))])
        rows = [s for s in made if "| tt |" in s]
        self.assertIn("+0.0000 ± 0.0000 / +0.000 ± 0.000", rows[1])
        self.assertIn("no verdict", rows[2])
        self.assertIn("none: this point has no statistic", rows[2])
        self.assertIn("none: `mt8_sw2` has no statistic", rows[3])
        self.assertEqual(offset.resolution({"L": 7e-3, "U": 9e-3}, 8e-3), "not resolved")


if __name__ == "__main__":
    unittest.main()
