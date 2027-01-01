# design

Schematics (xschem), ported from `sg13g2-comparator` with only the symbol
library changed (`sg13g2_pr/` to `sg13cmos5l_pr/`); see
[DR-0002](../spec/decision-records/0002-reuse-sg13g2-latch.md). Changes to the
shared circuit are made as that record says.

| File | What it is |
|---|---|
| `comparator.sch` | single-tail StrongARM latch, isolation inverters, NOR SR output latch |
| `comparator_dut.sch` | tail-bias reference on `ibias` + the latch |
| `comparator_dut_latch.sch` | the latch with its bias node tied to `vdd` |
| `comparator_dut_analog.sch` | loop-broken sub-model (see below) |
| `comparator_netlist_top.sch` | netlisting cell only; never simulated |
| `comparator.spice` | **derived**; `python3 design/netlist.py` (`--check` to verify) |
| `reference/` | the pinned sibling netlist, unedited, for the device-card test |

`netlist.py` runs `klt netlist` against the pinned PDK.

`comparator_dut_analog` is **not** the front end of this circuit. A dynamic
latch has no DC operating point, so this sub-model replaces the cross-coupled
loads with diode-connected ones. Anything measured on it is an offset or noise
lower bound that leaves out regeneration.

The devices are drawn with `ng=1` and no junction geometry, as in the source.
Per `CLAUDE.md`, that is not evidence for a timing row of a laid-out circuit.

The symbols add `mm_ok=1` to every card. The corner benches use the plain
(mismatch-free) corner sections, where that switch draws nothing. The offset
bench (`sim/comparator-offset-transient-mc/`) uses the `mos_<corner>_mismatch`
sections and checks every card for the switch before it runs.
