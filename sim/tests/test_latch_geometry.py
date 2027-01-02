"""Guard the bias controls, extraction equivalence and decision grading."""

import contextlib
import copy
import gzip
import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from harness import dut
from kltsim import build, compare
from latchgeom import cost, evidence, offset, record, separate, stepcost, steps, timing
from latchgeom import probe as switch_probe

from design import geometry as geo
from layout.core import bench, stitch

CAMPAIGNS = REPO / "sim/latchgeom/campaigns"
CORE = REPO / "layout/core"
RESIZE = CAMPAIGNS / "20270102-resize"
SIGNED = RESIZE / "kick-ff-signed"


PILOT = RESIZE / "offset-30ns"


class GeometryBenchTest(unittest.TestCase):
    def test_historical_probes_rebuild_from_the_frozen_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            separate.ranking(out)
            switch_probe.main(out)
            for directory, name in (("20270102-grid", "rank_nodes"), ("20270101-mirror", "switch")):
                filename = f"{name}.body.spice"
                self.assertEqual((out / filename).read_bytes(), (CAMPAIGNS / directory / filename).read_bytes())

    def test_mt_is_the_only_difference_in_each_control_pair(self):
        legs = separate.comparisons(steps.REFERENCE.read_text())
        for before, after in (("baseline", "mt"), ("others", "fingers")):
            delta = [(a, b) for a, b in zip(legs[before].splitlines(), legs[after].splitlines())
                     if a != b]
            self.assertEqual(len(delta), 1)
            a, b = delta[0]
            self.assertTrue(a.startswith("XMT "))
            self.assertEqual(a.replace("ng=1 ", "ng=8 "), b)
        for leg in ("minimum", "matched", "mixed"):
            self.assertEqual(timing.mirror(legs[leg], "test"), timing.mirror(legs["old_split"], "test"))
        self.assertEqual(steps.sha256(legs["mixed"]), steps.DR0005_SHA256)

    def test_ratio_legs_change_only_the_mirror_and_switch_fingers(self):
        # "bound" in the probes of DR-0005 is the DR-0005 plan, whatever is bound today.
        legs = separate.ratios(steps.REFERENCE.read_text())
        self.assertEqual(steps.sha256(legs["bound"]), steps.DR0005_SHA256)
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
        legs = separate.ratios(steps.REFERENCE.read_text(), separate.NARROW)
        self.assertEqual(steps.sha256(legs["bound"]), steps.DR0005_SHA256)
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
        self.assertEqual(result.count("XMT$"), geo.FINGERS["MT"])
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
        # The DR-0005 core keeps its record. Its extraction is no longer in layout/core.
        old = json.loads((CORE / "campaigns/20270101-balanced/legs.json").read_text())
        self.assertEqual(old["graded"], steps.DR0005_SHA256)
        ids = json.loads((RESIZE / "legs.json").read_text())
        self.assertEqual(ids["graded"], dut.load().netlist_sha256)
        for leg in ("devonly", "pex"):
            netlist = bench.with_core(geo.EXPANDED.read_text(), (CORE / f"core.{leg}.spice").read_text())
            self.assertEqual(ids[leg], hashlib.sha256(netlist.encode()).hexdigest())
        for envelope in (json.loads((CORE / "campaigns/20270101-balanced/core.json").read_text()),
                         json.loads((RESIZE / "core.envelope.json").read_text())):
            for corner in envelope["corners"]:
                m = record.values(corner)
                for edge in ("rise", "fall"):
                    for od in record.DRIVES:
                        delay = m[f"graded_{edge}_{od}_td"]
                        self.assertGreater(delay, 0)
                        self.assertAlmostEqual(delay, m[f"devonly_{edge}_{od}_td"], delta=1e-13)


class SizingStepTest(unittest.TestCase):
    """The steps of DR-0009 are fixed netlists, and the last one is the DUT."""

    def test_sequence_starts_at_dr0005_and_ends_at_the_bound_dut(self):
        legs = steps.legs(only=list(steps.ALL))
        self.assertEqual(steps.sha256(legs["dr0005"]), steps.DR0005_SHA256)
        self.assertEqual(legs[steps.BOUND], dut.load().netlist_bytes.decode())
        self.assertEqual(steps.counts(steps.BOUND), geo.FINGERS)
        self.assertEqual(steps.TAKEN[0], "dr0005")
        recorded = json.loads((RESIZE / "steps.legs.json").read_text())
        recorded.update(json.loads((RESIZE / "more.legs.json").read_text()))
        self.assertEqual({leg: steps.sha256(text) for leg, text in legs.items()},
                         {leg: row["sha256"] for leg, row in recorded.items()})

    def test_each_step_taken_changes_one_device_group(self):
        groups = [{"MSW"}, {"MT"}, {"M3", "M4", "M5", "M6"}]
        for (before, after), group in zip(zip(steps.TAKEN, steps.TAKEN[1:]), groups, strict=True):
            a, b = steps.counts(before), steps.counts(after)
            self.assertEqual({k for k in a if a[k] != b[k]}, group)

    def test_only_mirror_and_switch_change_width(self):
        def widths(text):
            total = {}
            for line in text.splitlines():
                card = geo.parse(line)
                if card and card.in_core:
                    key = card.name.removeprefix("X").partition("_F")[0]
                    total[key] = total.get(key, 0) + round(card.w * 1e9)
            return total
        legs = steps.legs(only=list(steps.ALL))
        base = widths(legs["dr0005"])
        for leg, text in legs.items():
            with self.subTest(leg=leg):
                plan, now = steps.counts(leg), widths(text)
                self.assertEqual(now, {**base, "MT": plan["MT"] * 10000, "MSW": plan["MSW"] * 10000})
                for name, count in plan.items():
                    self.assertEqual(sum(s.startswith(f"X{name}_F") for s in text.splitlines()), count)

    def test_recorded_step_decks_reproduce(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            steps.main([tmp])
            steps.main([tmp, "--more"])
            built = sorted(p.name for p in out.glob("*.body.spice"))
            self.assertEqual(built, sorted(
                ["steps.body.spice", "more.body.spice"] +
                [f"{kind}_{leg}.body.spice" for kind in ("kick", "regen") for leg in steps.KICKED]))
            for name in built:
                with self.subTest(deck=name):
                    made = (out / name).read_text()
                    if name.startswith("kick_"):
                        # The recorded decks predate the corrected charge sign.
                        leg = name.removeprefix("kick_").removesuffix(".body.spice")
                        made = build.body_for(f"kick_{leg}", compare.INTO_DUT, False,
                                              steps.binding_for(leg, steps.legs(only=[leg])[leg]))
                    self.assertEqual(made, (RESIZE / name).read_text())
                    request = json.loads((out / name.replace(".body.spice", ".request.json")).read_text())
                    self.assertEqual(request["backend"], "batch")
                    self.assertIs(request["options"]["require_pdk_match"], True)
                    self.assertEqual(len(request["corners"]["units"]), 3)
            for leg in steps.KICKED:
                held = build.embedded_dut(f"kick_{leg}", (out / f"kick_{leg}.body.spice").read_text())
                self.assertEqual(held["sha256"], steps.sha256(steps.legs(only=[leg])[leg]))

    def test_step_bindings_load_as_their_legs(self):
        for leg in steps.TAKEN[1:-1]:
            binding = dut.load(RESIZE / "netlists" / f"step-{leg}.dut.json")
            self.assertEqual(binding.dut_id, f"step-{leg}")
            self.assertEqual(binding.netlist_bytes.decode(), steps.legs(only=[leg])[leg])
            self.assertEqual(binding.params, dut.load().params)


class OffsetBenchTest(unittest.TestCase):
    """Spec row 4 on the sizing steps: staircase, statistic and controls."""

    def test_staircase_has_one_level_per_clock_period(self):
        self.assertEqual(offset.LEVELS, 81)
        self.assertEqual((offset.PERIOD, offset.T_HIGH), (30e-9, 10e-9))
        self.assertIn("pulse(0 1 1e-09 100p 100p 1e-08 3e-08)", offset.circuit())
        probes = {m["name"]: m["spice"] for m in offset.measurements()}
        for i in range(offset.LEVELS):
            for probe in ("d", "db"):
                self.assertIn(f"at={(11 + 30*i)*1e-9:.6e}", probes[f"{probe}_{i}"])
        self.assertLessEqual(offset.STEP_V, 3e-3)
        self.assertAlmostEqual(offset.SERIES_V / offset.STEP_V, 1)
        card = offset.staircase().split("pwl(")[1].rstrip(")").split()
        times, volts = [float(x) for x in card[0::2]], [float(x) for x in card[1::2]]
        self.assertEqual(times, sorted(times))
        self.assertAlmostEqual(volts[0], -offset.SPAN_V)
        self.assertAlmostEqual(volts[-1], offset.SPAN_V)
        # Every level changes while the clock is low, 1 ns before the next rising edge.
        for t in times[1:]:
            phase = (t - offset.T_EDGE) % offset.PERIOD
            self.assertGreater(phase, offset.T_HIGH + 0.2e-9)

    def test_recorded_offset_decks_reproduce_and_controls_differ_as_stated(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            offset.main(["build", tmp])
            for leg in steps.TAKEN:
                with self.subTest(leg=leg):
                    for suffix in ("", "_off", "_ser"):
                        name = f"offset_{leg}{suffix}"
                        self.assertEqual((out / f"{name}.body.spice").read_text(),
                                         (PILOT / f"{name}.body.spice").read_text())
                    main, off, ser = (json.loads((out / f"offset_{leg}{x}.request.json").read_text())
                                      for x in ("", "_off", "_ser"))
                    text = steps.legs(only=[leg])[leg]
                    on_deck = (out / f"offset_{leg}.body.spice").read_text()
                    off_deck = (out / f"offset_{leg}_off.body.spice").read_text()
                    self.assertIn(text, on_deck)
                    self.assertNotIn("mm_ok=0", on_deck)
                    self.assertNotIn("mm_ok=1", off_deck)
                    self.assertEqual(off_deck.replace("mm_ok=0", "mm_ok=1").splitlines()[2:],
                                     on_deck.splitlines()[2:])
                    for req in (main, off, ser):
                        self.assertEqual(req["backend"], "batch")
                        self.assertIs(req["options"]["require_pdk_match"], True)
                        self.assertEqual(req["monte_carlo"]["seed"], 20260916)
                        self.assertEqual(req["monte_carlo"]["seed_scope"], "shared")
                        self.assertTrue(all(u["process"].endswith("_mismatch")
                                            for u in req["corners"]["units"]))
                    self.assertEqual((main["monte_carlo"]["n"], len(main["corners"]["units"])), (200, 3))
                    self.assertEqual(ser["corners"]["units"], [dict(main["corners"]["units"][0],
                                                                    params={"vser": 0.0005})])
                    self.assertNotIn("params", main["corners"]["units"][0])

    def test_interval_needs_one_clean_transition(self):
        good = {}
        for k in range(offset.LEVELS):
            good[f"d_{k}"] = float(k >= 36)
            good[f"db_{k}"] = float(k < 36)
        self.assertEqual(offset.interval(good), (-4.5 * offset.STEP_V, ""))
        for change, why in (({"d_0": 1., "db_0": 0.}, "first level did not decide low"),
                            ({"d_12": 0.5}, "unresolved at level 12"),
                            ({"db_35": None}, "missing reading at level 35"),
                            ({"db_36": 1.}, "unresolved at level 36"),
                            ({"d_38": 0., "db_38": 1.}, "returned low at level 38")):
            self.assertEqual(offset.interval({**good, **change}), (None, why))
        self.assertIsNone(offset.interval({"d_first": 0., "d_last": 1., "v_high": 0.})[0])

    def test_statistic_is_the_worked_example_of_the_spec(self):
        # spec/grading-examples.md, "Offset below staircase resolution", rescaled to this step.
        scale = offset.STEP_V / 3e-3
        split = [-1.5e-3 * scale] * 100 + [1.5e-3 * scale] * 100
        row = offset.statistic(split)
        self.assertAlmostEqual(row["L"] / scale * 1e3, 0.0, places=2)
        self.assertAlmostEqual(row["U"] / scale * 1e3, 10.52, places=2)
        # A mean rounded in binary must not turn identical draws into a spread.
        for value in (1.5e-3, -1.75e-3):
            row = offset.statistic([value] * 200)
            self.assertEqual((row["mu"], row["sigma"]), (value, 0.0))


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
        # The probe and the grid share one deck. The grid of the bound core is the record.
        for name in ("core.body.spice", "legs.json"):
            self.assertEqual((self.out / name).read_text(), (RESIZE / name).read_text())

    def test_device_only_extraction_is_refused(self):
        # klt extract without --parasitics: same devices on bare nets, no R or C.
        lines = [s for s in self.raw.splitlines() if not s.startswith(("R", "C"))]
        self.refuse_extraction(re.sub(r"__t\d+", "", "\n".join(lines)) + "\n",
                               "clk: 14 of 14 device terminals lack")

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
                (r"^Rnp_t3 .*\n", "", "np: 1 of 6 device terminals lack"),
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
        self.assertIn("| graded | 50 mV | 1.5 ns | 2 | 0 | 43 | tt/27/1.20 | 1.2000 ns |", lines)
        self.assertIn("| pex | 50 mV | 1.5 ns | 1 | 1 | 43 | tt/27/1.08 | 1.6000 ns |", lines)
        # 1.6 + 0.5 ns misses 2.0 ns. The wrong first state leaves no value.
        self.assertIn("| pex | 0.1 mV | 2 ns | 0 | 1 | 44 | tt/27/1.08 | 2.1000 ns |", lines)
        self.assertIn("| pex | τ | 250 ps | 1 | 0 | 44 | tt/27/1.08 | 43.4 ps |", lines)
        self.assertIn("| tt/27/1.20 | pex | rise 0.1 mV: wrong first, no delay |", lines)
        self.assertIn("Flips without a value: 1. Points that did not run: 1.", lines)
        self.assertIn("Did not run: tt/27/1.32.", lines)
        self.assertTrue(any(row.startswith("| tt/27/1.32 | error | error |") for row in lines))
        self.assertTrue(any(row.startswith("| ss/-40/1.08 | absent | absent |") for row in lines))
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
        # The port predates request identities, so only its exact envelopes can be replayed.
        source = self.PORT.parent / "20270102-resize-ce71022"
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / source.name
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns("artifacts"))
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
        self.assertIn("| 23.49 | 14.63 | 29 to 55 ns | 87.67 |", rows[0])
        self.assertEqual(sum(row.startswith("| ") and "/" in row.split("|")[1] for row in lines), 6)
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / "kickback.envelope.json"
            shutil.copy(three, other)
            (Path(tmp) / "kickback.body.spice").write_text("* another deck\n")
            with self.assertRaisesRegex(SystemExit, "another deck"):
                cost.probe_tables(port, [other])

    def test_noise_of_the_recorded_baseline_reproduces_its_record(self):
        expected = cost.campaign(self.PORT)["dut"]
        lines = cost.noise_tables(self.STUDY / "campaigns/20270101-three/baseline",
                                  self.STUDY / "records/20270101-three.json", expected)
        rows = [row for row in lines if row.startswith(("| tt/", "| ss/", "| ff/"))]
        self.assertEqual(len(rows), 6)
        self.assertIn("| tt/27/1.20 | 0.312 ± 0.014 | ±0.5 | 0.312 ± 0.014 | ±0.5 | +0.000 | +0.0 | "
                      "0 / 0 / 0 / 0 of 400 each |", rows)
        self.assertIn("| tt/27/1.20 | 464 | 464 | 4, True, True | none | 33 of 33 |", rows)
        with self.assertRaisesRegex(ValueError, "missing results"):
            cost.noise_tables(self.STUDY / "campaigns/20270101-three",
                              self.STUDY / "records/20270101-three.json", expected)

    def test_noise_needs_its_record(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            cost.main([str(self.PORT), str(self.PORT), "unused.md", "--noise", str(self.STUDY)])


class ResizeRecordTest(unittest.TestCase):
    """The recorded resize campaign supports what its record states."""

    VERIF = REPO / "sim/klt-corner-verification/campaigns/20270102-resize-ce71022"
    NOISE_DR0005 = CAMPAIGNS / "20270102-noise"

    def test_every_copy_meets_rows_6_to_8_at_all_45_points(self):
        envelope = json.loads((RESIZE / "core.envelope.json").read_text())
        deck = hashlib.sha256((RESIZE / "core.body.spice").read_bytes()).hexdigest()
        self.assertEqual(envelope["environment"]["netlist_sha256"], deck)
        self.assertEqual(len({record.point(c) for c in envelope["corners"]}), 45)
        slowest = {leg: [0.0, 0.0, 0.0] for leg in record.CORE_LEGS}
        for corner in envelope["corners"]:
            m = record.applied(corner)
            for leg in record.CORE_LEGS:
                values, problems = record.graded(m, leg)
                self.assertEqual(problems, [], (record.point(corner), leg))
                for i, (value, limit) in enumerate(zip(values, (1.5e-9, 2e-9, 250))):
                    self.assertLessEqual(value, limit, (record.point(corner), leg))
                    slowest[leg][i] = max(slowest[leg][i], value)
        self.assertEqual([round(slowest["pex"][0] * 1e9, 4), round(slowest["pex"][1] * 1e9, 4),
                          round(slowest["pex"][2], 1)], [0.7196, 1.7472, 218.1])
        self.assertEqual(slowest["graded"], slowest["devonly"])

    def test_short_clock_draws_cannot_be_graded(self):
        for leg, count in zip(steps.TAKEN, (14, 2, 0, 0)):
            late = offset.late_crossings(RESIZE, leg)
            self.assertEqual(len(late.get("ss/-40/1.08", [])), count)
            with self.assertRaisesRegex(ValueError, "deck differs"):
                offset.reduce_leg(RESIZE, leg)

    def test_corrected_offset_pilot_has_controls_but_no_row_4_bounds(self):
        for leg in steps.TAKEN:
            result = offset.reduce_leg(PILOT, leg, pilot=True)
            self.assertEqual(len(result["points"]), 3)
            for point, row in result["points"].items():
                self.assertEqual(row["draws"], offset.PILOT_COUNTS[0])
                self.assertNotIn("L", row)
                self.assertNotIn("U", row)
                if row["failed"]:
                    self.assertNotIn("sigma", row)
                    self.assertFalse(row["controls_ok"])
                else:
                    self.assertGreater(row["sigma"], 0)
                    self.assertEqual(row["equal_vth_pairs"], 0)
                self.assertEqual(result["off"][point]["distinct"], 1)
            self.assertEqual(result["series"]["distinct_shifts"], [-500])

    def test_missing_probes_and_duplicate_indices_are_rejected(self):
        for path in (RESIZE / "offset_dr0005_off.envelope.json",
                     RESIZE / "noise-sw2/noise_zero.envelope.json"):
            for name in ("temp_meas", "vdd_meas"):
                env = json.loads(path.read_bytes())
                readings = env["corners"][0]["measurements"]
                next(m for m in readings if m["name"] == name)["value"] = None
                with self.assertRaisesRegex(ValueError, name):
                    evidence.samples(env)
            env = json.loads(path.read_bytes())
            env["corners"][1]["monte_carlo"]["sample_index"] = 0
            with self.assertRaisesRegex(ValueError, "duplicate sample index"):
                evidence.samples(env)

    def test_both_rails_must_carry_the_supply_a_point_is_named_after(self):
        text = steps.legs(only=["sw2"])
        source = RESIZE / "regen_sw2.envelope.json"
        good = json.loads(source.read_bytes())
        stepcost.kick_values(source, "sw2", text)

        def reading(corner, name, value):
            next(m for m in corner["measurements"] if m["name"] == name)["value"] = value

        def other_rail(corner):  # a real run of this deck at vsup=1.08, vsupa=1.20
            corner["supply_v"]["vsupa"] = 1.2
            reading(corner, "vdda_meas", 1.2)

        def no_rail(corner):
            corner["measurements"] = [m for m in corner["measurements"] if m["name"] != "vdda_meas"]

        changes = {"other rail": other_rail, "no reading": no_rail,
                   "request only": lambda c: c["supply_v"].update(vsupa=1.2),
                   "unstated rail": lambda c: c["supply_v"].pop("vsupa"),
                   **{f"{name} {value}": lambda c, n=name, v=value: reading(c, n, v)
                      for name in ("vdd_meas", "vdda_meas", "temp_meas")
                      for value in (None, math.nan, 1.2)}}
        index = next(i for i, c in enumerate(good["corners"]) if compare.key(c) == "ss/-40/1.08")
        for what, change in changes.items():
            with self.subTest(what), tempfile.TemporaryDirectory() as tmp:
                env = copy.deepcopy(good)
                change(env["corners"][index])
                shutil.copy(RESIZE / "regen_sw2.body.spice", tmp)
                path = Path(tmp) / source.name
                path.write_text(json.dumps(env))
                with self.assertRaisesRegex(SystemExit, "ss/-40/1.08: corner not applied"):
                    stepcost.kick_values(path, "sw2", text)
        # The 45-point path shares the check.
        grid = json.loads((self.VERIF / "regeneration.envelope.json").read_bytes())
        compare.check_applied("regeneration", grid)
        other_rail(next(c for c in grid["corners"] if compare.key(c) == "ss/-40/1.08"))
        with self.assertRaisesRegex(SystemExit, "corner not applied"):
            compare.check_applied("regeneration", grid)
        with self.assertRaisesRegex(SystemExit, "repeated point"):
            compare.check_applied("regen_sw2", {"corners": good["corners"][:1] * 2}, [])
        # So does the timing record, which reads instance A on the same rail.
        core = json.loads((RESIZE / "core.envelope.json").read_bytes())
        corner = next(c for c in core["corners"] if record.point(c) == "ss/-40/1.08")
        record.applied(corner)
        other_rail(corner)
        with self.assertRaisesRegex(ValueError, "ss/-40/1.08: requested"):
            record.applied(corner)

    def test_a_bias_override_never_enters_a_fixed_condition_table(self):
        # klt applies corner parameters after the deck, so the deck hash and both
        # rails stay as recorded while the reference current doubles.
        def override(corner, params):
            corner["params"] = params

        def at(env):
            return next(c for c in env["corners"] if compare.key(c) == "ss/-40/1.08")

        text = steps.legs(only=["sw2"])
        for params in ({"dut_ib": 4e-5}, {"dut_vcm": 0.7}):
            for name in ("regen_sw2", "kick_sw2"):
                with self.subTest(name, params=params), tempfile.TemporaryDirectory() as tmp:
                    env = json.loads((RESIZE / f"{name}.envelope.json").read_bytes())
                    override(at(env), params)
                    shutil.copy(RESIZE / f"{name}.body.spice", tmp)
                    path = Path(tmp) / f"{name}.envelope.json"
                    path.write_text(json.dumps(env))
                    with self.assertRaisesRegex(SystemExit, "overrides parameters"):
                        stepcost.kick_values(path, "sw2", text)
                    if name == "kick_sw2":
                        with self.assertRaisesRegex(SystemExit, "overrides parameters"):
                            cost.probe_tables({}, [path])
            with self.subTest("timing", params=params), tempfile.TemporaryDirectory() as tmp:
                for name in ("steps", "more"):
                    env = json.loads((RESIZE / f"{name}.envelope.json").read_bytes())
                    override(at(env), params)
                    shutil.copy(RESIZE / f"{name}.body.spice", tmp)
                    (Path(tmp) / f"{name}.envelope.json").write_text(json.dumps(env))
                with self.assertRaisesRegex(ValueError, "overrides parameters"):
                    stepcost.timing_table(Path(tmp), steps.legs(only=list(steps.ALL)))
            core = json.loads((RESIZE / "core.envelope.json").read_bytes())
            override(at(core), params)
            for report in (record.grid, lambda e: record.table(e, core=True)):
                with self.assertRaisesRegex(ValueError, "overrides parameters"):
                    report(core)
            rank = json.loads((CAMPAIGNS / "20270102-grid/rank_nodes.envelope.json").read_bytes())
            record.ranking(rank)
            override(rank["corners"][0], params)
            with self.assertRaisesRegex(ValueError, "adds one capacitor"):
                record.ranking(rank)
        named = {"corner_id": "mos_ss/1.080V/-40C/params:dut_ib=4e-05"}
        self.assertTrue(compare.overrides(named))

    def test_a_deck_at_another_bias_is_refused(self):
        source = RESIZE / "regen_sw2.body.spice"
        good = source.read_text()
        compare.deck_operating_point("regen_sw2", good)
        line = ".param dut_ib=2e-05\n"
        for deck in (good.replace(line, ".param dut_ib=4e-05\n"), good.replace(line, ""),
                     good + ".param dut_ib=4e-05\n", good + ".param DUT_IB=4e-05\n",
                     good + "  .PARAM  Dut_Vcm = 0.7\n",
                     good.replace(line, line + "  + DUT_IB=4e-05\n"),
                     good + ".param other=1\n+ dut_ib = 4e-5\n"):
            with self.assertRaisesRegex(SystemExit, "operating point"):
                compare.deck_operating_point("regen_sw2", deck)
            with tempfile.TemporaryDirectory() as tmp:
                # The envelope matches its deck: only the operating point is wrong.
                env = json.loads((RESIZE / "regen_sw2.envelope.json").read_bytes())
                env["environment"]["netlist_sha256"] = hashlib.sha256(deck.encode()).hexdigest()
                (Path(tmp) / source.name).write_text(deck)
                path = Path(tmp) / "regen_sw2.envelope.json"
                path.write_text(json.dumps(env))
                with self.assertRaisesRegex(SystemExit, "operating point"):
                    stepcost.envelope(path)

    def test_named_process_cannot_load_other_sections(self):
        # klt keeps the bare process name and corner ID for a section bundle.
        for field, value in (("process_sections", ["mos_ff"]),
                             ("process_section_lib_sha256", ["a" * 64])):
            for name in ("core", "regen_sw2", "noise-sw2/noise_zero", "offset_dr0005_off"):
                with self.subTest(field=field, name=name):
                    env = json.loads((RESIZE / f"{name}.envelope.json").read_bytes())
                    corner = next(c for c in env["corners"] if c["process"].startswith("mos_ss"))
                    corner[field] = value
                    if name == "regen_sw2":
                        with self.assertRaisesRegex(SystemExit, "section"):
                            compare.check_applied(name, env, stepcost.CORNERS)
                    else:
                        with self.assertRaisesRegex(ValueError, "section"):
                            (record.grid if name == "core" else evidence.samples)(env)

    def test_power_needs_the_generated_window_and_its_result(self):
        # The deck, measured rails and static current are identical for both windows.
        for source, name, leg in ((RESIZE, "regen_sw2", "sw2"),
                                  (self.VERIF, "regeneration", steps.BOUND)):
            texts = steps.legs(only=[leg])
            request = json.loads((source / f"{name}.request.json").read_bytes())
            changed = copy.deepcopy(request)
            avg = next(m for m in changed["measurements"] if m["name"] == "p_avg")
            avg["spice"] = avg["spice"].replace("from=30n to=60n", "from=40n to=50n")
            wrong = build.request_identity(changed)
            for saved, identity, reason in ((changed, wrong, "request does not match"),
                                            (request, wrong, "request identity"),
                                            (request, None, "request identity")):
                with self.subTest(run=name, reason=reason, identity=identity), tempfile.TemporaryDirectory() as tmp:
                    directory = Path(tmp)
                    if leg == steps.BOUND:
                        shutil.copytree(source, directory, dirs_exist_ok=True,
                                        ignore=shutil.ignore_patterns("artifacts"))
                    else:
                        shutil.copy(source / f"{name}.body.spice", directory)
                    path = directory / f"{name}.envelope.json"
                    env = json.loads((source / path.name).read_bytes())
                    env["environment"]["request_identity"] = identity
                    path.write_text(json.dumps(env))
                    (directory / f"{name}.request.json").write_text(json.dumps(saved))
                    with self.assertRaisesRegex(SystemExit, reason):
                        stepcost.kick_values(path, leg, texts)
                    if leg == steps.BOUND:
                        with self.assertRaisesRegex(SystemExit, reason):
                            cost.campaign(directory)

    def test_timing_and_statistical_samples_cannot_move_in_time(self):
        for source, name, reduce in (
                (RESIZE, "core", lambda out: record.main(
                    [str(out / "report.md"), "--grid", str(out / "core.envelope.json")])),
                (RESIZE, "steps",
                 lambda out: stepcost.timing_table(out, steps.legs(only=list(steps.ALL)))),
                (PILOT, "offset_sw2", lambda out: offset.runs(out, "sw2", pilot=True)),
                (RESIZE / "noise-sw2", "noise", lambda out: stepcost.noise_runs(out, "sw2"))):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                shutil.copy(source / f"{name}.body.spice", out)
                request = json.loads((source / f"{name}.request.json").read_bytes())
                probe = next(m for m in request["measurements"] if " at=" in m["spice"]
                             and not m["name"].endswith("_meas"))
                probe["spice"] = probe["spice"].split(" at=")[0] + " at=2n"
                (out / f"{name}.request.json").write_text(json.dumps(request))
                env, _ = evidence.topology_report.load(source / f"{name}.envelope.json")
                env["environment"]["request_identity"] = build.request_identity(request)
                (out / f"{name}.envelope.json").write_text(json.dumps(env))
                with self.assertRaisesRegex(ValueError, "request identity"):
                    reduce(out)

    @staticmethod
    def rerun(source, name, out, change):
        """A consistent run of a changed deck: same request, and an envelope naming that deck."""
        deck = (source / f"{name}.body.spice").read_text()
        changed = change(deck)
        (out / f"{name}.body.spice").write_text(changed)
        shutil.copy(source / f"{name}.request.json", out)
        suffix = ".envelope.json" if (source / f"{name}.envelope.json").is_file() else ".json"
        env = json.loads((source / f"{name}{suffix}").read_bytes())
        env["environment"]["netlist_sha256"] = hashlib.sha256(changed.encode()).hexdigest()
        path = out / f"{name}{suffix}"
        path.write_text(json.dumps(env))
        return deck != changed, path

    def test_timing_tables_need_the_generated_stimulus(self):
        # None of these changes the request identity or a measured rail.
        changes = {
            "overdrive": (".param dv_tiny=0.1m", ".param dv_tiny=0.5m"),
            "input step": (".param t_flip=20n", ".param t_flip=15n"),
            "clock": ("pulse(0 1 10n 100p 100p 10n 30n)", "pulse(0 1 10n 1p 1p 10n 30n)"),
            "common mode": ("vcm cm 0 dc {dut_vcm}", "vcm cm 0 dc 0.7"),
            "solver": ("reltol=1e-4", "reltol=1e-2"),
        }
        own = {"core": {"bias source": ("I_pex_rise_01 vdd bias_pex_rise_01 dc {dut_ib}",
                                        "I_pex_rise_01 vdd bias_pex_rise_01 dc 40u"),
                        "input connection": ("X_pex_rise_01 apc anc", "X_pex_rise_01 apb anb"),
                        "netlist": ("bias_pex_rise_01 q_pex_rise_01 qb_pex_rise_01 vdd 0 comparator_dut_pex",
                                    "bias_pex_rise_01 q_pex_rise_01 qb_pex_rise_01 vdd 0 comparator_dut_graded"),
                        "source inside a leg": ("\nCclk clk vss ", "\nIextra vdd ibias dc 20u\nCclk clk vss ")}}
        for source, name, flag in ((RESIZE, "core", "--grid"),
                                   (CAMPAIGNS / "20270102-grid", "core", "--grid"),
                                   (CORE / "campaigns/20270101-balanced", "core", "--core"),
                                   (CAMPAIGNS / "20270102-ratio", "ratio", "--ratio"),
                                   (CAMPAIGNS / "20270101-mirror", "comparison", None)):
            def report(path, out, flag=flag):
                table = str(out / "report.md")
                record.main([table, flag, str(path)] if flag else [str(path), table])

            with tempfile.TemporaryDirectory() as tmp:
                _, path = self.rerun(source, name, Path(tmp), lambda deck: deck)
                report(path, Path(tmp))
            for what, (old, new) in {**changes, **own.get(name, {})}.items():
                with (self.subTest(source=source.name, what=what),
                      tempfile.TemporaryDirectory() as tmp):
                    changed, path = self.rerun(source, name, Path(tmp),
                                               lambda deck, old=old, new=new: deck.replace(old, new))
                    self.assertTrue(changed)
                    with self.assertRaisesRegex(ValueError, "generated timing bench"):
                        report(path, Path(tmp))
                    self.assertFalse((Path(tmp) / "report.md").exists())

    def test_wired_core_must_be_the_extracted_one(self):
        # Each edit still simulates and keeps the request identity.
        def wrapper(target):
            return lambda deck: re.sub(r"(\.subckt comparator_dut_pex .*?) comparator_pex\b",
                                       rf"\1 {target}", deck, count=1, flags=re.DOTALL)

        def no_ground_capacitors(deck):
            head, wired = deck.split("\n.subckt comparator_pex ")
            wired, tail = wired.split("\n.ends\n", 1)
            wired, count = re.subn(r"\nC(?!cc_)\S+ \S+ vss .*", "", wired)
            self.assertEqual(count, 12)
            return f"{head}\n.subckt comparator_pex {wired}\n.ends\n{tail}"

        changes = {
            "wrapper calls the unwired core": wrapper("comparator_devonly"),
            "wrapper calls the graded core": wrapper("comparator_graded"),
            "no ground capacitors": no_ground_capacitors,
            "one coupling missing": lambda deck: re.sub(r"^Ccc_ln_np .*\n", "", deck, flags=re.MULTILINE),
            "one resistor value": lambda deck: re.sub(r"^(Rnp_t3 \S+ \S+) .*", r"\1 0.001", deck, flags=re.MULTILINE),
        }
        for source, flag in ((RESIZE, "--grid"), (CAMPAIGNS / "20270102-grid", "--grid"),
                             (CORE / "campaigns/20270101-balanced", "--core"),
                             (CORE / "campaigns/20270101-matched", "--core")):
            with tempfile.TemporaryDirectory() as tmp:
                _, path = self.rerun(source, "core", Path(tmp), lambda deck: deck)
                record.main([str(Path(tmp) / "report.md"), flag, str(path)])
            for what, change in changes.items():
                with (self.subTest(source=source.name, what=what),
                      tempfile.TemporaryDirectory() as tmp):
                    changed, path = self.rerun(source, "core", Path(tmp), change)
                    self.assertTrue(changed)
                    with self.assertRaisesRegex(ValueError, "generated timing bench"):
                        record.main([str(Path(tmp) / "report.md"), flag, str(path)])
                    self.assertFalse((Path(tmp) / "report.md").exists())

    def test_core_labels_must_name_their_own_copy(self):
        params = dut.load().param_lines()
        legs = bench.checked_legs(dut.load())
        record.check_core("core", timing.body_for(legs, params))
        for label in legs:
            for other in set(legs) - {label}:
                with self.subTest(label=label, other=other):
                    deck = timing.body_for({**legs, label: legs[other]}, params)
                    with self.assertRaisesRegex(ValueError, "generated timing bench"):
                        record.check_core("core", deck)

    def test_superseded_cores_are_the_recorded_decks(self):
        recorded = {hashlib.sha256((path / "core.body.spice").read_bytes()).hexdigest()
                    for path in (CORE / "campaigns/20270101-matched", CORE / "campaigns/20270101-balanced",
                                 CAMPAIGNS / "20270102-grid")}
        self.assertEqual(record.SUPERSEDED_CORES, recorded)

    def test_sizing_labels_must_name_their_own_netlist(self):
        texts = steps.legs(only=list(steps.ALL))
        params = dut.load().param_lines()
        stepcost.timing_table(RESIZE, texts)
        for name, group, label in (("more", steps.MORE, steps.BOUND), ("steps", steps.STEPS, "sw2")):
            legs = {leg: texts[leg] for leg in group}
            swapped = timing.body_for({**legs, label: texts["mt6_sw2"]}, params, with_mirror=True)
            for what, change in (("circuit", lambda _, deck=swapped: deck),
                                 ("overdrive", lambda d: d.replace("dv_tiny=0.1m", "dv_tiny=0.5m"))):
                with self.subTest(name, what=what), tempfile.TemporaryDirectory() as tmp:
                    for other in ("steps", "more"):
                        edit = change if other == name else (lambda deck: deck)
                        changed, _ = self.rerun(RESIZE, other, Path(tmp), edit)
                        self.assertEqual(changed, other == name)
                    with self.assertRaisesRegex(ValueError, f"{name}: deck differs"):
                        stepcost.timing_table(Path(tmp), texts)

    def test_residues_over_different_windows_are_never_compared(self):
        after = cost.campaign(self.VERIF)
        self.assertEqual(set(after["windows"].values()), {"29 to 55 ns"})
        source = RESIZE / "kick-ff"
        rows = cost.probe_tables(after, [source / "kickback.envelope.json"])
        rows = [row for row in rows if row.startswith("| ff/125/1.32 |")]
        self.assertIn("| 3.45 | 29 to 55 ns |", rows[0])
        self.assertIn("| 2.89 | 29 to 60 ns |", rows[1])

        def residue(lines):
            return next(row for row in lines if row.startswith("| Kickback residue"))

        self.assertIn(", 29 to 55 ns (µV)", residue(cost.latch_tables(after, after)))
        self.assertIn("| 45 of 45 |", residue(cost.control_tables(after)))
        mixed = copy.deepcopy(after)
        mixed["windows"]["kickback"] = "29 to 60 ns"
        row = residue(cost.latch_tables(after, mixed))
        self.assertIn("before 29 to 55 ns, after 29 to 60 ns", row)
        self.assertTrue(row.endswith("| different windows | 0 of 45 |"))
        row = residue(cost.control_tables(mixed))
        self.assertIn("full step 29 to 60 ns, half step 29 to 55 ns", row)
        self.assertTrue(row.endswith("| different windows | — | 0 of 45 |"))
        # The charge keeps one definition in both requests, so it still compares.
        self.assertIn("| +0.00 to +0.00 | 45 of 45 |",
                      next(r for r in cost.latch_tables(after, mixed) if "Kickback charge" in r))
        # The window comes from the request, so the request must be the run's own.
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("kickback.envelope.json", "kickback.body.spice"):
                shutil.copy(source / name, tmp)
            shutil.copy(self.VERIF / "kickback.request.json", tmp)
            with self.assertRaisesRegex(SystemExit, "request identity"):
                cost.probe_tables(after, [Path(tmp) / "kickback.envelope.json"])

    def test_a_point_that_did_not_run_is_marked_in_both_grid_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            _, path = self.rerun(RESIZE, "core", out, lambda deck: deck)
            env = json.loads(path.read_bytes())
            corner = next(c for c in env["corners"] if record.point(c) == "ss/-40/1.08")
            corner["status"] = "error"
            for m in corner["measurements"]:
                m["value"] = None
            path.write_text(json.dumps(env))
            record.main([str(out / "report.md"), "--grid", str(path)])
            lines = (out / "report.md").read_text().splitlines()
        self.assertEqual(sum(" | 44 | 0 | 1 | " in row for row in lines), 9)
        rows = [row for row in lines if row.startswith("| ss/-40/1.08 |")]
        self.assertEqual(rows, ["| ss/-40/1.08 |" + " error |" * 9,
                                "| ss/-40/1.08 | did not run |" + " — |" * 5])

    def test_core_grade_needs_the_45_specified_points(self):
        good = json.loads((RESIZE / "core.envelope.json").read_bytes())
        index = next(i for i, c in enumerate(good["corners"]) if record.point(c) == "ss/-40/1.08")

        def moved(supply):
            def change(env):  # a real run at another supply: both requests, both readings
                c = env["corners"][index]
                c["supply_v"] = dict.fromkeys(("vsup", "vsupa"), supply)
                for m in c["measurements"]:
                    if m["name"] in ("vdd_meas", "vdda_meas"):
                        m["value"] = supply
            return change

        def warmer(env):
            c = env["corners"][index]
            c["temperature_c"] = -39
            next(m for m in c["measurements"] if m["name"] == "temp_meas")["value"] = -39

        def unread(env):  # a point that never ran still has to be a requested one
            moved(1.1)(env)
            for m in env["corners"][index]["measurements"]:
                m["value"] = None

        rails = lambda env: env["corners"][index]["supply_v"]
        for what, change, error in (
                ("other supply", moved(1.1), "not a grid point"),
                ("rounds to a grid supply", moved(1.084), "requested"),
                ("other temperature", warmer, "not a grid point"),
                ("never ran", unread, "not a grid point"),
                ("no second rail", lambda e: rails(e).pop("vsupa"), "requested"),
                ("second rail differs", lambda e: rails(e).update(vsupa=1.2), "requested"),
                ("repeated", lambda e: e["corners"].append(e["corners"][index]), "repeated")):
            with self.subTest(what):
                env = copy.deepcopy(good)
                change(env)
                with self.assertRaisesRegex(ValueError, error):
                    record.grid(env)
        env = copy.deepcopy(good)
        del env["corners"][index]
        lines = record.grid(env)
        summary = [row for row in lines if " | 44 | 0 | 1 | " in row]
        self.assertEqual(len(summary), 9)
        self.assertIn("Absent from the envelope: ss/-40/1.08.", lines)

    def full_offset_campaign(self, out, draws):
        """A 200-draw campaign made of the pilot's draws: index i repeats draws[i % len]."""
        counts = (offset.N, offset.N_OFF, offset.N_SERIES)
        for suffix, count in zip(("", "_off", "_ser"), counts):
            name = f"offset_{steps.BOUND}{suffix}"
            shutil.copy(PILOT / f"{name}.body.spice", out)
            env = json.loads(gzip.decompress((PILOT / f"{name}.envelope.json.gz").read_bytes()))
            env["environment"]["monte_carlo"]["n"] = count
            series = suffix == "_ser"
            request = offset.request(name, offset.POINTS[:1] if series else offset.POINTS, count, series)
            env["environment"]["request_identity"] = build.request_identity(request)
            rows = []
            for c in env["corners"]:
                if c["monte_carlo"]["sample_index"]:
                    continue
                prefix = c["corner_id"].rpartition("/")[0]
                have = {d["monte_carlo"]["sample_index"]: d for d in env["corners"]
                        if d["corner_id"].startswith(prefix + "/")}
                for i in range(count):
                    d = have[0 if suffix == "_off" else draws[i % len(draws)]]
                    rows.append({**d, "corner_id": f"{prefix}/mc{i}", "monte_carlo": {
                        **d["monte_carlo"], "sample_index": i, "mismatch_seed": 1000 + i}})
            env["corners"] = rows
            (out / f"{name}.envelope.json").write_text(json.dumps(env))

    def test_identical_offset_draws_leave_no_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.full_offset_campaign(Path(tmp), [0])
            result = offset.reduce_leg(Path(tmp), steps.BOUND)
            for point, row in result["points"].items():
                self.assertEqual((row["draws"], row["failed"], row["sigma"]), (200, [], 0.0), point)
                self.assertFalse(row["controls_ok"], point)
                self.assertNotIn("L", row)
                self.assertNotIn("U", row)

    def test_replayed_offset_measurements_fail_even_with_spread_and_unique_seeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.full_offset_campaign(Path(tmp), [0, 1, 2, 3])
            result = offset.reduce_leg(Path(tmp), steps.BOUND)
        row = result["points"]["tt/27/1.20"]
        self.assertGreater(row["sigma"], 0)
        self.assertEqual(row["distinct_vth"], 4)
        self.assertFalse(row["controls_ok"])
        self.assertEqual(set(row["midpoints"]), set(range(1000, 1200)))
        self.assertNotIn("se_sigma", row)
        self.assertNotIn("L", row)
        self.assertNotIn("U", row)
        self.assertIn("repeated threshold pairs", "\n".join(offset.table([result])))
        before = offset.reduce_leg(CAMPAIGNS / "20270102-steps-30ns", "mt8_sw2")
        self.assertTrue(before["points"]["tt/27/1.20"]["controls_ok"])
        lines = offset.comparison([before, result])
        tt = next(line for line in lines if line.startswith(f"| {steps.BOUND} | tt/"))
        self.assertIn("| — | no verdict | no verdict | 4 of 200 |", tt)
        self.assertIn("none: this point has no statistic", tt)

    def test_one_mismatch_seed_cannot_serve_two_draws(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.full_offset_campaign(Path(tmp), [0, 1, 2, 3])
            for path in Path(tmp).glob("*.envelope.json"):
                env = json.loads(path.read_text())
                for c in env["corners"]:
                    if c["monte_carlo"]["sample_index"] == 7:
                        c["monte_carlo"]["mismatch_seed"] = 1000
                path.write_text(json.dumps(env))
            with self.assertRaisesRegex(ValueError, "one mismatch seed serves several draws"):
                offset.reduce_leg(Path(tmp), steps.BOUND)

    def test_noise_controls_need_every_reading(self):
        source = RESIZE / "noise-mt8_sw2_l2"
        stepcost.noise_runs(source, steps.BOUND)
        for run, prefix, index in (("noise_zero", "hit_", 0), ("noise_zero", "res_", 3),
                                   ("noise_zero", "vn0_a", 2), ("noise_activity", "act_", 1)):
            for how in ("absent", None, math.nan):
                with self.subTest(run=run, prefix=prefix, how=how), tempfile.TemporaryDirectory() as tmp:
                    for f in source.iterdir():
                        if f.is_file():
                            shutil.copy(f, tmp)
                    packed = Path(tmp) / f"{run}.envelope.json.gz"
                    path = packed.with_suffix("")
                    env, _ = evidence.topology_report.load(path)
                    packed.unlink(missing_ok=True)
                    corner = next(c for c in env["corners"] if c["process"].startswith("mos_tt")
                                  and c["monte_carlo"]["sample_index"] == index)
                    hit = [m for m in corner["measurements"] if m["name"].startswith(prefix)]
                    self.assertTrue(hit)
                    if how == "absent":
                        corner["measurements"] = [m for m in corner["measurements"] if m not in hit]
                    else:
                        hit[0]["value"] = how
                    path.write_text(json.dumps(env))
                    with self.assertRaisesRegex(ValueError, f"{run} tt/27/1.20 mc{index}: no reading of {prefix}"):
                        stepcost.noise_runs(Path(tmp), steps.BOUND)

    def test_noise_controls_report_one_failed_source(self):
        """A failed zero reading or an idle source shows in both generated tables."""
        source = RESIZE / "noise-mt8_sw2_l2"
        after = cost.campaign(self.VERIF)["dut"]
        before = REPO / "sim/topology-comparison/records/20270101-three.json"
        cases = [("noise_zero", "tt/27/1.20", name, (0,), 1e-6, "| 4, True, False |")
                 for name in ("vn0_a", "vn0_b", "vn1_a")]
        cases += [("noise_activity", "ss/-40/1.08", "act_1", trials, 0.0, "| 71 of 72, silent: 1 |")
                  for trials in ((0, 1, 2, 3), (2,))]
        for run, point, name, trials, value, cell in cases:
            with self.subTest(name=name, trials=trials), tempfile.TemporaryDirectory() as tmp:
                # Only the last leg's run is changed; the other legs stay as recorded.
                for leg in steps.TAKEN:
                    if leg != "dr0005":
                        shutil.copytree(RESIZE / f"noise-{leg}", Path(tmp) / f"noise-{leg}")
                out = Path(tmp) / source.name
                path = out / f"{run}.envelope.json"
                env, _ = evidence.topology_report.load(path)
                path.with_name(path.name + ".gz").unlink(missing_ok=True)
                changed = 0
                for c in env["corners"]:
                    if (evidence.topology_report.point(c).replace("_mismatch/", "/") == point
                            and c["monte_carlo"]["sample_index"] in trials):
                        next(m for m in c["measurements"] if m["name"] == name)["value"] = value
                        changed += 1
                self.assertEqual(changed, len(trials))
                path.write_text(json.dumps(env))
                for prefix, lines in ((f"| `{steps.BOUND}` ", stepcost.noise_table(Path(tmp), self.NOISE_DR0005)),
                                      ("", cost.noise_tables(out, before, after))):
                    rows = [row for row in lines if row.startswith(f"{prefix}| {point} |") and cell in row]
                    self.assertEqual(len(rows), 1, lines)

    def test_reject_swapped_statistical_results_even_with_their_decks(self):
        for noise, runs in ((True, ("noise", "noise_zero", "noise_activity")),
                            (False, ("offset_mt8_sw2_l2", "offset_mt8_sw2_l2_off", "offset_mt8_sw2_l2_ser"))):
            source = RESIZE / "noise-mt8_sw2_l2" if noise else RESIZE
            wrong = RESIZE / "noise-sw2" if noise else RESIZE
            for run in runs:
                with self.subTest(run=run), tempfile.TemporaryDirectory() as tmp:
                    out = Path(tmp)
                    for name in runs:
                        for f in source.glob(name + ".*"):
                            if f.is_file():
                                shutil.copy(f, out)
                    name = run.replace("mt8_sw2_l2", "sw2")
                    for swap_deck in (False, True):
                        for f in wrong.glob(name + ".*"):
                            if ".envelope." in f.name or (swap_deck and f.name.endswith(".body.spice")):
                                shutil.copy(f, out / f.name.replace(name, run, 1))
                        reason = "deck differs" if swap_deck else "another deck"
                        with self.assertRaisesRegex(ValueError, reason):
                            if noise:
                                stepcost.noise_runs(out, steps.BOUND)
                            else:
                                offset.runs(out, steps.BOUND, legacy=True)

    def test_real_kickback_probe_and_legacy_grid_are_gated_separately(self):
        env = json.loads((RESIZE / "kick-ff/kickback.envelope.json").read_bytes())
        self.assertEqual(env["environment"]["netlist_sha256"],
                         hashlib.sha256((RESIZE / "kick-ff/kickback.body.spice").read_bytes()).hexdigest())
        # The first probe has no excursion of vinn, so row 9 has no value.
        data = compare.values(env)
        self.assertIn("ff/125/1.32 row 9: missing kick_1k_vinn_peak_mv", compare.gate_kickback(data))
        self.assertIsNone(data["ff/125/1.32"]["qkick_fc"])
        after = cost.campaign(self.VERIF)
        cost.probe_tables(after, [SIGNED / "kickback.envelope.json"])
        data = compare.values(json.loads((SIGNED / "kickback.envelope.json").read_bytes()))
        ff = data["ff/125/1.32"]
        compare.gate_kickback(data)
        self.assertEqual(ff["qkick_fc"], max(ff["qkick_p_fc"], ff["qkick_n_fc"]))
        self.assertGreater(ff["qkick_fc"], 25)
        self.assertGreater(ff["kick_1k_vinn_peak_mv"], ff["kick_1k_peak_mv"])
        self.assertIsNone(ff["kick_sigdep_uv"])
        archived = compare.values(json.loads((self.VERIF / "kickback.envelope.json").read_bytes()))
        self.assertEqual(len(compare.gate_kickback(archived)), 90)
        self.assertTrue(all(m["qkick_fc"] is None and m["kick_sigdep_uv"] is None
                            for m in archived.values()))

    def test_kickback_cards_belong_to_the_charge_sign_of_their_deck(self):
        """A deck of one sign with the other's request is refused, even with a matching identity."""
        after = cost.campaign(self.VERIF)
        for deck, cards in ((SIGNED, RESIZE / "kick-ff"), (RESIZE / "kick-ff", SIGNED)):
            with self.subTest(deck=deck.name), tempfile.TemporaryDirectory() as tmp:
                shutil.copy(deck / "kickback.body.spice", tmp)
                shutil.copy(cards / "kickback.request.json", tmp)
                env = json.loads((cards / "kickback.envelope.json").read_bytes())
                env["environment"]["netlist_sha256"] = hashlib.sha256(
                    (deck / "kickback.body.spice").read_bytes()).hexdigest()
                path = Path(tmp) / "kickback.envelope.json"
                path.write_text(json.dumps(env))
                with self.assertRaisesRegex(SystemExit, "request does not match"):
                    cost.probe_tables(after, [path])

    def test_charge_calibration_checks_sign_and_peak_on_each_pin(self):
        compare.check_calibration()
        for name, value in (("qp_end_fc", -29.9851), ("qn_end_fc", -29.9851), ("qn_end_fc", None),
                            ("qkick_p_fc", 30.31), ("qkick_n_fc", 29.69)):
            with self.subTest(name=name, value=value), tempfile.TemporaryDirectory() as tmp:
                for f in SIGNED.glob("calibration.*"):
                    shutil.copy(f, tmp)
                path = Path(tmp) / "calibration.envelope.json"
                env = json.loads(path.read_bytes())
                next(m for m in env["corners"][0]["measurements"] if m["name"] == name)["value"] = value
                path.write_text(json.dumps(env))
                with self.assertRaisesRegex(SystemExit, f"{name}=.*expected"):
                    compare.check_calibration(Path(tmp))
        with tempfile.TemporaryDirectory() as tmp:
            for f in SIGNED.glob("calibration.*"):
                shutil.copy(f, tmp)
            deck = Path(tmp) / "calibration.body.spice"
            deck.write_text(deck.read_text().replace("'-i(vkp)'", "'i(vkp)'"))
            path = Path(tmp) / "calibration.envelope.json"
            env = json.loads(path.read_bytes())
            env["environment"]["netlist_sha256"] = hashlib.sha256(deck.read_bytes()).hexdigest()
            path.write_text(json.dumps(env))
            with self.assertRaisesRegex(SystemExit, "current kickback bench"):
                compare.check_calibration(Path(tmp))

    @unittest.skipUnless(shutil.which("ngspice"), "ngspice unavailable")
    def test_known_pulse_reads_positive_out_of_the_dut(self):
        """Simulate the calibration on the current circuit and on the frozen one. No PDK needed."""
        body, request = build.calibration()
        frozen = (REPO / "sim/kltsim/benches" / f"{compare.INTO_DUT}.circuit.spice").read_text()
        current = (REPO / "sim/kltsim/benches/kickback.circuit.spice").read_text()
        self.assertEqual(body.count(current), 1)
        for circuit, sign in ((current, 1), (frozen, -1)):
            with self.subTest(sign=sign), tempfile.TemporaryDirectory() as tmp:
                deck = Path(tmp) / "calibration.spice"
                deck.write_text("\n".join([
                    body.replace(current, circuit), ".tran " + request["analysis"]["args"],
                    *(m["spice"] for m in request["measurements"]), ".end", ""]))
                run = subprocess.run(["ngspice", "-b", str(deck)], cwd=tmp, text=True,
                                     capture_output=True, check=True, timeout=120)
                read = {k: float(v) for k, v in
                        re.findall(r"^(\w+)\s+=\s+([-+.0-9eE]+)", run.stdout, re.MULTILINE)}
                for pin in "pn":
                    self.assertAlmostEqual(read[f"q{pin}_end_fc"], sign * 29.985, delta=0.01)
                    self.assertAlmostEqual(read[f"qkick_{pin}_fc"], 30.0, delta=0.01)

    def test_committed_tables_are_what_the_envelopes_give(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            stepcost.main([str(RESIZE), str(self.VERIF), str(out / "steps.md"),
                           "--noise-dr0005", str(self.NOISE_DR0005)])
            record.main([str(out / "measurements.md"), "--grid", str(RESIZE / "core.envelope.json")])
            cost.main([str(self.VERIF.parent / "20270102-010557-60d3e89"), str(self.VERIF),
                       str(out / "cost.md"), "--noise", str(RESIZE / "noise-mt8_sw2_l2"),
                       "--noise-before", str(REPO / "sim/topology-comparison/records/20270101-three.json")])
            for name in ("steps.md", "measurements.md", "cost.md"):
                self.assertEqual((out / name).read_text(), (RESIZE / name).read_text(), name)


if __name__ == "__main__":
    unittest.main()
