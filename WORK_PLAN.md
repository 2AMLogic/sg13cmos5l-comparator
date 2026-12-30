# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The generated timestamp dates the snapshot. Check the live GitHub labels for changes since that time.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T14:11:38Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#7**: spec: target specification and DR-0001 (#1) *(held: champion merge-risk hold)*
- **#10**: Port the StrongARM latch from sg13g2-comparator and record its schematic baseline (#3) *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#1**: Take the draft target specification through EE and market review
- **#3**: Bring in the StrongARM latch from sg13g2-comparator and reproduce its schematic results here

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1**: Take the draft target specification through EE and market review
- **#3**: Bring in the StrongARM latch from sg13g2-comparator and reproduce its schematic results here

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#7**: spec: target specification and DR-0001 (#1) — closes #1 *(held: champion merge-risk hold)*
- **#10**: Port the StrongARM latch from sg13g2-comparator and record its schematic baseline (#3) — closes #3 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#1**: Take the draft target specification through EE and market review *(curated)*
- **#3**: Bring in the StrongARM latch from sg13g2-comparator and reproduce its schematic results here *(curated)*
- **#4**: Resize the latch with real fingers and junctions so that decision time survives layout *(curated)* *(held)*
- **#5**: Compare a two-stage latch and a small preamplifier as ways to meet noise and kickback together *(curated)* *(held)*
- **#6**: Build the offset Monte Carlo bench and measure offset against input common mode *(curated)* *(held)*
- **#8**: Requirement from the SG13CMOS5L SAR ADC: noise, offset, decision time, kickback and strobe *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#13**: Remove the harness extension hooks that nothing calls *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 1 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 2 |
| Curated | 6 |
| Architect / Hermit proposals | 1 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
