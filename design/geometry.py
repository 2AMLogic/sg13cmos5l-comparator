"""Drawn geometry of the ``comparator`` core devices: fingers and junctions.

The PDK symbol emits ``w l ng m`` only. Junction sizes (``as ad ps pd``) have
no schematic home, so this table is the single source of the geometry the
layout will draw, and ``design/netlist.py`` merges it into every core card.

A device is drawn as one merged diffusion strip: ``ng`` fingers of width
``w/ng`` between ``ng + 1`` source/drain columns of width ``SD_W_UM``, each
shared by two neighbours except the two end columns. The node named by
``ENDS`` occupies the end columns and so carries one column more than the
other node; every other node gets the shared (fewer, smaller) junctions.

The extractor splits both area and perimeter of a shared column equally
between adjacent fingers. A card's source is the column to its left, even
when that is the schematic drain. Keep that orientation in the timing DUT.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path

SD_W_UM = 0.50
Z1_UM = 0.34  # PDK subckt: an ng=1 card with as=0 gets as = w*z1, ps = 2(w+z1)

GROUPED = Path(__file__).with_name("comparator.spice")
EXPANDED = GROUPED.with_name("comparator.fingers.spice")

# MT and MSW are copies of the 10 um reference finger, so their count sets
# their width: eight in MT, two in MSW. M3-M6 are two 1.5 um fingers each
# (DR-0009). Compare other counts with one card per physical finger (DR-0005).
FINGERS = {
    "MT": 8, "MSW": 2,
    "M1": 2, "M2": 2,
    "M3": 2, "M4": 2, "M5": 2, "M6": 2,
    "M7": 4, "M8": 4, "M9": 2, "M10": 2,
}

#: instance -> the node ("s" or "d") that sits at the strip ends. The other
#: node is internal: it gets the shared junctions.
ENDS = dict.fromkeys(FINGERS, "s")  # share np/nn, ln/lp, tmid and tail


@dataclass(frozen=True)
class Junction:
    as_: float  # m^2
    ad: float
    ps: float  # m
    pd: float

    def card(self) -> str:
        return (f"as={_area(self.as_)}p ad={_area(self.ad)}p "
                f"ps={_perim(self.ps)}u pd={_perim(self.pd)}u")


def _area(m2: float) -> str:
    """Square metres on a card as pico (1 p m^2 = 1 um^2)."""
    return f"{m2 * 1e12:.6g}"


def _perim(m: float) -> str:
    return f"{m * 1e6:.6g}"


def strip(ng: int, w_um: float, ends: str, sd_w_um: float = SD_W_UM) -> Junction:
    """Junction sizes (m, m^2) of a merged ``ng``-finger strip of total width ``w_um`` (um)."""
    wf = w_um / ng
    col_a = sd_w_um * wf * 1e-12
    col_p = 2 * (wf + sd_w_um) * 1e-6
    n_end, n_int = (ng + 2) // 2, (ng + 1) // 2  # ng+1 columns, ends first
    a_end, p_end = n_end * col_a, n_end * col_p
    a_int, p_int = n_int * col_a, n_int * col_p
    if ends == "s":
        return Junction(a_end, a_int, p_end, p_int)
    return Junction(a_int, a_end, p_int, p_end)


def ng1_auto(w_m: float) -> Junction:
    """What the PDK subckt computes for ``ng=1`` with ``as=0`` (its z1)."""
    return Junction(w_m * Z1_UM * 1e-6, w_m * Z1_UM * 1e-6,
                    2 * (w_m + Z1_UM * 1e-6), 2 * (w_m + Z1_UM * 1e-6))


CARD = re.compile(r"^(X[A-Z]+\d*(?:_F\d+)?)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(sg13_lv_[np]mos)\s+"
                  r"w=(\S+)\s+l=(\S+)\s+ng=(\d+)\s+m=(\d+)(.*)$")


@dataclass
class Card:
    name: str
    d: str
    g: str
    s: str
    b: str
    model: str
    w: float
    l: float
    ng: int
    m: int
    tail: str

    @property
    def in_core(self) -> bool:
        return self.name.removeprefix("X").partition("_F")[0] in FINGERS


def parse(line: str) -> Card | None:
    m = CARD.match(line)
    if not m:
        return None
    tail = " ".join(t for t in m[11].split() if not t.startswith(("as=", "ad=", "ps=", "pd=")))
    return Card(m[1], m[2], m[3], m[4], m[5], m[6], _u(m[7]), _u(m[8]),
                int(m[9]), int(m[10]), (" " + tail) if tail else "")


def _u(s: str) -> float:
    mult = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6}
    s = s.lower()
    for suf, k in mult.items():
        if s.endswith(suf):
            return float(s[: -len(suf)]) * k
    return float(s)


def render(c: Card, ng: int, j: Junction | None) -> str:
    geom = "" if j is None else " " + j.card()
    return (f"{c.name} {c.d} {c.g} {c.s} {c.b} {c.model} "
            f"w={c.w * 1e6:g}u l={c.l * 1e6:g}u ng={ng} m={c.m}{geom}{c.tail}")


def finger_cards(c: Card, ng: int, ends: str) -> list[str]:
    """Emit one ng=1 card per gate, from left to right across the strip."""
    if ng < 1 or ends not in ("s", "d") or c.m != 1:
        raise ValueError(f"unsupported strip for {c.name}")
    width = c.w / ng
    area = SD_W_UM * 1e-6 * width
    perimeter = 2 * (width + SD_W_UM * 1e-6)
    left, right = (c.s, c.d) if ends == "s" else (c.d, c.s)
    cards = []
    for i in range(ng):
        ls = 1 if i == 0 else 0.5
        rs = 1 if i == ng - 1 else 0.5
        j = Junction(area * ls, area * rs, perimeter * ls, perimeter * rs)
        finger = replace(c, name=f"{c.name}_F{i+1}", s=left, d=right, w=width)
        cards.append(render(finger, 1, j))
        left, right = right, left
    return cards


def expand(netlist: str, counts: dict[str, int], ends: dict[str, str]) -> str:
    """Expand a grouped export or a candidate with the same topology."""
    out = []
    used = set()
    for line in netlist.splitlines():
        c = parse(line)
        if c is None or not c.in_core:
            out.append(line)
            continue
        key = c.name.removeprefix("X")
        if key in used or key not in counts:
            raise ValueError(f"expected one grouped card for {key}")
        used.add(key)
        out.extend(finger_cards(c, counts[key], ends[key]))
    if used != set(FINGERS):
        raise ValueError(f"incomplete core: {sorted(used)}")
    return "\n".join(out) + "\n"


def drawn_values(netlist: str) -> dict[str, tuple[int, Junction]]:
    return {c.name.removeprefix("X"): (FINGERS[c.name.removeprefix("X")],
                                       strip(FINGERS[c.name.removeprefix("X")], c.w * 1e6,
                                             ENDS[c.name.removeprefix("X")]))
            for line in netlist.splitlines() if (c := parse(line)) and c.in_core}
