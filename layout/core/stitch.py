#!/usr/bin/env python3
"""Turn the extracted core into simulation DUT netlists and check it against
the finger-and-junction plan.

    python3 layout/core/stitch.py

Reads ``comparator_core.pex.spice`` and its ``klt extract --parasitics``
JSON report, the layout GDS, the grouped inventory and the simulation DUT. Writes

* ``core.pex.spice``       the extracted core as PDK cards (``sg13_lv_*`` with
                           ``ng=1`` and the extracted ``as/ad/ps/pd``), every
                           star leg R and every C kept, ``vsubs`` mapped to
                           ``vss`` (the p-tap bars tie ``vss`` to the
                           substrate, and the extractor keeps that tie
                           separate from the net);
* ``core.devonly.spice``   the same devices with the ``__t`` terminal legs
                           collapsed onto their nets and no R, no C;
* ``extracted_check.json`` per schematic device: fingers, and the summed
                           extracted as/ad/ps/pd next to the plan's.

Every extracted finger is bound to its schematic device by flavour, gate
net and the drain/source net pair, never by position. The fingers must match
the DUT card by card and the R/C network must be a complete star. Any failure
writes nothing. ``bench.py`` repeats these checks before it builds a deck.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "sim"))

from harness import dut as dut_mod

from design import geometry as geo

MODEL = {"nfet": "sg13_lv_nmos", "pfet": "sg13_lv_pmos"}
MOS = re.compile(r"^M(\$\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(nfet|pfet)\s+L=(\S+)\s+W=(\S+)"
                 r"\s+AS=(\S+)\s+AD=(\S+)\s+PS=(\S+)\s+PD=(\S+)")


class CoreMismatch(ValueError):
    """The extraction is not a wired copy of the timing DUT's core."""


def extraction(core: Path) -> tuple[str, dict]:
    """Read the raw netlist only with the extractor's report for this GDS."""
    try:
        report = json.loads((core / "comparator_core.pex.json").read_bytes())
        gds = (core / "comparator_core.gds").read_bytes()
        raw = (core / "comparator_core.pex.spice").read_bytes()
        if (report["status"], report["deck"], report["top"]) != (
                "extracted", "sg13cmos5l", "comparator_core"):
            raise CoreMismatch("expected a successful sg13cmos5l extraction of comparator_core")
        if report["provenance"]["input"]["content_hash"] != "sha256:" + hashlib.sha256(gds).hexdigest():
            raise CoreMismatch("comparator_core.gds differs from the extraction report")
        if report["netlist_sha256"] != hashlib.sha256(raw).hexdigest():
            raise CoreMismatch("comparator_core.pex.spice differs from the extraction report")
        if not isinstance(report["parasitics"], dict):
            raise CoreMismatch("extraction report lacks parasitics")
        return raw.decode(), report
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError) as error:
        raise CoreMismatch(f"cannot read extraction inputs: {error}") from error


def core_lines(raw: str, nets: set[str]) -> list[str]:
    """Accept one complete flat klt subcircuit, with continuations on MOS cards."""
    lines = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("*"):
            continue
        if line.startswith("+"):
            if not lines or not lines[-1].startswith("M"):
                raise CoreMismatch(f"unexpected continuation: {line}")
            lines[-1] += " " + line[1:].strip()
        else:
            lines.append(line)
    if (len(lines) < 3 or lines[0].split() != [".GLOBAL", "vsubs"] or
            lines[1].split() != [".SUBCKT", "comparator_core", *sorted(nets)] or
            lines[-1].split() != [".ENDS", "comparator_core"]):
        raise CoreMismatch("expected .GLOBAL vsubs and a complete .SUBCKT comparator_core with all pins")
    return lines[2:-1]


def _u(s: str) -> float:
    mult = {"F": 1e-15, "P": 1e-12, "N": 1e-9, "U": 1e-6, "M": 1e-3}
    return float(s[:-1]) * mult[s[-1]]


def net(node: str) -> str:
    return node.split("__")[0]


def schematic_core() -> dict[str, geo.Card]:
    cards = {}
    inside = False
    for line in geo.GROUPED.read_text().splitlines():
        if line.startswith(".subckt comparator "):
            inside = True
        elif inside and line.startswith(".ends"):
            break
        elif inside and (c := geo.parse(line)) and c.in_core:
            cards[c.name.removeprefix("X")] = c
    return cards


def compare_fingers(graded: str, extracted: list[str]) -> list[str]:
    """Compare every terminal and parameter. Only names and order can differ."""
    expected = Counter(line.split(maxsplit=1)[1] for line in graded.splitlines()
                       if (c := geo.parse(line)) and c.in_core)
    actual = Counter(line.split(maxsplit=1)[1] for line in extracted)
    return ([f"missing finger: {s}" for s in (expected - actual).elements()] +
            [f"unexpected finger: {s}" for s in (actual - expected).elements()])


def check_wiring(terminals: list[str], elements: list[str], nets: set[str], parasitics: dict) -> list[str]:
    """Check the raw ``--parasitics`` star network.

    Each device terminal must reach its net through its own resistor. Each
    net needs one capacitor to the substrate, and the overlap couplings must
    join two different core nets. A device-only or partial extraction fails.
    """
    bad = []
    legs: Counter[str] = Counter()
    ground: Counter[str] = Counter()
    coupling: Counter[frozenset[str]] = Counter()
    ties = []
    for line in elements:
        try:
            name, a, b, value = line.split()
            usable = 0 < float(value) < math.inf
        except ValueError:
            usable = False
        if not usable:
            bad.append(f"unusable parasitic element: {line}")
        elif name[0] == "R" and a != b == net(a) and b in nets:
            legs[a] += 1
        elif name[0] == "C" and a in nets and b == "vsubs":
            ground[a] += 1
        elif name[0] == "C" and a != b and {a, b} <= nets:
            coupling[frozenset((a, b))] += 1
        elif (name[0], a, b) == ("R", "vsubs", "0"):
            ties.append((name, float(value)))
        else:
            bad.append(f"unexpected parasitic connection: {line}")
    used = Counter(terminals)
    for n in sorted(nets):
        count = sum(k for t, k in used.items() if net(t) == n)
        loose = sum(k for t, k in used.items() if net(t) == n and (k, legs[t]) != (1, 1))
        if loose:
            bad.append(f"{n}: {loose} of {count} device terminals lack their own series resistor")
        if ground[n] != 1:
            bad.append(f"{n}: {ground[n]} substrate capacitors, expected 1")
    bad += [f"resistor to no device terminal: {t}" for t in sorted(legs.keys() - used.keys())]
    bad += [f"repeated coupling: {' '.join(sorted(p))}" for p, k in coupling.items() if k > 1]
    if not coupling:
        bad.append("no coupling capacitors between core nets")
    # klt counts the DC shunt separately from terminal resistors and
    # separates ground capacitances from overlap couplings.
    for key, counts in (("r_count", legs), ("c_count", ground), ("cc_count", coupling)):
        actual = sum(counts.values())
        if actual != parasitics.get(key):
            bad.append(f"{key}: {actual} in the netlist, extraction reports {parasitics.get(key)}")
    tie = parasitics.get("substrate_dc_tie")
    if (len(ties) != 1 or not isinstance(tie, dict) or tie.get("mode") != "shunt" or
            tie.get("node_scope") != "global" or tie.get("resistance_ohm") != ties[0][1] or
            tie.get("nets") != [{"net": "vsubs", "device": ties[0][0], "scope": "global"}]):
        bad.append("expected the extraction report's single vsubs DC tie to ground")
    return bad


def outputs(dut: dut_mod.Dut, core: Path = HERE) -> dict[str, str]:
    """Stitch the current extraction. Return file contents only if every check passes."""
    raw_pex, extracted = extraction(core)
    cards = schematic_core()
    nets = {n for c in cards.values() for n in (c.d, c.g, c.s, c.b)}
    by_key = {(c.model, c.g, frozenset((c.d, c.s))): name for name, c in cards.items()}
    plan = {name: (geo.FINGERS[name], geo.strip(geo.FINGERS[name], c.w * 1e6, geo.ENDS[name]))
            for name, c in cards.items()}

    devices: list[str] = []
    terminals: list[str] = []
    elements: list[str] = []
    sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    fingers: dict[str, int] = defaultdict(int)
    bad: list[str] = []
    for line in core_lines(raw_pex, nets):
        if line.startswith(("R", "C")):
            elements.append(line)
            continue
        m = MOS.fullmatch(line)
        if not m:
            bad.append(f"unrecognized extracted line: {line}")
            continue
        d, g, s, flavour = net(m[2]), net(m[3]), net(m[4]), m[6]
        name = by_key.get((MODEL[flavour], g, frozenset((d, s))))
        if name is None:
            bad.append(f"extracted device with no schematic twin: {line}")
            continue
        try:
            length, width, as_, ad, ps, pd = (_u(m[i]) for i in range(7, 13))
        except (KeyError, ValueError) as error:
            raise CoreMismatch(f"invalid extracted dimensions: {line}") from error
        # The extracted card's source/drain may be swapped against the
        # schematic's: bind the junction to the schematic's nodes.
        card = cards[name]
        if d == card.d and s == card.s:
            j = (as_, ad, ps, pd)
        else:
            j = (ad, as_, pd, ps)
        for k, v in zip(("as_", "ad", "ps", "pd"), j):
            sums[name][k] += v
        fingers[name] += 1
        terminals.extend(m.group(2, 3, 4, 5))
        devices.append(
            f"X{name}{m[1]} {m[2]} {m[3]} {m[4]} {m[5]} {MODEL[flavour]} "
            f"w={width * 1e6:g}u l={length * 1e6:g}u ng=1 m=1 "
            f"as={as_ * 1e12:.6g}p ad={ad * 1e12:.6g}p ps={ps * 1e6:.6g}u pd={pd * 1e6:.6g}u mm_ok=1")

    check = {}
    devonly = [re.sub(r"__t\d+", "", line) for line in devices]
    bad += compare_fingers(dut.netlist_bytes.decode(), devonly)
    bad += check_wiring(terminals, elements, nets, extracted["parasitics"])
    for name in cards:
        ng, j = plan[name]
        got = sums[name]
        row = {"fingers": fingers[name], "plan_ng": ng}
        for attr in ("as_", "ad", "ps", "pd"):
            row[f"extracted_{attr}"] = got[attr]
            row[f"plan_{attr}"] = getattr(j, attr)
            if abs(got[attr] - getattr(j, attr)) > 2e-3 * max(getattr(j, attr), 1e-12):
                bad.append(f"{name} {attr}: extracted {got[attr]:.4g} vs plan {getattr(j, attr):.4g}")
        if fingers[name] != ng:
            bad.append(f"{name}: extracted {fingers[name]} fingers, plan {ng}")
        check[name] = row
    if bad:
        raise CoreMismatch("\n".join(bad))

    report = {"pex_sha256": extracted["netlist_sha256"],
              "dut_sha256": dut.netlist_sha256,
              "devices": check, "mismatches": bad,
              "parasitic_elements": {k: sum(s.startswith(k) for s in elements) for k in "RC"}}
    head = ["* GENERATED by layout/core/stitch.py from comparator_core.pex.spice; do not edit"]
    wires = [s.replace("vsubs", "vss") for s in elements]
    return {"extracted_check.json": json.dumps(report, indent=1) + "\n",
            "core.pex.spice": "\n".join(head + devices + [""] + wires) + "\n",
            "core.devonly.spice": "\n".join(head + devonly) + "\n"}


def main(core: Path = HERE) -> int:
    try:
        files = outputs(dut_mod.load(), core)
    except CoreMismatch as error:
        for line in str(error).splitlines():
            print("MISMATCH", line)
        print("nothing written")
        return 1
    for name, text in files.items():
        (core / name).write_text(text)
    report = json.loads(files["extracted_check.json"])
    count = report["parasitic_elements"]
    print(f"{sum(d['fingers'] for d in report['devices'].values())} fingers bound to "
          f"{len(report['devices'])} devices; {count['R']} R, {count['C']} C; "
          "0 mismatches against the timing DUT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
