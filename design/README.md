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
| `comparator.spice` | Grouped schematic inventory for layout |
| `comparator.fingers.spice` | Simulation DUT with one card per physical finger |
| `geometry.py` | the drawn geometry of the twelve core devices: finger plan, which node sits at the strip ends, and the junction sizes (`as/ad/ps/pd`) each strip yields. `netlist.py` merges it into every core card; `layout/core/generate.py` draws it |
| `reference/` | the pinned sibling netlist, unedited, for the device-card test |
| `candidates/` | the two circuits compared in issue #5; see its README |

`python3 design/netlist.py` runs `klt netlist` against the pinned PDK and
generates both exports. Add `--check` to verify both.

`comparator_dut_analog` is **not** the front end of this circuit. It keeps
the port's 40 µm tail and switch, so it no longer carries this latch's tail
current either. A dynamic
latch has no DC operating point, so this sub-model replaces the cross-coupled
loads with diode-connected ones. Anything measured on it is an offset or noise
lower bound that leaves out regeneration.

The twelve core devices (MT, MSW, M1-M10) carry the finger counts and
junction sizes that `layout/core/` draws ([DR-0005](../spec/decision-records/0005-finger-and-junction-netlist.md),
resized in [DR-0009](../spec/decision-records/0009-tail-branch-resize.md)).
MT uses eight copies of the 10 µm reference width and MSW two, so the tail
mirrors 8:1 and is 80 µm wide where the port has 40 µm; the switch is
20 µm where the port has 40 µm. M3 to M6 keep their 3 µm in two fingers.
M1 and M2 put the shared drains on `np` and `nn`. The grouped card underestimates the outer fringe
capacitance, so timing benches use the individual fingers. The output
stage is still `ng=1` with no junction geometry. The
PDK symbol cannot express `as/ad/ps/pd`, so those come from
`geometry.py` alone; the symbol's `ng` must agree with the plan or
`netlist.py` refuses to write. `design/reference/` stays the `ng=1` source.

The symbols add `mm_ok=1` to every card. The benches here use the plain
(mismatch-free) corner sections.
