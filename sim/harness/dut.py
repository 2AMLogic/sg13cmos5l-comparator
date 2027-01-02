"""The device-under-test binding (``sim/dut.json``).

Ported from ``2AMLogic/sg13g2-comparator`` ``sim/harness/dut.py`` at
``d0e54c9``. The DUT is bound once; benches take its netlist and operating
point from here and hold no comparator netlist of their own. The contract
(three testbench-facing subcircuits and their exact pin order) is documented
in ``sim/dut/README.md`` and asserted textually at load time.

Today the callers are ``design/netlist.py`` and ``sim/kltsim/build.py``; the
``harness.cli`` runner does not include a DUT.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SIM_DIR = REPO_ROOT / "sim"
DUT_CONFIG = SIM_DIR / "dut.json"

#: ``provenance`` values a DUT binding may declare, and what each means for
#: the records produced against it.
PROVENANCE_KINDS = {
    "placeholder": (
        "a harness-exercising stub, NOT a design candidate; records made "
        "against it substantiate that the plumbing runs, never a spec row"
    ),
    "schematic": "the ratified schematic netlist from design/",
    "extracted": "a post-layout extracted netlist from layout/",
}

#: Subcircuits every DUT netlist must define, and the pin order each takes.
#: A missing or reordered pin list would otherwise be a silent miswire.
REQUIRED_SUBCKTS: dict[str, tuple[str, ...]] = {
    # Full comparator: clocked, digital outputs held between decisions.
    "comparator_dut": (
        "vinp", "vinn", "clk", "ibias", "dout", "doutb", "vdd", "vss",
    ),
    # Loop-broken DC-resolvable sub-model, for small-signal benches.
    "comparator_dut_analog": (
        "vinp", "vinn", "ibias", "aop", "aon", "vdd", "vss",
    ),
    # The decision stage on its own.
    "comparator_dut_latch": (
        "inp", "inn", "clk", "dout", "doutb", "vdd", "vss",
    ),
}


class DutError(RuntimeError):
    """Raised when sim/dut.json or the netlist it names is unusable."""


@dataclass(frozen=True)
class Dut:
    """The bound device under test."""

    netlist: Path
    dut_id: str
    provenance: str
    description: str
    params: dict[str, float] = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    # Issue #179: captured once by load(); never re-read from the live file.
    netlist_bytes: bytes = field(default=b"", repr=False)
    netlist_sha256: str = ""
    config_sha256: str = ""

    @property
    def is_placeholder(self) -> bool:
        return self.provenance == "placeholder"

    def param_lines(self) -> list[str]:
        """``.param`` lines every testbench fragment may rely on."""
        return [f".param {key}={value!r}" for key, value in sorted(self.params.items())]

    def provenance_record(self) -> dict:
        return {
            "dut_id": self.dut_id,
            "dut_provenance": self.provenance,
            "dut_netlist": str(self.netlist.relative_to(REPO_ROOT)),
            "dut_netlist_sha256": self.netlist_sha256,
            "dut_config_sha256": self.config_sha256,
            "dut_params": dict(sorted(self.params.items())),
        }


def _declared_subckts(text: str) -> dict[str, tuple[str, ...]]:
    found: dict[str, tuple[str, ...]] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line.lower().startswith(".subckt"):
            continue
        tokens = line.split()
        if len(tokens) < 2:
            continue
        # Drop trailing `name=value` default-parameter tokens; they are not pins.
        pins = tuple(t.lower() for t in tokens[2:] if "=" not in t)
        found[tokens[1].lower()] = pins
    return found


def load(path: str | Path | None = None) -> Dut:
    """Load ``sim/dut.json`` and validate the netlist it binds.

    A binding that is not the bound design (a candidate under
    ``sim/candidates/``) may carry ``"contract": ["comparator_dut"]`` to say
    that it defines only those contract subcircuits. ``sim/dut.json`` itself
    must define all of them.
    """
    config_path = Path(path) if path is not None else DUT_CONFIG
    if not config_path.is_file():
        raise DutError(f"no DUT binding at {config_path}; see sim/dut/README.md")
    cfg = config_path.read_bytes()
    try:
        config = json.loads(cfg)
    except json.JSONDecodeError as exc:
        raise DutError(f"{config_path} is not valid JSON: {exc}") from exc

    for key in ("netlist", "id", "provenance"):
        if key not in config:
            raise DutError(f"{config_path}: missing required key {key!r}")

    provenance = str(config["provenance"])
    if provenance not in PROVENANCE_KINDS:
        raise DutError(
            f"{config_path}: provenance {provenance!r} is not one of "
            f"{', '.join(sorted(PROVENANCE_KINDS))}"
        )

    netlist = (SIM_DIR / config["netlist"]).resolve()
    if not netlist.is_file():
        raise DutError(f"{config_path}: netlist {netlist} does not exist")

    data = netlist.read_bytes()
    text = data.decode()
    declared = _declared_subckts(text)
    contract = config.get("contract")
    if contract is None or config_path.resolve() == DUT_CONFIG.resolve():
        required = REQUIRED_SUBCKTS
    else:
        unknown = sorted(set(contract) - set(REQUIRED_SUBCKTS))
        if unknown or "comparator_dut" not in contract:
            raise DutError(
                f"{config_path}: contract must name comparator_dut and only "
                f"contract subcircuits; unknown: {unknown}"
            )
        required = {name: REQUIRED_SUBCKTS[name] for name in contract}
    for name, pins in required.items():
        if name not in declared:
            raise DutError(
                f"{netlist}: DUT netlist must define `.subckt {name} "
                f"{' '.join(pins)}` (sim/dut/README.md 'Interface contract'); "
                f"found: {', '.join(sorted(declared)) or '<none>'}"
            )
        if declared[name] != pins:
            raise DutError(
                f"{netlist}: `.subckt {name}` pin order is "
                f"{' '.join(declared[name])}, contract requires "
                f"{' '.join(pins)} (sim/dut/README.md 'Interface contract'). "
                "A reordered pin list silently miswires every testbench."
            )

    # The DUT netlist is included by the harness alongside the corner libs, so
    # it must not carry any of the directives the harness owns.
    for lineno, raw in enumerate(text.splitlines(), start=1):
        directive = raw.strip().lower().split()[0] if raw.strip().startswith(".") else ""
        if directive in (".control", ".endc", ".end", ".lib", ".temp", ".include"):
            raise DutError(
                f"{netlist}:{lineno}: DUT netlist must not contain {directive} -- "
                "the harness supplies models, corner libs, temperature and the "
                "control block"
            )

    params = {str(k): float(v) for k, v in (config.get("params") or {}).items()}
    return Dut(
        netlist=netlist,
        dut_id=str(config["id"]),
        provenance=provenance,
        description=str(config.get("description", "")),
        params=params,
        notes=tuple(config.get("notes") or ()),
        netlist_bytes=data,
        netlist_sha256=hashlib.sha256(data).hexdigest(),
        config_sha256=hashlib.sha256(cfg).hexdigest(),
    )
