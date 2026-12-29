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
     estimate — the ratified bound is the AREA row of the target-specification
     table below. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Schematic baseline recorded.** The starting latch is in `design/` and has
been simulated at schematic level. Nothing is laid out or taped out.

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

- **No offset or noise result.** The baseline is nominal, mismatch off.
- **No layout.** It waits on a circuit sized with real transistor fingers and
  junctions (issue #4).
- **No fix for the noise and kickback misses.** No sizing found so far meets
  both. Issue #5 compares the two circuit changes nobody has tried on this
  device set.
- **No offset calibration, no 3.3 V version, and no input common-mode range.**
  The draft specifies one common-mode voltage only.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13CMOS5L, not just this repo.

## Target specification (DRAFT — engineering to ratify, see issue #1)

| Parameter | Target | Stretch | Source, and what must be re-derived |
|---|---|---|---|
| Supply | 1.2 V ±10 % (1.08–1.32 V), low-voltage devices | — | [sg13g2-comparator] |
| Clock | 33.3 MHz (30 ns period, 10 ns strobe) | — | [sg13g2-comparator]. A test condition, not a speed limit |
| Input common mode | 0.600 V; range OPEN | — | [sg13g2-comparator]. Its range study ended without a supported range |
| Offset, 3σ, uncalibrated | ≤ 15 mV | ≤ 8 mV | [sg13g2-comparator]. Statistical row; needs Monte Carlo on the whole latch |
| Input-referred noise | ≤ 1.0 mV rms, whole latch, transient noise | ≤ 0.6 mV rms | [sg13g2-comparator]. Missed there: 1.305 mV rms grid mean |
| Decision time at 50 mV overdrive | ≤ 1.5 ns | ≤ 0.8 ns | [sg13g2-comparator]. Met before layout, missed after layout at 43 of 45 corners |
| Decision time at 0.1 mV overdrive | ≤ 2.0 ns | — | [sg13g2-comparator]. No valid value after layout |
| Regeneration time constant | ≤ 250 ps | — | [sg13g2-comparator]. Met before layout |
| Kickback charge, per side | ≤ 25 fC peak, into 1 kΩ and 100 fF | ≤ 8 fC | [sg13g2-comparator]. Missed there at 39 of 45 points |
| Kickback residue, differential | ≤ 100 µV after a 30 ns cycle, 1 GΩ and 1 pF source | ≤ 30 µV | [sg13g2-comparator]. Met there |
| Average power | OPEN | ≤ 20 µW at 33.3 MHz, bias included | [sg13g2-comparator] has no target. About 95 % of its power is a 20 µA bias current that was a test setting, not a design choice |
| Area | OPEN | — | The sibling's target table has no area row |
| Signoff | DRC and LVS clean; all rows re-checked on the extracted netlist | — | Practice of the sibling blocks |

Temperature is −40 to 125 °C on every row. Grids cover five MOS corners and
three supplies (45 points). A schematic pass does not settle a row: this table
is meant to hold on the extracted netlist too.

[sg13g2-comparator]: https://github.com/2AMLogic/sg13g2-comparator#target-specification-ratified--dr-0002

Issue #1 takes this target spec through review. A separate EE reviewer and a
separate market reviewer, neither the author of the PR or of the design, read centrally pinned
instructions and record their reviews against the PR's current head; the
operator then ratifies, and the `2am/ratification` status turns green. The
review instructions are not stored in this repo, and a new push to the PR
starts the reviews over.

## Repo layout

```
design/        schematics (xschem)
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
sim/           analog testbenches + PVT corner results
spec/          ratified spec + decision records
WORK_LOG.md    merged pull requests and closed issues
WORK_PLAN.md   backlog snapshot from GitHub labels
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
