"""The ported latch netlist against the pinned source. No PDK needed."""

import contextlib
import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))
sys.path.insert(0, str(REPO))

from harness import dut
from kltsim import build, compare

from design import geometry as geo
from layout.core import stitch

PORTED = REPO / "design" / "comparator.spice"
SOURCE = REPO / "design" / "reference" / "sg13g2-comparator-d0e54c9.spice"
SOURCE_SHA256 = "b31b936dd78634b224d882e5f43ceb3b43eb34e5c3400336f09213cef8a39b90"


GEOMETRY = ("mm_ok=", "as=", "ad=", "ps=", "pd=")


def cards(path: Path) -> dict[str, list[str]]:
    """Subcircuit -> header + device cards, without the symbol-added mm_ok,
    the drawn junction sizes and the finger count (issue #4: the twelve core
    cards now carry drawn geometry; test_core_geometry_matches_plan checks it)."""
    out: dict[str, list[str]] = {}
    name = None
    for raw in path.read_text().splitlines():
        card = geo.parse(raw)
        core = name == "comparator" and card and card.in_core
        ignored = GEOMETRY if core else ("mm_ok=",)
        line = " ".join(t for t in raw.split() if not t.startswith(ignored))
        if core:
            line = re.sub(r"\bng=\d+", "ng=1", line)
        if line.lower().startswith(".subckt"):
            name = line.split()[1]
            out[name] = [line]
        elif line.lower().startswith(".ends"):
            name = None
        elif name and line and not line.startswith("*"):
            out[name].append(line)
    return out


#: The widths that differ from the pinned source on purpose (DR-0009): card
#: name -> (source, here). Finger counts and junctions are the plan's, checked
#: by test_core_geometry_matches_plan. Everything else is the source's.
RESIZED = {"XMT": ("w=40u", "w=80u"), "XMSW": ("w=40u", "w=20u")}


class LatchPortTest(unittest.TestCase):
    def test_device_cards_match_source(self):
        ported, source = cards(PORTED), cards(SOURCE)
        self.assertEqual(sorted(source), [
            "comparator", "comparator_dut", "comparator_dut_analog",
            "comparator_dut_latch",
        ])
        expected = {name: list(lines) for name, lines in source.items()}
        seen = set()
        for i, line in enumerate(expected["comparator"]):
            name = line.split()[0]
            if name in RESIZED:
                before, after = RESIZED[name]
                self.assertEqual(line.split().count(before), 1)
                expected["comparator"][i] = line.replace(f" {before} ", f" {after} ")
                seen.add(name)
        self.assertEqual(seen, set(RESIZED))
        self.assertEqual(ported, expected)
        self.assertNotEqual(ported, source)

    def test_pinned_source_is_unchanged(self):
        """A resize edits design/, never the reference it is compared with."""
        self.assertEqual(hashlib.sha256(SOURCE.read_bytes()).hexdigest(), SOURCE_SHA256)
        lock = json.dumps(json.loads((REPO / "reuse.lock.json").read_text()))
        self.assertIn(str(SOURCE.relative_to(REPO)), lock)

    def test_core_geometry_matches_plan(self):
        """Every core card carries design/geometry.py's fingers and junctions,
        and the xschem source carries the same finger count (DR-0002)."""
        plan = geo.drawn_values(PORTED.read_text())
        self.assertEqual(sorted(plan), sorted(geo.FINGERS))
        for line in PORTED.read_text().splitlines():
            card = geo.parse(line)
            if card is None or not card.in_core:
                continue
            ng, junction = plan[card.name.removeprefix("X")]
            self.assertEqual(card.ng, ng)
            self.assertEqual(geo.render(card, ng, junction), line)
        sch = (REPO / "design" / "comparator.sch").read_text()
        for name, ng in geo.FINGERS.items():
            self.assertRegex(sch, rf"name={name} model=\S+ w=\S+ l=\S+ ng={ng} m=1 ")

    def test_plan_matches_extracted_core(self):
        """Check actual cards as well as counts. Totals alone missed the timing gap."""
        text = dut.load().netlist_bytes.decode()
        self.assertEqual(text, geo.expand(PORTED.read_text(), geo.FINGERS, geo.ENDS))
        extracted = (REPO / "layout/core/core.devonly.spice").read_text().splitlines()[1:]
        self.assertEqual(stitch.compare_fingers(text, extracted), [])
        # Move area between two fingers while preserving the total.
        changed = extracted.copy()
        changed[0] = changed[0].replace("as=5p", "as=4p")
        changed[2] = changed[2].replace("as=2.5p", "as=3.5p")
        self.assertTrue(stitch.compare_fingers(text, changed))
        report = json.loads((REPO / "layout/core/extracted_check.json").read_text())
        self.assertEqual(report["mismatches"], [])
        self.assertEqual(report["dut_sha256"], dut.load().netlist_sha256)
        self.assertEqual({k: d["fingers"] for k, d in report["devices"].items()}, geo.FINGERS)

    def test_reference_width_and_input_sharing(self):
        exported = PORTED.read_text().splitlines()
        cards = {c.name: c for s in exported if (c := geo.parse(s))}
        ref, mt, msw = cards["XMB"], cards["XMT"], cards["XMSW"]
        self.assertEqual((ref.ng, mt.ng, msw.ng), (1, 8, 2))
        self.assertEqual((mt.w / mt.ng, mt.l), (ref.w, ref.l))
        self.assertEqual(msw.w / msw.ng, ref.w)
        for key in ("M1", "M2"):
            card = cards["X" + key]
            junction = geo.strip(card.ng, card.w * 1e6, geo.ENDS[key])
            self.assertEqual(card.s, "tail")
            self.assertLess(junction.ad, junction.as_)
            self.assertLess(junction.pd, junction.ps)

    def test_schematics_use_only_cmos5l_device_symbols(self):
        symbols = set()
        for path in (REPO / "design").glob("*.sch"):
            symbols |= set(re.findall(r"^C \{([^}]*)\}", path.read_text(), re.MULTILINE))
        pdk = {s for s in symbols if "/" in s and not s.startswith("devices/")}
        self.assertEqual(pdk, {"sg13cmos5l_pr/sg13_lv_nmos.sym",
                               "sg13cmos5l_pr/sg13_lv_pmos.sym"})

    def test_dut_binding_satisfies_contract(self):
        self.assertEqual(dut.load().provenance, "schematic")

    def test_reversed_control_swaps_all_three_instances(self):
        circuit = (REPO / "sim/kltsim/benches/regeneration.circuit.spice").read_text()
        reversed_ = build.reverse_inputs(circuit)
        for tag in "abc":
            self.assertIn(f"X{tag}   an{tag} ap{tag} clk", reversed_)

    def test_kickback_gates_are_independent_and_include_the_threshold(self):
        valid = {"qkick_fc": 25.0, "kick_sigdep_uv": 30.0,
                 "qkick_p_fc": 24.0, "qkick_n_fc": 25.0,
                 "kick_1k_peak_mv": 139.0, "kick_1k_vinn_peak_mv": 142.0,
                 "bd30": 0.00098, "cd30": 0.102, "bd0": 0.001, "bd60": 0.001,
                 "cd0": 0.1, "cd60": 0.10003}
        for branch in ("1k", "float_small", "float_big"):
            for suffix, value in (("pre", 0.1), ("edge", 0.1), ("rise", 45e-9), ("60", 0.9)):
                valid[f"dout_{branch}_{suffix}"] = value
        data = {"valid": valid.copy()}
        self.assertEqual(compare.gate_kickback(data), [])
        self.assertEqual(data["valid"], valid)
        for name, value in (("dout_1k_edge", 0.101), ("dout_1k_rise", 30e-9),
                            ("dout_1k_60", 0.899), ("dout_float_small_pre", 1.0),
                            ("dout_float_big_rise", 45.1e-9), ("dout_float_small_60", None),
                            ("qkick_p_fc", None), ("qkick_n_fc", float("nan")),
                            ("kick_1k_peak_mv", None), ("kick_1k_vinn_peak_mv", None),
                            ("bd30", 0.000931), ("cd30", 0.103), ("bd60", float("nan"))):
            data = {"bad": {**valid, name: value}}
            self.assertEqual(len(compare.gate_kickback(data)), 1)
            self.assertEqual(data["bad"]["qkick_fc"] is None, "1k" in name or "qkick" in name)
            self.assertEqual(data["bad"]["kick_sigdep_uv"] is None,
                             not ("1k" in name or "qkick" in name))

    def test_legacy_diagnostic_screen_excludes_failed_decisions(self):
        campaign = compare.VERIF / "campaigns" / "20261229-010234-6a87be4"
        envelope = json.loads((campaign / "kickback.envelope.json").read_text())
        data = compare.values(envelope)
        compare.screen_outputs(data)
        residue = compare.span(data, "kick_sigdep_uv")
        self.assertEqual(residue["no_value"], ["ss/-40/1.20", "ss/-40/1.32"])
        self.assertGreater(residue["min"], 1.84)
        for bound in (100, 30):
            self.assertEqual(compare.grade(data, "kick_sigdep_uv", bound),
                             "43 valid passes, **2 invalid points**")
        self.assertEqual(compare.span(data, "qkick_fc")["n"], 45)
        self.assertEqual(compare.grade(data, "qkick_fc", 25), "**MISSED at 38/45**")

    def test_probe_range_includes_unforced_but_excludes_failed_charge_gates(self):
        table = {"qkick_fc": {"points_above_tolerance": ["a", "b", "c"]},
                 "tau_ps": {"points_above_tolerance": ["a"]}}
        data = {"kickback": {k: {"qkick_fc": 1.0} for k in "abc"}}
        sib = {"a": {"qkick_fc": 2.0}, "b": {"qkick_fc": 4.0},
               "c": {"qkick_fc": 2.0}}
        probe = [{"point": k, "qkick_fc": q, "tail_ic_v": v, "dout_1k_end": 1.0}
                 for k in "ab" for v, q in ((0.1, 1.0), (0.6, 3.0))]
        probe += [{"point": "a", "qkick_fc": 5.0, "tail_ic_v": None, "dout_1k_end": 1.0},
                  {"point": "b", "qkick_fc": 5.0, "tail_ic_v": 0.7, "dout_1k_end": 0.0}]
        bracketed, unbracketed = compare.bracket_differences(table, data, sib, probe)
        self.assertEqual([d["point"] for d in bracketed], ["a"])
        self.assertEqual(bracketed[0]["probe_max"], 5.0)
        self.assertIsNone(bracketed[0]["max_tail_ic_v"])
        self.assertEqual(unbracketed, ["qkick_fc b", "qkick_fc c", "tau_ps a"])


class CampaignIdentityTest(unittest.TestCase):
    """The record names the DUT in the simulated decks, whatever is bound today."""

    OLD = compare.VERIF / "campaigns" / "20261229-010234-6a87be4"
    OLD_DUT = "c1975a0bd32551c61ac7b7a188366dc3729d7f20a51e52fb7eef817c273b6b4a"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.verif = Path(tmp.name)
        self.campaign = self.verif / "campaigns" / "scratch"
        self.campaign.mkdir(parents=True)
        for path in self.OLD.iterdir():
            if path.is_file() and path.name != "comparison.json":
                shutil.copy(path, self.campaign)

    def rebuild(self, runs=compare.RUNS):
        """Bind the archived numbers to decks of today's DUT. A reporter fixture,
        not a result for that DUT."""
        with contextlib.redirect_stdout(io.StringIO()):
            build.main([str(self.campaign / "fresh")])
        # The archived kickback numbers belong to the circuit before its sign was corrected.
        for run in ("kickback", "kickback_halfstep"):
            (self.campaign / "fresh" / f"{run}.body.spice").write_text(
                build.body_for(run, compare.INTO_DUT, False, dut.load()))
        for run in runs:
            shutil.copy(self.campaign / "fresh" / f"{run}.body.spice", self.campaign)
            # The archived observations still use the original 55 ns kickback cards.
            path = self.campaign / f"{run}.request.json"
            fresh = json.loads((self.campaign / "fresh" / path.name).read_bytes())
            fresh["measurements"] = json.loads(path.read_bytes())["measurements"]
            path.write_text(json.dumps(fresh))
            self.rehash(run)

    def rehash(self, run):
        path = self.campaign / f"{run}.envelope.json"
        envelope = json.loads(path.read_text())
        deck = (self.campaign / f"{run}.body.spice").read_bytes()
        envelope["environment"]["netlist_sha256"] = hashlib.sha256(deck).hexdigest()
        request = json.loads((self.campaign / f"{run}.request.json").read_bytes())
        envelope["environment"]["request_identity"] = build.request_identity(request)
        path.write_text(json.dumps(envelope))

    def report(self, expected_code=0):
        with mock.patch.object(compare, "VERIF", self.verif), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(compare.main([str(self.campaign)]), expected_code)
        return ((self.verif / "records/scratch.md").read_text(),
                json.loads((self.campaign / "comparison.json").read_text()))

    def kickback_sha256(self):
        return hashlib.sha256((self.campaign / "kickback.body.spice").read_bytes()).hexdigest()

    def refuse(self, reason):
        with mock.patch.object(compare, "VERIF", self.verif), \
                self.assertRaisesRegex(SystemExit, reason):
            compare.main([str(self.campaign)])
        self.assertFalse((self.verif / "records").exists())
        self.assertFalse((self.campaign / "comparison.json").exists())

    def test_old_campaign_keeps_its_own_dut_and_grades(self):
        record, result = self.report(expected_code=1)
        self.assertEqual(result["dut_netlist_sha256"], self.OLD_DUT)
        self.assertIn(f"DUT `comparator-sg13g2-d0e54c9-port` netlist sha256 `{self.OLD_DUT}`", record)
        self.assertIn("12 cards for 12 core devices, `ng=1`, no junction geometry", record)
        committed = json.loads((self.OLD / "comparison.json").read_text())
        for row, old in zip(result["grades"], committed["grades"], strict=True):
            if row["measurement"] in compare.KICKBACK_GATES:
                self.assertEqual(row["invalid_points"], compare.POINTS)
            else:
                self.assertEqual(row, old)
        self.assertEqual(result["comparison"], committed["comparison"])
        self.assertIn("Tail probe excluded", record)
        self.assertEqual(result["tail_probe_bracketed_differences"], [])

    def test_unidentified_archived_probe_cannot_clear_fresh_differences(self):
        self.rebuild()
        record, result = self.report(expected_code=1)
        self.assertIsNone(result["tail_probe_deck_sha256"])
        self.assertEqual(result["tail_probe_bracketed_differences"], [])
        self.assertEqual(result["unbracketed_differences"], [
            "qkick_fc ss/-40/1.08", "qkick_fc ss/-40/1.20", "qkick_fc ss/-40/1.32",
            "qkick_fc sf/-40/1.20", "qkick_fc sf/-40/1.32",
        ])
        self.assertIn("Tail probe excluded", record)
        self.assertNotIn("consistent with sensitivity", record)
        self.assertNotIn("sensitive to the starting conditions", record)

    def test_fresh_campaign_reports_the_bound_fingers(self):
        self.rebuild()
        # Synthetic probe spanning the sibling charge at each point.
        deck = self.kickback_sha256()
        sibling = compare.sibling_values(json.loads(compare.REFERENCE.read_text()))
        points = [{"deck_sha256": deck, "point": k, "qkick_fc": m["qkick_fc"] + delta,
                   "dout_1k_end": 1, "tail_ic_v": v}
                  for k, m in sibling.items() for delta, v in ((-1, None), (1, 0.6))]
        (self.campaign / "tail_probe.json").write_text(json.dumps(points))
        record, result = self.report()
        self.assertEqual(result["tail_probe_deck_sha256"], deck)
        self.assertEqual(len(result["tail_probe_bracketed_differences"]), 5)
        self.assertEqual(result["unbracketed_differences"], [])
        bound = dut.load()
        self.assertEqual(result["dut_netlist_sha256"], bound.netlist_sha256)
        self.assertIn(f"DUT `{bound.dut_id}` netlist sha256 `{bound.netlist_sha256}`", record)
        self.assertEqual(sum(geo.FINGERS.values()), 34)
        self.assertIn("34 cards for 12 core devices, `ng=1`, drawn junction geometry", record)
        self.assertNotIn("no junction geometry", record)

    def test_grouped_geometry_is_described(self):
        self.assertEqual(compare.describe_core(PORTED.read_text()),
                         "12 cards for 12 core devices, `ng=2/4/8`, drawn junction geometry")

    def test_deck_that_was_not_simulated_is_refused(self):
        with (self.campaign / "kickback.body.spice").open("a") as f:
            f.write("* edited\n")
        self.refuse("kickback: the envelope ran deck")

    def test_only_the_archived_port_can_lack_request_identities(self):
        path = self.campaign / "regeneration.envelope.json"
        env = json.loads(path.read_bytes())
        self.assertNotIn("request_identity", env["environment"])
        env["environment"]["remote"]["job_id"] = "another-job"
        path.write_text(json.dumps(env))
        self.refuse("request identity")

    def test_rehashed_deck_with_a_changed_bias_source_is_refused(self):
        path = self.campaign / "regeneration.body.spice"
        path.write_text(path.read_text().replace("ibna dc {dut_ib}", "ibna dc 40u"))
        self.rehash("regeneration")
        self.refuse("generated regeneration bench")

    def test_a_second_power_reading_cannot_overwrite_the_first(self):
        self.rebuild()
        path = self.campaign / "regeneration.envelope.json"
        env = json.loads(path.read_bytes())
        env["corners"][0]["measurements"].append({"name": "p_avg_uw", "value": 0})
        path.write_text(json.dumps(env))
        self.refuse("duplicate or unexpected measurement")

    def test_mixed_duts_are_refused(self):
        self.rebuild(["kickback"])
        self.refuse("kickback: different DUT")

    def test_mixed_parameters_are_refused(self):
        path = self.campaign / "kickback.body.spice"
        path.write_text(path.read_text().replace("dut_ib=2e-05", "dut_ib=1e-05"))
        self.rehash("kickback")
        self.refuse("kickback: different DUT or parameters")

    def test_mislabelled_netlist_is_refused(self):
        path = self.campaign / "regeneration.body.spice"
        path.write_text(path.read_text().replace(self.OLD_DUT, dut.load().netlist_sha256))
        self.rehash("regeneration")
        self.refuse("does not contain the DUT netlist it names")

    def test_swapped_run_is_refused(self):
        shutil.copy(self.campaign / "kickback_halfstep.body.spice", self.campaign / "kickback.body.spice")
        self.rehash("kickback")
        self.refuse("kickback: the deck does not name this run")

    def test_identified_probe_reproduces_the_old_record(self):
        path = self.campaign / "tail_probe.json"
        points = json.loads(path.read_text())
        deck = self.kickback_sha256()
        path.write_text(json.dumps([{**p, "deck_sha256": deck} for p in points]))
        record, _ = self.report()
        self.assertIn(f"Tail probe deck: `{deck}`", record)
        committed = (compare.VERIF / "records" / f"{self.OLD.name}.md").read_text()
        def provenance(text):
            return text.partition("| Run |")[2].partition("## Grades")[0]
        self.assertEqual(provenance(record), provenance(committed))
        self.assertIn("45 invalid points", record)

    def test_tail_probe_of_another_deck_is_refused(self):
        path = self.campaign / "tail_probe.json"
        points = json.loads(path.read_text())
        path.write_text(json.dumps([{**p, "deck_sha256": "0" * 64} for p in points]))
        self.refuse("tail_probe.json was measured on a different kickback deck")

    def test_partly_identified_probe_is_refused(self):
        path = self.campaign / "tail_probe.json"
        points = json.loads(path.read_text())
        points[0]["deck_sha256"] = self.kickback_sha256()
        path.write_text(json.dumps(points))
        self.refuse("tail_probe.json contains partly identified readings")


if __name__ == "__main__":
    unittest.main()
