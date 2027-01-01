#!/usr/bin/env python3
"""Turn the extracted core into simulation DUT netlists and check it against
the finger-and-junction plan.

    python3 layout/core/stitch.py

Reads ``comparator_core.pex.spice`` (``klt extract --deck sg13cmos5l
--parasitics``), the grouped inventory and the simulation DUT. Writes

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
net and the drain/source net pair, never by position.
"""

from __future__ import annotations

import hashlib
import json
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

PEX = HERE / "comparator_core.pex.spice"
MODEL = {"nfet": "sg13_lv_nmos", "pfet": "sg13_lv_pmos"}
MOS = re.compile(r"^M(\$\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(nfet|pfet)\s+L=(\S+)\s+W=(\S+)"
                 r"\s+AS=(\S+)\s+AD=(\S+)\s+PS=(\S+)\s+PD=(\S+)")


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


def main() -> int:
    text = PEX.read_text()
    cards = schematic_core()
    by_key = {(c.model, c.g, frozenset((c.d, c.s))): name for name, c in cards.items()}
    plan = {name: (geo.FINGERS[name], geo.strip(geo.FINGERS[name], c.w * 1e6, geo.ENDS[name]))
            for name, c in cards.items()}

    devices: list[str] = []
    rest: list[str] = []
    sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    fingers: dict[str, int] = defaultdict(int)
    unmatched = []
    joined: list[str] = []
    for raw in text.splitlines():
        if raw.startswith("+"):
            joined[-1] += " " + raw[1:].strip()
        else:
            joined.append(raw.rstrip())
    for line in joined:
        line = line.strip()
        if not line:
            continue
        m = MOS.match(line)
        if m:
            d, g, s, flavour = net(m[2]), net(m[3]), net(m[4]), m[6]
            key = (MODEL[flavour], g, frozenset((d, s)))
            name = by_key.get(key)
            if name is None:
                unmatched.append(line)
                continue
            as_, ad, ps, pd = (_u(m[i]) for i in range(9, 13))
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
            devices.append(
                f"X{name}{m[1]} {m[2]} {m[3]} {m[4]} {m[5]} {MODEL[flavour]} "
                f"w={_u(m[8]) * 1e6:g}u l={_u(m[7]) * 1e6:g}u ng=1 m=1 "
                f"as={as_ * 1e12:.6g}p ad={ad * 1e12:.6g}p ps={ps * 1e6:.6g}u pd={pd * 1e6:.6g}u mm_ok=1")
            continue
        if line.startswith("M"):
            raise SystemExit(f"unrecognized extracted device: {line}")
        if line.startswith(("R", "C")):
            rest.append(line.replace("vsubs", "vss"))
    if unmatched:
        raise SystemExit("extracted devices with no schematic twin:\n" + "\n".join(unmatched))

    check = {}
    devonly = [re.sub(r"__t\d+", "", line) for line in devices]
    dut = dut_mod.load()
    bad = compare_fingers(dut.netlist_bytes.decode(), devonly)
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
    (HERE / "extracted_check.json").write_text(json.dumps(
        {"pex_sha256": hashlib.sha256(PEX.read_bytes()).hexdigest(),
         "dut_sha256": dut.netlist_sha256,
         "devices": check, "mismatches": bad,
         "parasitic_elements": {"R": sum(1 for l in rest if l.startswith("R")),
                                "C": sum(1 for l in rest if l.startswith("C"))}}, indent=1) + "\n")

    head = ["* GENERATED by layout/core/stitch.py from comparator_core.pex.spice; do not edit"]
    (HERE / "core.pex.spice").write_text("\n".join(head + devices + [""] + rest) + "\n")
    (HERE / "core.devonly.spice").write_text("\n".join(head + devonly) + "\n")
    for line in ("\n".join(bad)).splitlines():
        print("MISMATCH", line)
    print(f"{len(devices)} fingers bound to {len(cards)} devices; "
          f"{sum(1 for l in rest if l.startswith('R'))} R, {sum(1 for l in rest if l.startswith('C'))} C; "
          f"{len(bad)} mismatches against design/geometry.py")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
