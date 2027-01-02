"""Topology comparison (issue #5): candidates, noise sources, reducer. No PDK needed."""

import json
import math
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from design import netlist  # noqa: E402
from harness import dut, pdk  # noqa: E402
from kltsim import noise, topology, topology_report  # noqa: E402

STUDY_BASELINE = REPO / "sim" / "topology-comparison" / "netlists" / "baseline.spice"
BINDINGS = {
    # The latch as DR-0004 simulated it, before DR-0005 (netlists/README.md).
    "baseline": REPO / "sim" / "candidates" / "baseline.dut.json",
    "doubletail": REPO / "sim" / "candidates" / "doubletail.dut.json",
    "preamp": REPO / "sim" / "candidates" / "preamp.dut.json",
}


def netlister_available():
    try:
        return bool(shutil.which("klt") and shutil.which("xschem") and pdk.find_pdk())
    except pdk.PdkNotFound:
        return False


X0 = "ap0 an0 clk ibn0 dout0 doutb0 vdd 0".split()


class CandidateTest(unittest.TestCase):
    def test_candidates_bind_and_keep_the_pin_order(self):
        for name in ("doubletail", "preamp"):
            d = dut.load(BINDINGS[name])
            self.assertEqual(d.provenance, "schematic")
            self.assertIn(".subckt comparator_dut vinp vinn clk ibias dout doutb vdd vss",
                          d.netlist_bytes.decode())

    def test_bound_design_cannot_narrow_its_contract(self):
        self.assertNotIn("contract", json.loads(BINDINGS["baseline"].read_text()))
        # The same narrowed binding, read as the bound design, must be refused:
        # the candidate netlist has no comparator_dut_analog.
        candidate = BINDINGS["doubletail"]
        with mock.patch.object(dut, "DUT_CONFIG", candidate):
            with self.assertRaisesRegex(dut.DutError, "comparator_dut_analog"):
                dut.load(candidate)

    def test_contract_may_only_name_contract_subcircuits(self):
        cfg = json.loads(BINDINGS["doubletail"].read_text())
        for bad in (["comparator_dt"], ["comparator_dut_latch"]):
            with tempfile.TemporaryDirectory(dir=REPO / "sim" / "candidates") as tmp:
                path = Path(tmp) / "x.dut.json"
                path.write_text(json.dumps(dict(cfg, contract=bad)))
                with self.assertRaisesRegex(dut.DutError, "contract must name comparator_dut"):
                    dut.load(path)

    def test_preamp_latch_is_the_bound_core(self):
        def core(path):
            text = path.read_text()
            start = text.index(".subckt comparator ")
            return text[start:text.index(".ends", start)]
        self.assertEqual(core(REPO / "design" / "candidates" / "preamp.spice"),
                         core(STUDY_BASELINE))

    def test_preamp_schematic_is_frozen_apart_from_the_bound_core(self):
        """Its own core carries the sizes of the study. No PDK needed."""
        _, search, _, _ = netlist.CANDIDATES["preamp"]
        self.assertNotIn(netlist.DESIGN_DIR, search)
        sch = (search[0] / "comparator.sch").read_text()
        drawn = {name: dict(re.findall(r"\b(w|l|ng)=(\S+)", rest))
                 for name, rest in re.findall(r"\{name=(M\w+) (model=[^}]*)\}", sch)}
        text = STUDY_BASELINE.read_text()
        start = text.index(".subckt comparator ")
        cards = {l.split()[0][1:]: dict(re.findall(r"\b(w|l|ng)=(\S+)", l))
                 for l in text[start:text.index(".ends", start)].splitlines() if l.startswith("XM")}
        self.assertEqual(len(cards), 24)
        self.assertEqual(drawn, cards)

    @unittest.skipUnless(netlister_available(), "klt, xschem or the pinned PDK unavailable")
    def test_candidates_regenerate_as_the_study_recorded_them(self):
        for name in netlist.CANDIDATES:
            with self.subTest(name):
                self.assertEqual(netlist.build(name),
                                 (netlist.CANDIDATE_DIR / f"{name}.spice").read_text())

    def test_doubletail_first_stage_sizes_are_the_baseline_ones(self):
        def cards(path, sub):
            text = path.read_text()
            start = text.index(f".subckt {sub} ")
            return {l.split()[0]: l.split()[5:] for l in text[start:text.index(".ends", start)].splitlines()
                    if l.startswith("XM")}
        base = cards(STUDY_BASELINE, "comparator")
        dt = cards(REPO / "design" / "candidates" / "doubletail.spice", "comparator_dt")
        for dev in ("XMT", "XMSW", "XM1", "XM2", "XM9", "XM10", "XM3", "XM4", "XM5", "XM6"):
            self.assertEqual(dt[dev], base[dev], dev)


class NoiseSourceTest(unittest.TestCase):
    def test_flatten_resolves_pins_through_the_hierarchy(self):
        text = BINDINGS["preamp"].parent.parent.joinpath("..", "design", "candidates", "preamp.spice").resolve().read_text()
        devices = noise.flatten(text, "comparator_dut", "X0", X0)
        self.assertEqual(devices["xmp1"], {"d": "x0.pon", "g": "ap0", "s": "x0.ptail",
                                           "b": "0", "model": "sg13_lv_nmos"})
        # the latch's vinp is the preamplifier's pop, a net of the DUT instance
        self.assertEqual(devices["x1.xm1"]["g"], "x0.pop")
        self.assertEqual(devices["x1.xm1"]["d"], "x0.x1.np")
        self.assertEqual(devices["x1.xm5"]["s"], "vdd")

    def test_every_allocation_lists_every_transistor_once(self):
        for name, binding in BINDINGS.items():
            d = dut.load(binding)
            alloc = topology.allocation_for(d)
            self.assertEqual(alloc["dut_netlist_sha256"], d.netlist_sha256, name)
            devices = noise.flatten(d.netlist_bytes.decode(), "comparator_dut", "X0", X0)
            noise.check_allocation(alloc, devices)
            self.assertTrue(all(x["treatment"] == "internal" for x in alloc["devices"]), name)
            self.assertEqual(alloc["pin_na"], 0.0)

    def test_allocation_with_a_missing_or_repeated_device_is_refused(self):
        d = dut.load(BINDINGS["baseline"])
        alloc = topology.allocation_for(d)
        devices = noise.flatten(d.netlist_bytes.decode(), "comparator_dut", "X0", X0)
        short = dict(alloc, devices=alloc["devices"][1:])
        twice = dict(alloc, devices=alloc["devices"] + alloc["devices"][:1])
        for bad in (short, twice):
            with self.assertRaises(noise.NoiseError):
                noise.check_allocation(bad, devices)

    def test_density_matches_the_stated_conductance(self):
        ts = 2e-11
        na = noise.amplitude(1e-3, 1.0, ts)
        density = na * math.sqrt(2 * ts)
        self.assertAlmostEqual(density, math.sqrt(4 * noise.BOLTZMANN * 300.15 * 1e-3), delta=1e-18)

    def test_sources_are_gated_by_phase_and_scaled_by_nscale(self):
        d = dut.load(BINDINGS["baseline"])
        alloc = topology.allocation_for(d)
        lines = noise.emit(alloc, d.netlist_bytes.decode(), {"X0": X0})
        v = [l for l in lines if l.startswith("Vnz_")]
        b = [l for l in lines if l.startswith("Bnz_")]
        self.assertEqual(len(v), len(noise.sources(alloc)))
        self.assertEqual(len(v), len(b))
        self.assertTrue(all("{nscale*" in l for l in v))
        pair = next(l for l in b if l.startswith("Bnz_x0_x1_xm1_e "))
        self.assertIn(" x0.x1.np x0.x1.tail ", pair)
        self.assertIn("*v(clk)/v(vdd)'", pair)
        reset = next(l for l in b if l.startswith("Bnz_x0_x1_xm7_r "))
        self.assertIn("*(1-v(clk)/v(vdd))'", reset)
        # the input pair is off in reset: no reset-phase source
        self.assertFalse(any(l.startswith("Bnz_x0_x1_xm1_r ") for l in b))

    def test_sibling_control_keeps_the_pin_source_and_adds_no_pair_source(self):
        d = dut.load(BINDINGS["baseline"])
        alloc = topology.allocation_for(d, "-sibling")
        self.assertEqual(alloc["pin_na"], topology.SIBLING_PIN_NA)
        injected = {dev for dev, _, _, _ in noise.sources(alloc)}
        self.assertEqual(injected, set(topology.SIBLING_INTERNAL))
        density = alloc["pin_na"] * math.sqrt(2 * alloc["ts_s"])
        self.assertAlmostEqual(density * 1e9, 36.27, places=2)


class NoiseRequestTest(unittest.TestCase):
    def test_noise_body_has_one_dut_per_rung_and_no_pin_noise(self):
        d = dut.load(BINDINGS["doubletail"])
        alloc = topology.allocation_for(d)
        rungs = [0.0, 1.0, -1.0, 0.2, -0.2]
        body = topology.noise_body("noise", d, alloc, rungs, 1.0)
        self.assertEqual(sum(l.startswith("X") and l.endswith(" comparator_dut")
                             for l in body.splitlines()), len(rungs))
        self.assertIn(".param vn_na=0.0", body)
        self.assertIn(".param nscale=1.0", body)
        self.assertIn(".param nscale=0.0", topology.noise_body("z", d, alloc, rungs, 0.0))
        names = [m["name"] for m in topology.noise_measurements(alloc, rungs, activity=False)]
        for r in ("z0", "p1", "m1", "p0_2", "m0_2"):
            self.assertIn(f"hit_{r}", names)
            self.assertIn(f"res_{r}", names)

    def test_three_points_are_the_named_ones(self):
        self.assertEqual(topology.THREE, [("mos_tt", 27, 1.2), ("mos_ss", -40, 1.08),
                                          ("mos_ff", 125, 1.32)])
        self.assertEqual(len(topology.GRID), 45)


class StatisticTest(unittest.TestCase):
    def test_two_rung_sigma(self):
        # 16 % and 84 % at -/+0.3 mV is one sigma each side: sigma = 0.3 mV
        est = topology_report.sigma_two_rung(0.3, 63, 337, 400)
        self.assertAlmostEqual(est["sigma_mv"], 0.3, delta=0.005)
        self.assertGreater(est["se_mv"], 0)

    def test_saturated_or_off_center_rung_gives_no_sigma(self):
        self.assertIsNone(topology_report.sigma_two_rung(1.0, 0, 0, 0)["sigma_mv"])
        for lo, hi in ((0, 400), (10, 400), (0, 390), (210, 390), (10, 190)):
            self.assertIsNone(topology_report.sigma_two_rung(1.0, lo, hi, 400)["sigma_mv"])

    def _env(self, plus, minus, n=464, repeat=False):
        corners = []
        for k in range(n):
            meas = {"vn0_a": 0.0 if repeat else k * 1e-9, "vn0_b": 1.0, "vn1_a": 2.0}
            for mv in (0.0, 1.0, -1.0, 0.2, -0.2, 0.5, -0.5):
                r = topology_report.rung(mv)
                high = 1.0 if (mv > 0 and k % 100 < plus) or (mv < 0 and k % 100 < minus) else 0.0
                meas[f"hit_{r}"], meas[f"res_{r}"] = high, 0.5
            corners.append({"corner_id": f"mos_tt/1.200V/27C/mc{k}", "process": "mos_tt",
                            "supply_v": {"vsup": 1.2}, "temperature_c": 27, "status": "pass",
                            "measurements": [{"name": a, "value": b} for a, b in meas.items()]})
        return {"corners": corners}

    def test_pilot_samples_choose_and_grading_samples_estimate(self):
        res = topology_report.reduce_noise(self._env(84, 16), [0.2, 0.5, 1.0], 64)["tt/27/1.20"]
        self.assertEqual((res["pilot_samples"], res["grade_samples"]), (64, 400))
        self.assertEqual(res["estimate"]["n"], 400)
        self.assertEqual(res["estimate"]["high_at_plus"], 336)
        self.assertTrue(res["valid"])
        self.assertAlmostEqual(res["u_mv"], math.hypot(res["estimate"]["sigma_mv"],
                                                       topology_report.SIGMA_FLICKER_MV))

    def test_repeated_draws_or_saturation_leave_the_point_invalid(self):
        self.assertFalse(topology_report.reduce_noise(
            self._env(84, 16, repeat=True), [0.2, 0.5, 1.0], 64)["tt/27/1.20"]["valid"])
        sat = topology_report.reduce_noise(self._env(100, 0), [0.2, 0.5, 1.0], 64)["tt/27/1.20"]
        self.assertFalse(sat["valid"])
        self.assertIsNone(sat["estimate"]["sigma_mv"])
        self.assertFalse(topology_report.reduce_noise(
            self._env(84, 16, n=300), [0.2, 0.5, 1.0], 64)["tt/27/1.20"]["valid"])

    def test_repeated_trial_id_leaves_the_point_invalid(self):
        env = self._env(84, 16)
        # A unit collected twice: one trial id now stands for two rows.
        env["corners"][463]["corner_id"] = env["corners"][462]["corner_id"]
        res = topology_report.reduce_noise(env, [0.2, 0.5, 1.0], 64)["tt/27/1.20"]
        self.assertEqual((res["samples"], res["distinct_samples"]), (464, 463))
        self.assertFalse(res["valid"])
        self.assertEqual(res["invalid_causes"], ["1 repeated trial id", "1 trial missing of 464"])

    def test_only_the_requested_trial_ids_can_be_graded(self):
        for suffix in ("mc464", "mc-1", "mc00", "mcX", ""):
            with self.subTest(suffix=suffix):
                env = self._env(84, 16)
                first = env["corners"][0]
                first["corner_id"] = first["corner_id"].replace("mc0", suffix)
                noise = topology_report.reduce_noise(env, topology_report.PAIRS_MV, 64)
                res = noise["tt/27/1.20"]
                self.assertEqual((res["pilot_samples"], res["grade_samples"]), (63, 400))
                self.assertEqual(res["rungs"]["+0.2"]["grade_high"], 336)
                self.assertIn("1 trial missing of 464", res["invalid_causes"])
                self.assertNotIn("u_mv", res)
                self.assertEqual(topology_report.noise_summary(noise, {})["valid_points"], 0)

    def test_extra_unique_trial_invalidates_a_complete_point(self):
        env = self._env(84, 16, n=465)
        res = topology_report.reduce_noise(env, topology_report.PAIRS_MV, 64)["tt/27/1.20"]
        self.assertFalse(res["valid"])
        self.assertEqual(res["grade_samples"], 400)
        self.assertNotIn("u_mv", res)

    def test_sibling_control_has_no_pilot(self):
        baseline = topology_report.STUDY / "campaigns" / "20270101-three" / "baseline"
        env, _ = topology_report.load(baseline / "noise_sib.envelope.json")
        control = topology_report.reduce_noise(env, [1.0], 0)
        self.assertEqual(len(control), 3)
        for point, res in control.items():
            with self.subTest(point=point):
                self.assertTrue(res["valid"], res["invalid_causes"])
                self.assertEqual((res["pilot_samples"], res["grade_samples"]), (0, 400))

    def test_placeholders_are_neither_draws_nor_decisions(self):
        for measured, pilot, grade in ((0, 0, 0), (232, 64, 168)):
            with self.subTest(measured=measured):
                env = self._env(84, 16)
                for row in env["corners"][measured:]:
                    row["status"] = "error"
                    for m in row["measurements"]:
                        m["value"] = None
                res = topology_report.reduce_noise(env, topology_report.PAIRS_MV, 64)["tt/27/1.20"]
                self.assertEqual(res["invalid_causes"], [f"{464 - measured} error placeholders"])
                self.assertEqual(res["distinct_draws"], measured)
                self.assertEqual((res["pilot_samples"], res["grade_samples"]), (pilot, grade))
                self.assertIsNone(res["estimate"]["sigma_mv"])
                self.assertTrue(all(r["pilot_unresolved"] == r["grade_unresolved"] == 0
                                    for r in res["rungs"].values()))

    def test_missing_measurements_and_real_unresolved_decisions_are_distinct(self):
        env = self._env(84, 16)
        for index, name, value in ((64, "vn0_a", None), (65, "hit_p0_2", None),
                                   (66, "res_p0_2", 0.1)):
            row = env["corners"][index]
            next(m for m in row["measurements"] if m["name"] == name)["value"] = value
        res = topology_report.reduce_noise(env, topology_report.PAIRS_MV, 64)["tt/27/1.20"]
        self.assertEqual(res["distinct_draws"], 463)
        self.assertEqual(res["rungs"]["+0.2"]["grade_unresolved"], 1)
        self.assertIn("1 unresolved trial at the chosen pair", res["invalid_causes"])
        self.assertIsNone(res["estimate"]["sigma_mv"])

    def test_pilot_only_has_no_estimate(self):
        env = self._env(84, 16, n=64)
        res = topology_report.reduce_noise(env, topology_report.PAIRS_MV, 64)["tt/27/1.20"]
        self.assertEqual(res["grade_samples"], 0)
        self.assertIsNone(res["estimate"]["sigma_mv"])
        self.assertIn("400 trials missing of 464", res["invalid_causes"])

    def test_noise_summary_counts_valid_points_only(self):
        reduce = lambda env: topology_report.reduce_noise(env, [0.2, 0.5, 1.0], 64)
        noise = reduce(self._env(84, 16))
        other, short = self._env(84, 16), self._env(84, 16, n=300)
        for c in other["corners"]:
            c["corner_id"], c["supply_v"] = c["corner_id"].replace("1.200V", "1.080V"), {"vsup": 1.08}
        for c in short["corners"]:
            c["corner_id"], c["temperature_c"] = c["corner_id"].replace("27C", "125C"), 125
        noise.update(reduce(other))
        noise.update(reduce(short))
        pts = {pt: {"qkick_fc": 4.0, "kickback_valid": True} for pt in noise}
        s = topology_report.noise_summary(noise, pts)
        self.assertEqual((s["points_with_trials"], s["valid_points"]), (3, 2))
        self.assertEqual(s["u_within_target"], 2)
        self.assertEqual(s["noise_and_kickback_within_target"], 2)
        self.assertEqual([i["point"] for i in s["invalid"]], ["tt/125/1.20"])
        self.assertIn("164 trials missing of 464", s["invalid"][0]["causes"])
        self.assertEqual(topology_report.noise_summary({}, {}), {"points_with_trials": 0, "valid_points": 0, "invalid": []})

    def test_zero_noise_control_reports_an_undecided_rung(self):
        def corner(k, res_zero):
            meas = {"vn0_a": 0.0, "vn0_b": 0.0, "vn1_a": 0.0, "hit_z0": 0.0, "res_z0": res_zero,
                    "hit_p1": 1.0, "res_p1": 0.5, "hit_m1": 0.0, "res_m1": 0.5}
            return {"corner_id": f"mos_ss/1.080V/-40C/mc{k}", "process": "mos_ss",
                    "supply_v": {"vsup": 1.08}, "temperature_c": -40, "status": "fail",
                    "measurements": [{"name": a, "value": b} for a, b in meas.items()]}
        z = topology_report.reduce_zero({"corners": [corner(k, 0.03) for k in range(4)]})["ss/-40/1.08"]
        self.assertEqual(z["unresolved"], ["z0"])
        self.assertTrue(z["identical_decisions"] and z["sources_zero"])
        z = topology_report.reduce_zero({"corners": [corner(k, 0.5) for k in range(4)]})["ss/-40/1.08"]
        self.assertEqual(z["unresolved"], [])


class PinnedBaselineTest(unittest.TestCase):
    def test_pinned_baseline_is_the_netlist_the_baseline_runs_used(self):
        import hashlib
        sha = hashlib.sha256(STUDY_BASELINE.read_bytes()).hexdigest()
        self.assertEqual(dut.load(BINDINGS["baseline"]).netlist_sha256, sha)
        bodies = sorted((REPO / "sim/topology-comparison/campaigns").glob("*/baseline/*.body.spice"))
        self.assertTrue(bodies)
        for body in bodies:
            with self.subTest(body=body.name):
                self.assertIn(f"id=comparator-sg13g2-d0e54c9-port sha256={sha}", body.read_text())

    def test_pinned_baseline_is_not_the_bound_design(self):
        self.assertNotEqual(dut.load(BINDINGS["baseline"]).netlist_sha256,
                            dut.load(REPO / "sim" / "dut.json").netlist_sha256)


if __name__ == "__main__":
    unittest.main()
