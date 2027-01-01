# DR-0003: netlist with drawn fingers and junctions; fewest fingers

- **Status**: proposed
- **Date**: 2027-01-01
- **Issue**: [#4](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/4)
- **Changes spec rows**: no. Process record: it changes no row and no bound.
  The first change to a device card here, which DR-0002 says must update
  `sim/tests/test_latch_port.py` and say why.
- **Table**: [`../target-spec.md`](../target-spec.md) (rows 6-8 graded against
  it, not moved)

## Context

The target spec's "Netlist" condition says a timing row needs the finger
counts and junction areas that will be drawn. The port drew every device
with `ng=1` and no junction geometry, so its 45-point baseline
(`sim/klt-corner-verification/records/20261229-010234-6a87be4.md`) cannot
grade rows 6-8. On the sibling, replacing the schematic devices with the
drawn ones was the larger part of a post-layout slowdown that broke 1.5 ns at
24 of 45 corners before any wire was counted.

## Evidence

`sim/latchgeom/records/20270101-separation.md`, a bench that changes one
thing at a time on the twelve core cards (MT, MSW, M1-M10) at three corners
named before the run:

| Corner | `ng=1` baseline | fingers only | junctions only | both |
|---|---|---|---|---|
| `ss/-40/1.32` | 0.817 ns | 1.986 ns | 0.801 ns | 1.946 ns |
| `ss/-40/1.08` | 0.811 ns | 1.824 ns | 0.797 ns | 1.788 ns |
| `tt/27/1.20` | 0.710 ns | 1.330 ns | 0.697 ns | 1.306 ns |

- The drawn, shared junctions are 13 to 16 ps **faster** than the PDK's
  `ng=1` defaults. Junction geometry is not what slows the drawn devices.
- The finger count alone costs 0.62 to 1.17 ns. With `as/ad/ps/pd` held at
  the `ng=1` values this is the PSP model's per-finger treatment (`nf`
  fingers of `w/nf`) and nothing else.
- The two legs add to within 40 ps.

## Decision

1. `design/geometry.py` is the single source of the drawn geometry of the
   core: a finger plan, the node at each strip's ends, and the junction
   sizes each strip yields. `design/netlist.py` merges it into every core
   card and refuses to write if the xschem `ng` disagrees with the plan.
2. **Fewest fingers.** Every finger stays inside the model's characterised
   width (`sg13g2_moslv_mod.lib`: 0.15 to 10 um), and no device has more
   fingers than that: 4 x 10 um for MT and MSW (40 um), 2 x 6 um for M1/M2
   (12 um), one finger for M3-M10. W and L are the port's. The sibling drew
   8 x 5 um, 4 x 3 um and 4 x 0.75 um; that plan is what the "fingers only"
   leg measured.
3. **Shared junctions on the inner node.** Each device is one merged strip;
   the node named in `ENDS` (`vss`, `tmid`, `vdd`, `np`/`nn`) takes the end
   columns and the regenerative or tail node keeps only shared ones.
4. `layout/core/generate.py` draws that plan, checks itself against the
   schematic and the plan, and `layout/core/stitch.py` checks the extraction
   against the plan: 20 fingers, 12 devices, 0 mismatches.
5. The output stage stays `ng=1` with no junction geometry; it is not drawn.

The resize on this netlist at the three named corners (50 mV): 1.491 ns,
1.399 ns, 1.108 ns against 1.986, 1.824, 1.330 for the sibling's plan. At
0.1 mV: 2.143, 2.513, 1.678 ns, so `ss/-40/1.08` misses row 7 on the netlist
alone. Tau 80 to 199 ps.

## Why not

- **Keep the sibling's finger counts and upsize W.** The finger penalty is
  per finger count, and wider devices add junction and gate capacitance on
  the same nodes; `gf180-comparator` DR-0007 measured wider regeneration
  devices slower. Fewer fingers removes the penalty instead of paying for it.
- **Fewer fingers still (2 x 20 um, or `ng=1`).** 20 and 40 um fingers are
  outside the model's characterised width. The port's `ng=1` baseline is
  itself an extrapolation, which is why it cannot grade a timing row.
- **A new topology.** Out of scope here; issue #5 compares circuit changes.

## Costs of the step, and what is open

- **Decision time and tau at 45 points on this netlist**: submitted to the
  batch fleet (`sim/klt-corner-verification/campaigns/20270101-fingers-min`,
  job ids in its `batch.log`); the fleet was over its vCPU budget for the
  whole session, so this record carries the three named corners only.
- **Kickback**: the kickback bench is in the same submission. The input pair
  keeps W and L; its drain junction on `np`/`nn` grows (4.5 to 6 um^2) and
  its tail junction shrinks (3 um^2 unchanged in area, fewer columns).
- **Offset and noise**: not measured here (no bench yet, issues #6 and #5).
  The input pair and latch pair are drawn mirror-symmetrically with one
  strip each; the extracted wire capacitance is not symmetric
  (`C_ln` 11.05 vs `C_lp` 11.07 fF, `C_np` 8.32 vs `C_nn` 8.53 fF).
- **Extracted core at the named corners**: devices only 1.645 / 1.529 /
  1.206 ns; with wires 2.016 / 1.884 / 1.496 ns, and the 0.1 mV probe latches
  the wrong previous state at all three, as on the sibling. 1.5 ns after
  layout is not met by this first layout; its wiring (full-span Metal2 buses,
  11 to 12 fF on `clk`, `ln`, `lp`) is what limits it, and the wire
  capacitance is not symmetric enough for 0.1 mV.

## Consequences

- `design/comparator.spice` changes on every core card;
  `sim/tests/test_latch_port.py` compares the port against the pinned source
  with geometry and finger count removed, and checks the geometry against
  the plan and the extraction instead.
- `sim/dut.json` id changes; records made against the old netlist name its
  sha256 and stay as they are.
- A later finger plan or strip width is a change to `design/geometry.py` and
  to this record's successor, with the extraction check re-run.
