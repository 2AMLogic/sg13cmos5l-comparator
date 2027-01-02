# sg13cmos5l-comparator

A dynamic comparator on the [IHP SG13CMOS5L](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/dev/ihp-sg13cmos5l) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — xschem + ngspice, with layout, DRC, and LVS through klayout-tools.

On each clock edge it decides which of two input voltages is higher and
holds that answer as a digital output, as an analog-to-digital converter needs
for every bit.

## Status

```
Area (measured, post-layout): not yet measured
Design stage: schematic-sim
```

<!-- The two fields above are correct as they stand for a repo where nothing is
     built yet, so there is nothing to fill in here — only to keep current. They
     are a fixed-location summary a chip-level integrator reads without parsing
     the prose below, so the keys, their spelling, and their order do not change.

     Area (measured, post-layout): the as-built area of a DRC-clean,
     LVS-matched layout, as a number with units (e.g. 1.059 mm²), taken from
     this repo's own committed measurement. Never a target, a plan, or an
     estimate — any ratified bound is the Area row of spec/target-spec.md.
     Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Latch core drawn and extracted.** The [grid record](sim/latchgeom/records/20270102-grid.md)
grades both output directions at 45 points. The output stage is still
schematic.

This is a port. The starting circuit is
[sg13g2-comparator](https://github.com/2AMLogic/sg13g2-comparator), a clocked
latch (StrongARM type) on IHP's SG13G2 process. It uses only low-voltage
transistors whose models SG13CMOS5L shares, and its layout uses three metal
layers that also exist here. Its schematic is copied here
([DR-0002](spec/decision-records/0002-reuse-sg13g2-latch.md)); only results
recorded in this repo count as its results
([latch baseline](sim/klt-corner-verification/records/)).

That design does not meet its own targets. In simulation it misses the noise and
kickback targets before layout, and the decision-time target after layout.

Not here, and what each item waits on:

- **No offset result, and no graded noise result.** Mismatch is off in every
  run. Whole-circuit noise has been run at three points
  ([DR-0004](spec/decision-records/0004-topology-comparison.md)); that is not
  yet a grade of the noise row.
- **No layout of the whole block.** The core (input pair, latch pair, switch)
  is drawn with real fingers and junctions and passes the curated DRC deck
  ([DR-0005](spec/decision-records/0005-finger-and-junction-netlist.md)).
  The slower 50 mV flip misses the proposed 1.5 ns limit at 1 of 45 points
  with devices alone and at 9 of 45 with the core's wires, where it takes up
  to 1.798 ns. The 0.1 mV flip misses 2.0 ns at 26 of 45 with wires
  ([grid record](sim/latchgeom/records/20270102-grid.md)). LVS remains open.
- **No fix in the design for the kickback miss.** No sizing found so far meets
  noise and kickback together. DR-0004 compares a double-tail latch and a
  preamplifier against the latch and picks the preamplifier: it is inside the
  kickback limit at the points run, for 1.7 to 1.9 times the supply power. It
  is a candidate in `design/candidates/`, not the bound design, and all three
  circuits of that comparison are drawn with one finger per device and no
  junction geometry, as the latch was before DR-0005. The same record finds
  that latch inside the noise target when each transistor's thermal noise is
  injected, and traces the sibling's noise miss to a flicker value used as a
  white density.
- **No offset calibration, no 3.3 V version, and no input common-mode range.**
  The target table states one common-mode voltage only. The SAR ADC profile
  asks for 0.50 to 0.70 V. The schematic kickback measurements sample
  0.500, 0.600 and 0.700 V.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13CMOS5L, not just this repo.

## Target specification

The targets, their test conditions and what stays open are in
[`spec/target-spec.md`](spec/target-spec.md). The decision record,
[DR-0001](spec/decision-records/0001-target-spec-ratification.md), carries the
ratification status. No target has a result yet.

The same file holds a second set of rows, the SAR ADC use profile. It states
what [sg13cmos5l-sar-adc](https://github.com/2AMLogic/sg13cmos5l-sar-adc), a
10-bit converter that plans to use this block, needs at the comparator pins.
[DR-0003](spec/decision-records/0003-sar-adc-requirement-disposition.md) gives
the disposition of each requested row. The profile is proposed. The first
campaign put the ported schematic in the converter's array source
([record](sim/array-source-kickback/records/20270101-182110-83d5164.md),
[corrections](sim/array-source-kickback/records/20270101-182110-83d5164-clarification.md),
definitions proposed in
[DR-0006](spec/decision-records/0006-array-source-kickback-definitions.md)).
It ran before the core was given real fingers and junctions
([DR-0005](spec/decision-records/0005-finger-and-junction-netlist.md)), so
no profile row has been graded on the current netlist.

- **Peak pin disturbance (R5) misses at every point.** Peaks range from
  6.80 to 15.35 mV against a 2.4 mV limit.
- **Input capacitance (R9) has no verdict at any point.** The 17.6 to
  18.7 fF readings lack evidence that the pins had settled.
- **Residue at the next decision (R6)** is reported for each point. It has no
  limit of its own.

The converter's repo answered the open measurement questions while that
campaign ran. Against its answer the campaign lacks one sign of R6 and, at
0.500 and 0.700 V, one graded half of an R9 sweep
([second record](sim/array-source-kickback/records/20270101-182110-83d5164-consumer-note.md)).
The other rows are not measured.

**Reset memory (R7) is measured on the same schematic**
([record](sim/reset-memory/records/20270101-214757-67a5bf3.md), definitions
proposed in [DR-0007](spec/decision-records/0007-reset-memory-definitions.md)).
Noise and mismatch are off. At 244 of 270 units the reference and both
histories after a full-overdrive decision bracket the threshold within 4 µV
and the controls pass: there the threshold change one period after the
decision is at most 3.97 µV, and no change above the brackets was found. The
26 withheld units are at the slow corners, where probes near the threshold had
not decided by the end of the strobe; they are listed, not counted. The
converter's answer on the reference history and on a shift that survives a long
reset was taken in before grading
([sg13cmos5l-sar-adc#34](https://github.com/2AMLogic/sg13cmos5l-sar-adc/issues/34)).

A separate EE reviewer and a separate market reviewer, neither the author of the
PR or of the design, read centrally pinned instructions and record their reviews
against the PR's head; the operator then ratifies, and the `2am/ratification`
status turns green. The review instructions are not stored in this repo, and a
new push to the PR starts the reviews over.

## Repo layout

```
design/        schematics (xschem)
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
sim/           analog testbenches + PVT corner results
spec/          target spec + decision records
WORK_LOG.md    merged pull requests and closed issues
WORK_PLAN.md   backlog snapshot from GitHub labels
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
