"""Guard the bias controls, extraction equivalence and decision grading."""

import contextlib
import hashlib
import io
import json
import math
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from harness import dut
from kltsim import build
from latchgeom import cost, record, separate, timing
from latchgeom import probe as switch_probe

from design import geometry as geo
from layout.core import bench, stitch

CAMPAIGNS = REPO / "sim/latchgeom/campaigns"
CORE = REPO / "layout/core"


class GeometryBenchTest(unittest.TestCase):
    def test_mt_is_the_only_difference_in_each_control_pair(self):
        legs = separate.comparisons(geo.GROUPED.read_text())
        for before, after in (("baseline", "mt"), ("others", "fingers")):
            delta = [(a, b) for a, b in zip(legs[before].splitlines(), legs[after].splitlines())
                     if a != b]
            self.assertEqual(len(delta), 1)
            a, b = delta[0]
            self.assertTrue(a.startswith("XMT "))
            self.assertEqual(a.replace("ng=1 ", "ng=8 "), b)
        for leg in ("minimum", "matched", "mixed"):
            self.assertEqual(timing.mirror(legs[leg], "test"), timing.mirror(legs["old_split"], "test"))
        self.assertEqual(legs["mixed"], dut.load().netlist_bytes.decode())

    def test_ratio_legs_change_only_the_mirror_and_switch_fingers(self):
        legs = separate.ratios(geo.GROUPED.read_text())
        self.assertEqual(legs["bound"], dut.load().netlist_bytes.decode())
        core = lambda text, name: [s for s in text.splitlines() if s.startswith(name + "_F")]
        for leg, (mt, msw) in separate.RATIO.items():
            with self.subTest(leg=leg):
                for name, count in (("XMT", mt), ("XMSW", msw)):
                    cards = core(legs[leg], name)
                    self.assertEqual(len(cards), count)
                    self.assertTrue(all(" w=10u " in card and " ng=1 " in card for card in cards))
                    # One strip: count + 1 columns of 0.5 um by 10 um, each counted once.
                    area = sum(float(x) for c in cards for x in re.findall(r" a[sd]=(\S+)p", c))
                    self.assertAlmostEqual(area, (count + 1) * 5.0)
                others = lambda text: [s for s in text.splitlines()
                                       if not s.startswith(("XMT_F", "XMSW_F"))]
                self.assertEqual(others(legs[leg]), others(legs["bound"]))
                self.assertEqual(len(timing.mirror(legs[leg], leg)), mt + 6)
        with tempfile.TemporaryDirectory() as tmp:
            separate.main([tmp, "--ratio"])
            request = json.loads((Path(tmp) / "ratio.request.json").read_text())
            self.assertEqual(sorted(p.name for p in Path(tmp).glob("*.request.json")),
                             ["kick_mt6.request.json", "kick_mt8.request.json", "ratio.request.json"])
            self.assertEqual(request["backend"], "batch")
            self.assertEqual(len(request["corners"]["units"]), 3)
            for leg in separate.KICKED:
                kick = json.loads((Path(tmp) / f"kick_{leg}.request.json").read_text())
                self.assertEqual(kick["backend"], "batch")
                self.assertIs(kick["options"]["require_pdk_match"], True)
                self.assertEqual([(u["process"], u["temperature_c"], u["supply_v"]) for u in
                                  kick["corners"]["units"]],
                                 [(f"mos_{p}", t, {"vsup": v}) for p, t, v in timing.CORNERS])
                # The deck names the copy and holds exactly that netlist.
                held = build.embedded_dut(f"kick_{leg}", (Path(tmp) / kick["netlist"]).read_text())
                self.assertEqual(held["netlist"], legs[leg])
                self.assertTrue(held["id"].endswith("+" + leg))
                self.assertNotEqual(held["sha256"], dut.load().netlist_sha256)
            names = {m["name"] for m in request["measurements"]}
            for leg in separate.RATIO:
                self.assertIn(f"{leg}_ids", names)
                for edge in ("rise", "fall"):
                    self.assertIn(f"{leg}_{edge}_01_td", names)

    def test_narrow_legs_halve_only_the_switch(self):
        legs = separate.ratios(geo.GROUPED.read_text(), separate.NARROW)
        self.assertEqual(legs["bound"], dut.load().netlist_bytes.decode())
        core = lambda text, name: [s for s in text.splitlines() if s.startswith(name + "_F")]
        others = lambda text: [s for s in text.splitlines()
                               if not s.startswith(("XMT_F", "XMSW_F"))]
        for leg, (mt, msw) in separate.NARROW.items():
            with self.subTest(leg=leg):
                for name, count in (("XMT", mt), ("XMSW", msw)):
                    cards = core(legs[leg], name)
                    self.assertEqual(len(cards), count)
                    self.assertTrue(all(" w=10u " in card and " ng=1 " in card for card in cards))
                    area = sum(float(x) for c in cards for x in re.findall(r" a[sd]=(\S+)p", c))
                    self.assertAlmostEqual(area, (count + 1) * 5.0)
                self.assertEqual(others(legs[leg]), others(legs["bound"]))
        self.assertEqual(core(legs["sw2"], "XMT"), core(legs["bound"], "XMT"))
        with tempfile.TemporaryDirectory() as tmp:
            separate.main([tmp, "--narrow"])
            self.assertEqual([p.name for p in Path(tmp).glob("*.request.json")],
                             ["narrow.request.json"])
            request = json.loads((Path(tmp) / "narrow.request.json").read_text())
            self.assertEqual(request["backend"], "batch")
            self.assertEqual(len(request["corners"]["units"]), 3)
            names = {m["name"] for m in request["measurements"]}
            for leg in separate.NARROW:
                for edge in ("rise", "fall"):
                    self.assertIn(f"{leg}_{edge}_01_td", names)
            built = (Path(tmp) / "narrow.body.spice").read_text()
        committed = REPO / "sim/latchgeom/campaigns/20270102-narrow/narrow.body.spice"
        self.assertEqual(built, committed.read_text())

    def test_batch_set_requires_the_pinned_worker_stamp_on_every_member(self):
        archived = CAMPAIGNS / "20270101-separation/artifacts/separate_both/report.json"
        remote = json.loads(archived.read_text())["environment"]["remote"]
        worker = remote["worker_environment"]["pdk"]
        pin = json.loads((REPO / "sim/pdk.json").read_text())
        self.assertEqual(worker["stamp_text"], "store:" + pin["revision"])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            separate.main([tmp])
            separate.ranking(out)  # repeated generation must not accumulate units
            bench.main([tmp])
            requests = {p.name.split(".")[0]: json.loads(p.read_text())
                        for p in out.glob("*.request.json")}
            self.assertEqual(set(requests), {"comparison", "rank_nodes", "core"})
            self.assertEqual(len(requests["comparison"]["corners"]["units"]), 3)
            self.assertEqual(len(requests["rank_nodes"]["corners"]["units"]), 39)
            grid = requests["core"]["corners"]
            self.assertEqual(len(grid["process"]) * len(grid["temperature_c"]) *
                             len(grid["supply_v"]["vsup"]), 45)
            for name, req in requests.items():
                with self.subTest(name=name):
                    self.assertEqual(req["backend"], "batch")
                    self.assertIs(req["options"]["require_pdk_match"], True)
                    self.assertEqual(req["models"]["pdk_expect"], {"stamp_sha256": worker["stamp_sha256"]})

    def test_local_probes_have_no_worker_requirements(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            separate.main([tmp, "--probe"])
            bench.main([tmp, "--probe"])
            switch_probe.main(out)
            batch = build.request_for("kickback", *build.RUNS["kickback"])
            local = build.local_probe(batch, timing.units(timing.CORNERS[:1]))
            self.assertTrue(batch["options"]["require_pdk_match"])
            self.assertIn("pdk_expect", batch["models"])
            for name in ("comparison", "core", "switch", "kickback"):
                with self.subTest(name=name):
                    req = (local if name == "kickback" else
                           json.loads((out / f"{name}.request.json").read_text()))
                    self.assertEqual(req["backend"], "local")
                    self.assertEqual(len(req["corners"]["units"]), 1)
                    self.assertNotIn("require_pdk_match", req["options"])
                    self.assertNotIn("pdk_expect", req["models"])

    def test_probe_measures_both_directions(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            timing.write(out, "probe", {"test": geo.EXPANDED.read_text()}, probe=True)
            probe = json.loads((out / "probe.request.json").read_text())
            self.assertEqual(len(probe["corners"]["units"]), 1)
            body = (out / probe["netlist"]).read_text()
            self.assertIn("X_test_rise_50 apa ana clk", body)
            self.assertIn("X_test_fall_50 ana apa clk", body)
            measurements = {m["name"]: m["spice"] for m in probe["measurements"]}
            self.assertIn("fall=1 td=40n", measurements["test_fall_50_td"])

    def test_stitched_dut_replaces_all_fingers_and_keeps_output(self):
        text = geo.EXPANDED.read_text()
        result = bench.with_core(text, (CORE / "core.devonly.spice").read_text())
        self.assertNotIn("_F1 ", result)
        self.assertEqual(result.count("XMIAP "), 1)
        self.assertEqual(result.count("XMB "), 1)
        self.assertEqual(result.count("XMT$"), 4)
        with self.assertRaises(ValueError):
            bench.with_core(geo.GROUPED.read_text(), "")

    def test_mirrored_routes_match_extracted_capacitances(self):
        caps = {}
        for line in (CORE / "core.pex.spice").read_text().splitlines():
            if line.startswith("C"):
                _, a, b, value = line.split()
                caps[frozenset((a, b))] = float(value)
        mirror = {"np": "nn", "nn": "np", "ln": "lp", "lp": "ln", "vinp": "vinn", "vinn": "vinp"}
        for net in mirror:
            self.assertIn(frozenset((net, "vss")), caps)
        for nodes, value in caps.items():
            other = frozenset(mirror.get(n, n) for n in nodes)
            self.assertEqual(value, caps[other])

    def test_switch_fringe_difference_matches_model(self):
        probe = json.loads((CAMPAIGNS / "20270101-mirror/switch.json").read_text())
        m = record.values(probe["corners"][0])
        # 0.2 fF per um divided by ng, Wcv = 10 um - 0.01 um.
        for suffix in ("", "_small"):
            delta = m[f"equal{suffix}_ff"] - m[f"group{suffix}_ff"]
            self.assertAlmostEqual(delta, 3 * 0.2 * 9.99, places=3)
        self.assertEqual(m["strip_on"], m["group_on"])
        self.assertEqual(m["strip_ff"], m["equal_ff"])

    def test_bound_timing_dut_and_devices_match_at_both_edges(self):
        campaign = CORE / "campaigns/20270101-balanced"
        ids = json.loads((campaign / "legs.json").read_text())
        self.assertEqual(ids["graded"], dut.load().netlist_sha256)
        for leg in ("devonly", "pex"):
            netlist = bench.with_core(geo.EXPANDED.read_text(), (CORE / f"core.{leg}.spice").read_text())
            self.assertEqual(ids[leg], hashlib.sha256(netlist.encode()).hexdigest())
        envelope = json.loads((campaign / "core.json").read_text())
        m = record.values(envelope["corners"][0])
        for edge in ("rise", "fall"):
            for od in record.DRIVES:
                delay = m[f"graded_{edge}_{od}_td"]
                self.assertGreater(delay, 0)
                self.assertAlmostEqual(delay, m[f"devonly_{edge}_{od}_td"], delta=1e-13)


class ExtractionGateTest(unittest.TestCase):
    """No simulation leg may come from an extraction that fails its checks."""

    PUBLISHED = ("core.pex.spice", "core.devonly.spice", "extracted_check.json")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.core = Path(tmp.name) / "core"
        self.core.mkdir()
        for name in (*self.PUBLISHED, "comparator_core.pex.spice", "comparator_core.pex.json",
                     "comparator_core.gds"):
            shutil.copy(CORE / name, self.core)
        self.pex = self.core / "comparator_core.pex.spice"
        self.report = self.core / "comparator_core.pex.json"
        self.raw = self.pex.read_text()
        self.out = Path(tmp.name) / "campaign"

    def published(self):
        return {name: (self.core / name).read_text() for name in self.PUBLISHED}

    def stitch(self):
        with contextlib.redirect_stdout(io.StringIO()) as log:
            code = stitch.main(self.core)
        return code, log.getvalue()

    def refuse_bench(self, reason):
        with self.assertRaisesRegex(SystemExit, reason):
            bench.main([str(self.out)], self.core)
        self.assertFalse(self.out.exists())

    def refuse_extraction(self, text, reason):
        self.assertNotEqual(text, self.raw)
        self.pex.write_text(text)
        # Exercise the parser and topology checks even with a matching digest.
        report = json.loads(self.report.read_text())
        report["netlist_sha256"] = hashlib.sha256(self.pex.read_bytes()).hexdigest()
        self.report.write_text(json.dumps(report))
        self.refuse_inputs(reason)

    def refuse_inputs(self, reason):
        before = self.published()
        code, log = self.stitch()
        self.assertEqual(code, 1)
        self.assertRegex(log, reason)
        self.assertEqual(self.published(), before)
        self.refuse_bench(reason)

    def test_committed_extraction_reproduces_the_committed_legs(self):
        before = self.published()
        self.assertEqual(self.stitch()[0], 0)
        self.assertEqual(self.published(), before)
        bench.main([str(self.out), "--probe"], self.core)
        recorded = CORE / "campaigns/20270101-balanced"
        for name in ("core.body.spice", "legs.json"):
            self.assertEqual((self.out / name).read_text(), (recorded / name).read_text())

    def test_device_only_extraction_is_refused(self):
        # klt extract without --parasitics: same devices on bare nets, no R or C.
        lines = [s for s in self.raw.splitlines() if not s.startswith(("R", "C"))]
        self.refuse_extraction(re.sub(r"__t\d+", "", "\n".join(lines)) + "\n",
                               "clk: 16 of 16 device terminals lack")

    def test_changed_finger_is_refused(self):
        self.refuse_extraction(self.raw.replace("W=10U", "W=9U", 1), "unexpected finger: .* w=9u")

    def test_truncated_after_one_coupling_is_refused(self):
        first_coupling = self.raw.index("\nCcc_")
        prefix = self.raw[:self.raw.index("\n", first_coupling + 1) + 1]
        self.refuse_extraction(prefix, "complete .SUBCKT")

    def test_extra_mos_parameter_is_refused(self):
        self.refuse_extraction(self.raw.replace("+ PD=10.5U", "+ PD=10.5U M=2", 1),
                               r"unrecognized extracted line: M\$1 .* M=2")

    def test_report_binds_the_exact_netlist_and_layout(self):
        self.pex.write_text(self.raw.replace("8.067e-18", "8.067e-17", 1))
        self.refuse_inputs("pex.spice differs from the extraction report")
        self.pex.write_text(self.raw)
        (self.core / "comparator_core.gds").write_bytes(b"changed")
        self.refuse_inputs("gds differs from the extraction report")

    def test_missing_or_incomplete_report_is_refused(self):
        self.report.unlink()
        self.refuse_inputs("cannot read extraction inputs")
        for text in ("{", "{}", "null"):
            self.report.write_text(text)
            self.refuse_inputs("cannot read extraction inputs")

    def test_report_counts_must_match_the_network(self):
        for key in ("r_count", "c_count", "cc_count"):
            with self.subTest(key=key):
                report = json.loads((CORE / self.report.name).read_text())
                report["parasitics"][key] += 1
                self.report.write_text(json.dumps(report))
                self.refuse_inputs(key)

    def test_incomplete_star_is_refused(self):
        for pattern, new, reason in (
                (r"^Rnp_t3 .*\n", "", "np: 1 of 8 device terminals lack"),
                (r"^Rnp_t3 np__t3 np ", "Rnp_t3 np__t3 nn ", "unexpected parasitic connection"),
                (r"^(Rnp_t3 np__t3 np) .*", r"\1 0", "unusable parasitic element"),
                (r"^(Cnp np vsubs) .*", r"\1 nan", "unusable parasitic element"),
                (r"^Cnp .*\n", "", "np: 0 substrate capacitors"),
                (r"^Ccc_.*\n", "", "no coupling capacitors"),
                (r"^Ccc_ln_np .*\n", "", "cc_count:"),
                (r"^Rvsubs_dctie .*\n", "", "single vsubs DC tie"),
                (r"^(Rvsubs_dctie vsubs 0) .*", r"\1 100", "single vsubs DC tie"),
                (r"^(Rvsubs_dctie .*\n)", r"\1\1", "single vsubs DC tie"),
                (r"^\.SUBCKT comparator_core clk ", ".SUBCKT comparator_core ", "complete .SUBCKT"),
                (r"^\.ENDS ", ".END\n.ENDS ", "unrecognized extracted line: .END"),
                (r"^(Ccc_ln_np) ln np ", r"\1 ln other ", "unexpected parasitic connection"),
                (r"^(Ccc_ln_np .*\n)", r"\1\1", "repeated coupling: ln np"),
                (r"^(Rnp_t3) np__t3 ", r"\1 np__t99 ", "resistor to no device terminal: np__t99"),
                (r"^(Rnp_t3 .*\n)", r"\1Lnp np 0 1n\n", "unrecognized extracted line")):
            with self.subTest(reason=reason, pattern=pattern):
                self.refuse_extraction(re.sub(pattern, new, self.raw, flags=re.MULTILINE), reason)

    def test_stale_leg_is_refused_until_restitched(self):
        for name in self.PUBLISHED:
            with self.subTest(name=name):
                (self.core / name).write_text((self.core / "core.devonly.spice").read_text() + "* old\n")
                self.refuse_bench(f"stale {name}")
                self.assertEqual(self.stitch()[0], 0)
        (self.core / "core.pex.spice").unlink()
        self.refuse_bench("stale core.pex.spice")


class GeometryRecordTest(unittest.TestCase):
    def test_wrong_state_or_missing_edge_never_passes(self):
        self.assertEqual(record.flip(0.1, 0.9, 1), (1, ""))
        self.assertEqual(record.flip(0.9, 0.1, 1, "fall"), (1, ""))
        for args in ((1, 1, 1), (0, 0, 1), (None, 1, 1), (0, 1, None),
                     (0, 1, -1), (0, 1, math.nan), (1, 1, 1, "fall")):
            delay, why = record.flip(*args)
            self.assertIsNone(delay)
            self.assertTrue(why)
        self.assertIsNone(record.slower(1, None))
        self.assertEqual(record.slower(1, 2), 2)
        self.assertIn("met", record.result(1.5e-9, 1.5e-9))
        self.assertIn("miss", record.result(1.50001e-9, 1.5e-9))
        self.assertEqual(record.result(None, 1.5e-9), "invalid")

    def test_fit_needs_valid_flips_and_positive_slope(self):
        m = {}
        for od, delay in (("1", 1e-9), ("01", 1.1e-9)):
            prefix = f"dut_fall_{od}"
            m.update({prefix + "_first": 1, prefix + "_end": 0, prefix + "_td": delay})
        self.assertAlmostEqual(record.timing(m, "dut", "fall")[1][2], 100 / math.log(10))
        for key, v in (("dut_fall_01_td", 1e-9), ("dut_fall_1_end", 1), ("dut_fall_1_td", None)):
            self.assertIsNone(record.timing({**m, key: v}, "dut", "fall")[1][2])

    @staticmethod
    def core_point(supply, pex_delay=1.4e-9, **changed):
        """One corner of a core envelope: every flip valid unless changed."""
        m = {"vdd_meas": supply, "vdda_meas": supply, "temp_meas": 27}
        for leg in record.CORE_LEGS:
            for edge in ("rise", "fall"):
                for od, extra in (("50", 0), ("1", 0.4e-9), ("01", 0.5e-9)):
                    key = f"{leg}_{edge}_{od}"
                    delay = (pex_delay if leg == "pex" else 1.2e-9) + extra
                    m.update({key + "_first": float(edge == "fall"),
                              key + "_end": float(edge == "rise"), key + "_td": delay})
        m.update(changed)
        return {"corner_id": f"tt/{supply}", "process": "mos_tt", "temperature_c": 27,
                "supply_v": {"vsup": supply, "vsupa": supply}, "status": "pass",
                "measurements": [{"name": k, "value": v} for k, v in m.items()]}

    def test_grid_counts_only_points_with_both_flips(self):
        slow = self.core_point(1.08, pex_delay=1.6e-9)
        wrong = self.core_point(1.2, pex_rise_01_first=1.0, pex_rise_01_td=None)
        wrong["status"] = "error"  # klt's status for one unreached crossing
        absent = self.core_point(1.32)
        absent["measurements"] = [dict(m, value=None) for m in absent["measurements"]]
        lines = record.grid({"corners": [slow, wrong, absent]})
        self.assertIn("| graded | 50 mV | 1.5 ns | 2 | 0 | 1 | tt/27/1.20 | 1.2000 ns |", lines)
        self.assertIn("| pex | 50 mV | 1.5 ns | 1 | 1 | 1 | tt/27/1.08 | 1.6000 ns |", lines)
        # 1.6 + 0.5 ns misses 2.0 ns. The wrong first state leaves no value.
        self.assertIn("| pex | 0.1 mV | 2 ns | 0 | 1 | 2 | tt/27/1.08 | 2.1000 ns |", lines)
        self.assertIn("| pex | τ | 250 ps | 1 | 0 | 2 | tt/27/1.08 | 43.4 ps |", lines)
        self.assertIn("| tt/27/1.20 | pex | rise 0.1 mV: wrong first, no delay |", lines)
        self.assertIn("Flips without a value: 1. Points that did not run: 1.", lines)
        self.assertIn("Did not run: tt/27/1.32.", lines)
        self.assertTrue(any(row.startswith("| tt/27/1.32 | error | error |") for row in lines))
        with self.assertRaisesRegex(ValueError, "unverified vdda_meas"):
            record.grid({"corners": [self.core_point(1.2, vdda_meas=1.08)]})

    def test_two_direction_table_grades_the_slower_flip(self):
        c = self.core_point(1.2)
        c["measurements"] = [dict(m, name=m["name"].replace("pex_", "wide_"))
                             for m in c["measurements"] if m["name"].startswith(("pex_", "v", "t"))]
        c["measurements"] += [{"name": "wide_ids", "value": -80.63e-6},
                              {"name": "wide_fall_50_td", "value": 1.51e-9}]
        rows = record.table({"corners": [c]}, edges=("rise", "fall"))
        self.assertIn("| tt/27/1.20 | wide | rise | 80.63 | 1.4000 | 1.8000 | 1.9000 | 43.4 |", rows)
        self.assertIn("| tt/27/1.20 | wide | slower | 80.63 | 1.5100 (miss) | — | "
                      "1.9000 (met) | 43.4 (met) |", rows)

    def test_rank_errors_list_the_failed_drive_and_state_at_each_point(self):
        e = json.loads((CAMPAIGNS / "20270101-separation/local/rank_nodes.json").read_text())
        lines = record.ranking(e)
        failures = [row for row in lines if " | error | " in row]
        self.assertEqual(len(failures), 12)
        self.assertTrue(all("0.1 mV" in row and "no delay" in row for row in failures))
        self.assertEqual(sum(" | 1 mV" in row for row in failures), 8)
        self.assertIn("| nn | +4.1 | +4.6 | +4.1 | +12.8 |", lines)


class CostTest(unittest.TestCase):
    PORT = REPO / "sim/klt-corner-verification/campaigns/20261229-010234-6a87be4"
    STUDY = REPO / "sim/topology-comparison"

    def test_a_campaign_against_itself_costs_nothing(self):
        port = cost.campaign(self.PORT)
        self.assertEqual(port["dut"]["id"], "comparator-sg13g2-d0e54c9-port")
        lines = cost.latch_tables(port, port)
        charge = next(row for row in lines if row.startswith("| Kickback charge"))
        self.assertIn("| +0.00 to +0.00 | 45 of 45 |", charge)
        slow = next(row for row in lines if row.startswith("| Decision time at 50 mV"))
        self.assertIn("| 1.5 |", slow)
        self.assertIn("| +0.000 to +0.000 | 45 of 45 |", slow)
        # Two points have a floating-input output that never rose: no residue there.
        residue = next(row for row in lines if row.startswith("| Kickback residue"))
        self.assertIn("| 43 of 45 |", residue)
        self.assertTrue(any("ss/-40/1.32 dout_float_small_end" in row for row in lines))
        self.assertTrue(any(row.startswith("| ss/-40/1.32 | ") and "no value" in row
                            for row in lines))

    def test_controls_report_the_polarity_flip_and_the_half_step_repeat(self):
        port = cost.campaign(self.PORT)
        self.assertEqual(port["control"]["fail_main_gates"], 135)
        self.assertEqual(port["control"]["fail_mirrored_gates"], [])
        lines = cost.control_tables(port)
        self.assertTrue(any("135 of 135 decisions fail the gates of the main run and 0 fail "
                            "the mirrored gates. klt failed 45 of 45 points" in row
                            for row in lines))
        slow = next(row for row in lines if row.startswith("| Decision time at 50 mV"))
        self.assertTrue(slow.endswith("| 45 of 45 |"))
        self.assertNotIn("no value", slow)
        flipped = json.loads(json.dumps(port))
        flipped["control"]["fail_mirrored_gates"] = ["tt/27/1.20 od01"]
        self.assertTrue(any("1 fail the mirrored gates (tt/27/1.20 od01)" in row
                            for row in cost.control_tables(flipped)))

    def test_wrong_decision_has_no_decision_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / self.PORT.name
            shutil.copytree(self.PORT, copy, ignore=shutil.ignore_patterns("artifacts"))
            path = copy / "regeneration.envelope.json"
            env = json.loads(path.read_text())
            corner = next(c for c in env["corners"] if c["process"] == "mos_tt"
                          and c["temperature_c"] == 27 and c["supply_v"]["vsup"] == 1.2)
            for m in corner["measurements"]:
                if m["name"] == "dout_od01_end":
                    m["value"] = 0.0
            path.write_text(json.dumps(env))
            wrong = cost.campaign(copy)
        self.assertEqual(wrong["wrong"], ["tt/27/1.20 od01"])
        point = wrong["data"]["regeneration"]["tt/27/1.20"]
        self.assertIsNone(point["td_od01_ns"])
        self.assertIsNone(point["tau_ps"])
        self.assertIsNotNone(point["td_od50_ns"])
        lines = cost.latch_tables(cost.campaign(self.PORT), wrong)
        slow = next(row for row in lines if row.startswith("| Decision time at 0.1 mV"))
        self.assertIn("| 44 of 45 |", slow)
        self.assertIn("Wrong decisions after: tt/27/1.20 od01.", lines)

    def test_unqualified_point_has_no_difference(self):
        port = cost.campaign(self.PORT)
        other = json.loads(json.dumps(port))
        other["data"]["kickback"]["tt/27/1.20"]["qkick_fc"] = None
        other["data"]["kickback"]["ff/125/1.32"]["qkick_fc"] += 1.5
        charge = next(row for row in cost.latch_tables(port, other)
                      if row.startswith("| Kickback charge"))
        self.assertIn("| +0.00 to +1.50 | 44 of 45 |", charge)

    def test_probe_rows_sit_beside_the_campaign_and_name_their_netlist(self):
        port = cost.campaign(self.PORT)
        three = self.STUDY / "campaigns/20270101-three/baseline/kickback.envelope.json"
        lines = cost.probe_tables(port, [three])
        rows = [row for row in lines if row.startswith("| ss/-40/1.08 | ")]
        # The same netlist on the same bench: the probe repeats the campaign's point.
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], rows[1])
        self.assertIn("| 23.49 | 14.63 | 87.67 |", rows[0])
        self.assertEqual(sum(row.startswith("| ") and "/" in row.split("|")[1] for row in lines), 6)
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / "kickback.envelope.json"
            shutil.copy(three, other)
            (Path(tmp) / "kickback.body.spice").write_text("* another deck\n")
            with self.assertRaisesRegex(SystemExit, "another deck"):
                cost.probe_tables(port, [other])

    def test_noise_of_the_recorded_baseline_reproduces_its_record(self):
        lines = cost.noise_tables(self.STUDY / "campaigns/20270101-three/baseline",
                                  self.STUDY / "records/20270101-three.json")
        rows = [row for row in lines if row.startswith(("| tt/", "| ss/", "| ff/"))]
        self.assertEqual(len(rows), 6)
        self.assertIn("| tt/27/1.20 | 0.312 ± 0.014 | ±0.5 | 0.312 ± 0.014 | ±0.5 | +0.000 | +0.0 | "
                      "0 / 0 / 0 / 0 of 400 each |", rows)
        self.assertIn("| tt/27/1.20 | 464 | 464 | 4, True, True | none | 33 of 33 |", rows)
        with self.assertRaises(SystemExit):
            cost.noise_tables(self.STUDY / "campaigns/20270101-three", self.STUDY / "records/20270101-three.json")

    def test_noise_needs_its_record(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            cost.main([str(self.PORT), str(self.PORT), "unused.md", "--noise", str(self.STUDY)])


if __name__ == "__main__":
    unittest.main()
