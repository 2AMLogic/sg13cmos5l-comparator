"""The ported latch netlist against the pinned source. No PDK needed."""

import json
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))

from design import geometry as geo  # noqa: E402
from harness import dut  # noqa: E402
from kltsim import build, compare  # noqa: E402

PORTED = REPO / "design" / "comparator.spice"
SOURCE = REPO / "design" / "reference" / "sg13g2-comparator-d0e54c9.spice"


GEOMETRY = ("mm_ok=", "as=", "ad=", "ps=", "pd=")


def cards(path: Path) -> dict[str, list[str]]:
    """Subcircuit -> header + device cards, without the symbol-added mm_ok,
    the drawn junction sizes and the finger count (issue #4: the twelve core
    cards now carry drawn geometry; test_core_geometry_matches_plan checks it)."""
    out: dict[str, list[str]] = {}
    name = None
    for raw in path.read_text().splitlines():
        line = " ".join(t for t in raw.split() if not t.startswith(GEOMETRY))
        line = re.sub(r"\bng=\d+", "ng=1", line)
        if line.lower().startswith(".subckt"):
            name = line.split()[1]
            out[name] = [line]
        elif line.lower().startswith(".ends"):
            name = None
        elif name and line and not line.startswith("*"):
            out[name].append(line)
    return out


class LatchPortTest(unittest.TestCase):
    def test_device_cards_match_source(self):
        ported, source = cards(PORTED), cards(SOURCE)
        self.assertEqual(sorted(source), [
            "comparator", "comparator_dut", "comparator_dut_analog",
            "comparator_dut_latch",
        ])
        self.assertEqual(ported, source)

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
        """Finger counts and summed junction sizes of layout/core's extraction."""
        report = json.loads((REPO / "layout/core/extracted_check.json").read_text())
        self.assertEqual(report["mismatches"], [])
        self.assertEqual(sum(d["fingers"] for d in report["devices"].values()), 20)

    def test_schematics_use_only_cmos5l_device_symbols(self):
        symbols = set()
        for path in (REPO / "design").glob("*.sch"):
            symbols |= set(re.findall(r"^C \{([^}]*)\}", path.read_text(), re.M))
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
                 "dout_1k_end": 0.9, "dout_float_small_end": 0.9,
                 "dout_float_big_end": 0.9}
        data = {"valid": valid.copy(),
                "small": dict(valid, dout_float_small_end=0.89),
                "big": dict(valid, dout_float_big_end=None),
                "charge": dict(valid, dout_1k_end=0.0)}
        compare.gate_kickback(data)
        self.assertEqual(data["valid"], valid)
        for point in ("small", "big"):
            self.assertIsNone(data[point]["kick_sigdep_uv"])
            self.assertEqual(data[point]["qkick_fc"], 25.0)
        self.assertIsNone(data["charge"]["qkick_fc"])
        self.assertEqual(data["charge"]["kick_sigdep_uv"], 30.0)

    def test_recorded_kickback_residue_excludes_failed_decisions(self):
        campaign = compare.VERIF / "campaigns" / "20261229-010234-6a87be4"
        envelope = json.loads((campaign / "kickback.envelope.json").read_text())
        data = compare.values(envelope)
        compare.gate_kickback(data)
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


if __name__ == "__main__":
    unittest.main()
