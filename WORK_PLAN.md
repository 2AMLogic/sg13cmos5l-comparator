# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The generated timestamp dates the snapshot. Check the live GitHub labels for changes since that time.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T19:45:49Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#4**: Resize the latch with real fingers and junctions so that decision time survives layout

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

_None._

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#4**: Resize the latch with real fingers and junctions so that decision time survives layout *(curated)*
- **#5**: Compare a two-stage latch and a small preamplifier as ways to meet noise and kickback together *(curated)*
- **#6**: Build the offset Monte Carlo bench and measure offset against input common mode *(curated)*
- **#8**: Requirement from the SG13CMOS5L SAR ADC: noise, offset, decision time, kickback and strobe *(curated)*

## Proposed (Architect / Hermit)

- **#13**: Remove the harness extension hooks that nothing calls *(hermit)* *(held)*
- **#17**: Remove the second PDK revision pin that the repo does not use *(hermit)*
- **#18**: Share corner and job argument definitions across simulation run and selftest *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 1 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 0 |
| Held, no other bucket | 1 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 0 |
| Curated | 4 |
| Architect / Hermit proposals | 3 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
