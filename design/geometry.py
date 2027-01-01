"""Drawn geometry of the ``comparator`` core devices: fingers and junctions.

The PDK symbol emits ``w l ng m`` only. Junction sizes (``as ad ps pd``) have
no schematic home, so this table is the single source of the geometry the
layout will draw, and ``design/netlist.py`` merges it into every core card.

A device is drawn as one merged diffusion strip: ``ng`` fingers of width
``w/ng`` between ``ng + 1`` source/drain columns of width ``SD_W_UM``, each
shared by two neighbours except the two end columns. The node named by
``ENDS`` occupies the end columns and so carries one column more than the
other node; every other node gets the shared (fewer, smaller) junctions.

Perimeter convention (``klt extract --deck sg13cmos5l`` on this strip,
issue #4): every column, shared or not, counts its full perimeter
``2 (w/ng + SD_W_UM)``, a shared one on each of its two fingers; its area
``SD_W_UM w/ng`` is split between them. So a node's perimeter is
``columns x 2 (w/ng + SD_W_UM)`` and its area ``columns x SD_W_UM w/ng``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SD_W_UM = 0.50
Z1_UM = 0.34  # PDK subckt: an ng=1 card with as=0 gets as = w*z1, ps = 2(w+z1)

#: instance -> fingers. The fewest that keep every finger within the
#: model's characterised width (sg13g2_moslv_mod.lib: W = 0.15 .. 10 um):
#: the separation bench (sim/latchgeom/records/) shows the finger count
#: alone costs the latch 0.6 to 1.2 ns, and the shared junctions save
#: only 15 ps, so a 40 uM device is 4 x 10 um and everything else is one
#: finger except the 12 um input pair (2 x 6 um).
FINGERS = {
    "MT": 4, "MSW": 4,
    "M1": 2, "M2": 2,
    "M3": 1, "M4": 1, "M5": 1, "M6": 1,
    "M7": 1, "M8": 1, "M9": 1, "M10": 1,
}

#: instance -> the node ("s" or "d") that sits at the strip ends. The other
#: node is internal: it gets the shared junctions.
ENDS = {
    "MT": "s", "MSW": "s",
    "M1": "d", "M2": "d",
    "M3": "s", "M4": "s", "M5": "s", "M6": "s",
    "M7": "s", "M8": "s", "M9": "s", "M10": "s",
}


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


CARD = re.compile(r"^(X[A-Z]+\d*)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(sg13_lv_[np]mos)\s+"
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
        return self.name.removeprefix("X") in FINGERS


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


def apply(netlist: str, fingers: bool, junctions: bool) -> tuple[str, list[str]]:
    """Rewrite every core card of ``netlist``.

    fingers: use the drawn finger count, else keep ng=1.
    junctions: use the drawn junction sizes, else the ng=1 sizes the PDK
    computes (so that the fingers-only leg keeps the baseline junctions).
    """
    out, used = [], []
    for line in netlist.splitlines():
        c = parse(line)
        if c is None or not c.in_core:
            out.append(line)
            continue
        key = c.name.removeprefix("X")
        used.append(key)
        ng = FINGERS[key] if fingers else 1
        j = strip(FINGERS[key], c.w * 1e6, ENDS[key]) if junctions else ng1_auto(c.w)
        out.append(render(c, ng, j))
    return "\n".join(out) + "\n", used


def drawn(netlist: str) -> str:
    """The graded form: drawn fingers and drawn junctions."""
    return apply(netlist, True, True)[0]


def ng1_values(netlist: str) -> dict[str, Junction]:
    return {c.name.removeprefix("X"): ng1_auto(c.w)
            for line in netlist.splitlines() if (c := parse(line)) and c.in_core}


def drawn_values(netlist: str) -> dict[str, tuple[int, Junction]]:
    return {c.name.removeprefix("X"): (FINGERS[c.name.removeprefix("X")],
                                       strip(FINGERS[c.name.removeprefix("X")], c.w * 1e6,
                                             ENDS[c.name.removeprefix("X")]))
            for line in netlist.splitlines() if (c := parse(line)) and c.in_core}
