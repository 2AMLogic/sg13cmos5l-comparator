"""The ported latch netlist against the pinned source. No PDK needed."""

import json
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))

from harness import dut  # noqa: E402
from kltsim import build, compare  # noqa: E402

PORTED = REPO / "design" / "comparator.spice"
SOURCE = REPO / "design" / "reference" / "sg13g2-comparator-d0e54c9.spice"


def cards(path: Path) -> dict[str, list[str]]:
    """Subcircuit -> header + device cards, without the symbol-added mm_ok."""
    out: dict[str, list[str]] = {}
    name = None
    for raw in path.read_text().splitlines():
        line = " ".join(t for t in raw.split() if not t.startswith("mm_ok="))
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

    def test_difference_is_traced_only_within_probed_range(self):
        table = {"qkick_fc": {"points_above_tolerance": ["a", "b", "c"]},
                 "tau_ps": {"points_above_tolerance": ["a"]}}
        data = {"kickback": {k: {"qkick_fc": 1.0} for k in "abc"}}
        sib = {"a": {"qkick_fc": 2.0}, "b": {"qkick_fc": 4.0},
               "c": {"qkick_fc": 2.0}}
        probe = [{"point": k, "qkick_fc": q} for k in "ab" for q in (1.0, 3.0)]
        traced, untraced = compare.trace(table, data, sib, probe)
        self.assertEqual([d["point"] for d in traced], ["a"])
        # b: outside the range; c: never probed; tau: no probe explains it
        self.assertEqual(untraced, ["qkick_fc b", "qkick_fc c", "tau_ps a"])


if __name__ == "__main__":
    unittest.main()
