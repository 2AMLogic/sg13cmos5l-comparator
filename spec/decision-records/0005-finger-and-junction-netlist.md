# DR-0005 — Match the tail mirror and simulate individual drawn fingers

Status: proposed

2027-01-01 · [Issue #4](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/4)
· Process record. No change to a [target or test condition](../target-spec.md).

## Decision

Keep the port's topology, total device widths, lengths and 20 µA reference
condition. Set the finger counts below in xschem and
[`design/geometry.py`](../../design/geometry.py). Use a merged diffusion
strip per device with 0.50 µm source/drain columns and the source at
both ends. This places the smaller, shared drain junctions on the input
pair's `np/nn` nodes and the latch pair's `ln/lp` nodes.

| Devices | Fingers per device | Width per finger (µm) |
|---|---:|---:|
| MT, MSW | 4 | 10 |
| M1, M2 | 2 | 6 |
| M3–M6 | 4 | 0.75 |
| M7, M8 | 4 | 1.5 |
| M9, M10 | 2 | 1.5 |

`design/netlist.py` checks the xschem counts and writes two exports.
`comparator.spice` contains the grouped device inventory for drawing.
`comparator.fingers.spice` is the simulation DUT bound by `sim/dut.json`.
Each gate has its own card with alternating drain/source orientation.
Each end column belongs to one finger. The two adjacent fingers split
a shared column's area and perimeter equally. The output stage remains
schematic.

[DR-0002](0002-reuse-sg13g2-latch.md) requires updating the device-card
test on the first change. The test preserves the port comparison outside
the intended geometry changes and checks the expanded DUT against the
extracted devices. `layout/core/stitch.py` also checks the individual
cards and the summed junctions. The new extraction has 40 fingers in
12 devices and zero mismatches.

## Evidence and alternatives

The [correction record](../../sim/latchgeom/records/20270101-mirror.md)
explains why the earlier conclusion about a general finger penalty failed.
Its [tables](../../sim/latchgeom/campaigns/20270101-mirror/measurements.md)
include the operating-current controls and failed flips.

- **Match MT to XMB.** In the ss/−40 °C/1.32 V probe a single 40 µm
  finger gave 160.21 µA, eight 5 µm fingers gave 55.15 µA, and four
  copies of XMB's 10 µm width gave 80.63 µA at a 0.4 V drain. At fixed
  junctions the MT change alone explains the slowdown. The other finger
  changes together sped up the rising decision.
- **Use the extracted form for timing.** The model divides the outer
  fringe coefficient by `ng`. For the switch, four individual cards
  add 5.994 fF compared with one grouped card of the same total geometry.
  The old grouped 1.491 ns rising-only result becomes 1.645 ns with
  individual cards. The old device-only extraction also exceeded 1.5 ns
  at ss/−40 °C/1.08 V. Neither old run measured falling `dout`.
- **Choose the other counts with MT fixed.** Comparing individual cards
  with the input drains shared, the minimum-count plan took 1.605 ns
  at 50 mV, the sibling counts with MT corrected took 1.593 ns and the
  chosen combination took 1.551 ns. These rising-only probes select a
  candidate at one corner. The input change alone saved 40 ps on the
  old split plan. This decision makes no claim of global optimality.
- **Balance the routes.** The 1 fF ranking had twelve error points at
  small overdrive. Matching the two sides' extracted capacitances and
  shortening the routes recovered both 0.1 mV transitions in the new
  probe. The [layout notes](../../layout/README.md) give the extraction
  settings and coverage.

## Limits and remaining work

Rows 6–8 require valid rising and falling flips, with the slower delay
and larger direction-specific τ used at each point. At ss/−40 °C/1.32 V
the updated schematic and extracted devices agree at 1.551 ns for
50 mV, 2.196 ns for 0.1 mV and 85.8 ps for τ. The wired core takes
1.798 ns, 2.632 ns and 105.6 ps respectively. Device delay already
exceeds the proposed 1.5 ns limit. Wiring adds about 247 ps. Both delay
targets are missed and the τ limit is met at this point only.

The [grid record](../../sim/latchgeom/records/20270102-grid.md) grades
all 45 points in both directions, and every flip is valid. The devices
alone miss 1.5 ns at one point and 2.0 ns at nine. The wired core misses
them at 9 and 26 points, and the τ limit at one. Kickback charge is within
25 fC at 5 of 45 points, against 7 on the port netlist. The noise bench
gives no σ at ss/−40 °C/1.08 V, where some decisions no longer resolve in
its window. At the bound sizes, 1.5 ns after layout is out of reach at the
slow corners.

Two points of this decision are open again. The finger plan was chosen
at ss/−40 °C/1.32 V alone, and at ss/−40 °C/1.08 V the minimum plan has
the lower τ, 205.3 ps against 243.0 ps. The four-finger mirror and the
40 µm switch keep the port's sizes. Probes with six or eight mirror
fingers, or with half the switch, are 0.30 to 0.84 ns faster at three
corners. Neither is changed here.

Issue #4 remains open for the resize itself and for its offset, noise and
power cost. Full-block layout and LVS are outstanding. The original
envelopes and records remain available under their original hashes.
