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
Design stage: spec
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

**Just opened, specification phase.** Nothing is designed yet, nothing has been
taped out, and nothing has been measured.

This is a port. The starting circuit is
[sg13g2-comparator](https://github.com/2AMLogic/sg13g2-comparator), a clocked
latch (StrongARM type) on IHP's SG13G2 process. It uses only low-voltage
transistors whose models SG13CMOS5L shares, and its layout uses three metal
layers that also exist here. None of it has been copied here yet, and none of
its results count as results of this repo.

That design does not meet its own targets. In simulation it misses the noise and
kickback targets before layout, and the decision-time target after layout.

Not here, and what each item waits on:

- **No comparator schematic, bench or result.** The pinned PDK harness and smoke
  test landed (issue #2); the schematic, benches and baseline results wait on
  issue #3.
- **No layout.** It waits on a circuit sized with real transistor fingers and
  junctions (issue #4).
- **No fix for the noise and kickback misses.** No sizing found so far meets
  both. Issue #5 compares the two circuit changes nobody has tried on this
  device set.
- **No offset calibration, no 3.3 V version, and no input common-mode range.**
  The spec states one common-mode voltage only.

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
