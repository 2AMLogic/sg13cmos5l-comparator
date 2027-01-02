"""Internal noise sources for the transient-noise bench (issue #5).

ngspice generates no device noise in a transient, so the bench adds, for each
transistor named in a noise allocation (``sim/noise/<dut>.json``), a white
current source across its drain and source::

    Vnz_<i>_<dev>_<phase> nz_<i>_<dev>_<phase> 0 dc 0 trnoise({nscale*NA} TS 0 0)
    Bnz_<i>_<dev>_<phase> <drain> <source> I = 'v(nz_..)*sqrt((temper+273.15)/300.15)*<gate>'

The density is ``sqrt(4 k T gamma g)`` A/rtHz with a stated conductance ``g``,
as ``sg13g2-comparator``'s ``sim/harness/internal_noise.py`` at ``d0e54c9``
does it. What differs: every transistor is named, the input pair included, so
an allocation needs no source at the pins; a device has one conductance for
the evaluate phase and one for the reset phase, each gated by the clock; the
values come from ``sim/topology-comparison/calibration/``; and terminals are
resolved through any depth of hierarchy.

Pure functions; no ngspice.
"""

from __future__ import annotations

import math

BOLTZMANN = 1.380649e-23
T_REF_K = 300.15
PHASES = {
    "evaluate": "*v({clk})/v({vdd})",
    "reset": "*(1-v({clk})/v({vdd}))",
}
#: A phase whose stated conductance is below this gets no source: the device
#: is off in that phase.
G_FLOOR_S = 1e-7


class NoiseError(ValueError):
    """The allocation does not fit the DUT netlist."""


def parse_subckts(text: str) -> dict[str, tuple[tuple[str, ...], list[list[str]]]]:
    """Subcircuit name -> (pins, instance cards as token lists), lower case."""
    out: dict[str, tuple[tuple[str, ...], list[list[str]]]] = {}
    name = None
    for raw in text.splitlines():
        tokens = raw.strip().lower().split()
        if not tokens or tokens[0].startswith("*"):
            continue
        if tokens[0] == ".subckt":
            name = tokens[1]
            out[name] = (tuple(t for t in tokens[2:] if "=" not in t), [])
        elif tokens[0].startswith(".ends"):
            name = None
        elif name and tokens[0].startswith("x"):
            out[name][1].append([t for t in tokens if "=" not in t])
    return out


def flatten(text: str, top: str, instance: str, nets: list[str]) -> dict[str, dict]:
    """Every transistor under one instance of ``top``.

    Returns device path (``x1.xm1``, relative to the instance) -> its model and
    the bench-level names of its drain, gate, source and bulk nodes.
    """
    subckts = parse_subckts(text)
    if top not in subckts:
        raise NoiseError(f"no .subckt {top} in the DUT netlist")
    found: dict[str, dict] = {}

    def walk(name: str, prefix: str, netmap: dict[str, str]) -> None:
        pins, cards = subckts[name]
        for card in cards:
            inst, model, local = card[0], card[-1], card[1:-1]
            path = f"{prefix}.{inst}" if prefix else inst
            resolved = [
                netmap[n] if n in netmap else "0" if n == "0"
                else f"{instance.lower()}.{prefix + '.' if prefix else ''}{n}"
                for n in local
            ]
            if model in subckts:
                walk(model, path, dict(zip(subckts[model][0], resolved)))
            elif len(resolved) == 4:
                found[path] = dict(zip(("d", "g", "s", "b"), resolved), model=model)
            else:
                raise NoiseError(f"{path}: {model} is neither a subcircuit nor a 4-terminal device")

    pins = subckts[top][0]
    if len(nets) != len(pins):
        raise NoiseError(f"{instance}: {len(nets)} nets for {len(pins)} pins of {top}")
    walk(top, "", dict(zip(pins, (n.lower() for n in nets))))
    return found


def check_allocation(alloc: dict, devices: dict[str, dict]) -> None:
    """Every transistor of the DUT is listed exactly once, and nothing else."""
    listed = [d["device"] for d in alloc["devices"]]
    twice = sorted({d for d in listed if listed.count(d) > 1})
    missing = sorted(set(devices) - set(listed))
    unknown = sorted(set(listed) - set(devices))
    if twice or missing or unknown:
        raise NoiseError(
            f"allocation does not match the netlist: listed twice {twice}, "
            f"not listed {missing}, not in the netlist {unknown}")
    for d in alloc["devices"]:
        if d["treatment"] not in ("internal", "pin", "omitted"):
            raise NoiseError(f"{d['device']}: treatment must be internal, pin or omitted")
        if d["treatment"] == "internal":
            if not d["gamma"] > 0 or min(d[f"g_{p}_s"] for p in PHASES) < 0:
                raise NoiseError(f"{d['device']}: gamma must be positive, g not negative")


def sources(alloc: dict) -> list[tuple[str, str, float, float]]:
    """(device, phase, g, gamma) for every source the allocation injects."""
    return [
        (d["device"], phase, d[f"g_{phase}_s"], d["gamma"])
        for d in alloc["devices"] if d["treatment"] == "internal"
        for phase in PHASES if d[f"g_{phase}_s"] >= G_FLOOR_S
    ]


def amplitude(g_s: float, gamma: float, ts: float) -> float:
    """trnoise NA at 300.15 K for a density sqrt(4 k T gamma g); S = NA*sqrt(2*TS)."""
    return math.sqrt(4 * BOLTZMANN * T_REF_K * gamma * g_s / (2 * ts))


def tag(instance: str, device: str, phase: str) -> str:
    return f"{instance.lower()}_{device.replace('.', '_')}_{phase[0]}"


def emit(alloc: dict, dut_text: str, instances: dict[str, list[str]],
         clk: str = "clk", vdd: str = "vdd") -> list[str]:
    """Source cards for each DUT instance (name -> the nets of its X card)."""
    lines = ["* ---- internal noise sources (sim/kltsim/noise.py) ----"]
    ts = float(alloc["ts_s"])
    for inst, nets in instances.items():
        devices = flatten(dut_text, "comparator_dut", inst, nets)
        check_allocation(alloc, devices)
        for device, phase, g_s, gamma in sources(alloc):
            node = devices[device]
            t = tag(inst, device, phase)
            gate = PHASES[phase].format(clk=clk, vdd=vdd)
            na = amplitude(g_s, gamma, ts)
            lines.append(f"Vnz_{t} nz_{t} 0 dc 0 trnoise({{nscale*{na:.6e}}} {ts:g} 0 0)")
            lines.append(
                f"Bnz_{t} {node['d']} {node['s']} I = "
                f"'v(nz_{t})*sqrt((temper+273.15)/{T_REF_K}){gate}'")
    return lines
