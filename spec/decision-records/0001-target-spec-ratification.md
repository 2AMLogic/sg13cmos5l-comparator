# 0001: Target specification

- **Status**: RATIFIED (partial: rows 2 and 13 only; every other row is proposed or open)
- **Date**: 2026-12-28
- **Issue**: [#1](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/1)
- **Changes spec rows**: yes. Needs an EE review, a market review and operator
  ratification.
- **Table**: [`../target-spec.md`](../target-spec.md)
- **Supersedes**: none

## Context

The README carried a draft table taken mostly from
[sg13g2-comparator](https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/spec/decision-records/0002-target-spec-ratification.md).
The SG13CMOS5L comparator has no implementation, testbench or result yet. The
[pinned-PDK inverter smoke record](../../sim/smoke/records/20261228-203038-506cbe4.md)
shows that the harness loads and switches the low-voltage devices. The
sibling's comparator results indicate how hard the targets may be to meet.

The sibling misses noise and kickback charge before layout, and decision time
after it. None of those targets is relaxed here.

## Decision

Ratify, partially, the table in `../target-spec.md`.

- **Ratified:** rows 2 (clock, a test stimulus) and 13 (signoff, which names the
  required checks and claims no compliance).
- **Proposed (not ratified):** rows 1 and 4–10, and the 0.600 V value of row 3.
  No SG13CMOS5L schematic, extracted netlist or bench of this latch has measured
  them. A later record may ratify a row once a reproducible 45-point campaign on
  each netlist the row applies to establishes its disposition, met or missed.
- **Open:** the common-mode range of row 3, the power target and stretch of
  row 11, and row 12 (area). `target-spec.md` names the missing evidence.

Proposed values remain the targets that the work runs against. A measured miss
does not move them.

No numeric target or stretch differs from the README draft. No row is dropped
and none is added. The draft's sentence on temperature and the 45-point grid is
now the "Grid" condition.

## Changes from the draft other than values

Each of these fixes what a number means. The reviewers should judge them as they
would a value.

| # | change | effect | reason |
|---|---|---|---|
| 4 | Offset graded as \|mean\| + 3σ, not 3σ alone | tighter | 3σ alone hides a systematic offset, which layout can introduce and a user sees in full. On a symmetric schematic the mean is zero apart from sampling error. |
| 4 | 200 draws per point (sibling whole latch: 60) | more precise | 60 draws were too few for the sibling's yield report, which needed 183. |
| 4 | Grade staircase interval bounds, refining the step until they settle the limit; no step correction | tighter | A narrow distribution centred on a threshold splits between two bins. At 3 mV, subtracting step²/12 then reports σ of about 1.23 mV for offsets that may all be equal. |
| 5 | Every point must meet the noise target; the sibling graded the 45-point mean | tighter | Rows 4 and 6–10 are graded at every point. A mean lets hot corners exceed the target unseen (the sibling's points ran up to 1.77 mV against a 1.305 mV mean). |
| 5 | At least 400 grading trials per rung (sibling: 80), with fresh trials near the transition if the original pair saturates or misses the trip point | resolves quiet latches | Identical decisions far from the trip point are consistent with low noise. Mixed decisions near the trip point give a finite probit slope. |
| 5 | Account for each physical noise source once, using the listed internal or pin representation or the omitted-source bounds in [row 5](../target-spec.md#noise-row-5) | tighter | An omission can change the verdict. A pin source plus an internal copy of the same noise overstates it. |
| 8 | Fit τ within each output direction and grade the slower regeneration | defines the fit | The slowest direction can change with overdrive. Subtracting the two worst delays can hide a failing direction. |
| 9 | Integrate current at each DUT pin with a probe checked under source restoration | tighter | Both the resistor and capacitor carry pin current. At the sibling's binding corner the capacitor alone gave 14.3 fC and the pin gave 31.46 fC. [Sibling measurement][pin-charge] |
| 10 | Grade the signal-dependent part of differential residue at the draft's 30 ns endpoint | defines the quantity and sample | The sibling measured the signal-dependent part. A fixed displacement cancels in the difference, so both raw displacements are reported. The sibling sampled after 25 ns. Its result leaves the final 5 ns unmeasured. [Sibling bench][residue-bench] |
| 9–10 | Grade a point only after a fresh, correct decision in the graded run; row 10 also requires each pin differential within ±2 % at the strobe; any initialization drive must be released ([rules](../target-spec.md#kickback-qualification-rows-9-and-10)) | tighter | A held output or a collapsed input can give a small charge or residue. On the sibling, pins at 58 % of programmed and a stale output still ended with all outputs high. The 2 % is judgment. |
| 6–8 | A netlist without fingers and junctions cannot grade timing | tighter | `CLAUDE.md`; on the sibling, drawn devices broke decision time at 24 of 45 corners before wires. |
| 4–12 | "Applies to" stated per row | none on values | Issue #1. |

## Judgment and use

No user set any value in the table. The SG13CMOS5L SAR ADC, a 10-bit
converter, has since requested 0.50 mV rms noise and a 15 mV offset budget
([issue #8](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/8),
[requirements R1 and R2][sar-req]). That requirement is marked proposed. This
record keeps the 8-bit reference and the existing targets and leaves adoption
to #8. The noise target is judgment that is consistent with an
8-bit, 1.2 V peak-to-peak differential converter (0.31 effective bit lost). The
offset target is judgment; the same converter's LSB is shown for scale only.
The arithmetic is in `target-spec.md`.

## Alternatives considered

- **Ratify the operating and performance bounds before any measurement.**
  Rejected on EE review: nothing shows their disposition on this block.
- **Leave noise and kickback unratified until a circuit meets them.** Rejected:
  it lets the circuit set the target. Ratification waits for a measured
  disposition, and a recorded miss qualifies.
- **Relax them to the sibling's measurements.** Rejected: `CLAUDE.md`.
- **Tighten noise to suit a 10-bit converter.** Not decided here. The SAR ADC
  has asked for 0.50 mV (#8); adopting it needs its own disposition and record.
  This block's noise is unmeasured; the SG13G2 sibling misses the present
  1.0 mV target.
- **Keep the sibling's grid-mean rule for noise.** Simpler and comparable with
  the sibling. Rejected for the reason in the table; the mean is still reported
  so the comparison can be made.
- **Set a power target from the sibling's 22.9–29.5 µW.** Rejected: that figure
  is set by a test current.

## Risks

- The noise and kickback targets may be unreachable together with this circuit.
  Issue #5 compares other circuits. A miss is recorded, not relaxed.
- Taking the worst of 45 noise estimates can bias the graded figure upward.
  The sampling uncertainty depends on the decision counts at the chosen rungs.
- The noise injection is a model. If a source is omitted (for example 1/f),
  the point can pass only if the total upper bound under row 5 meets the limit.
- The offset bounds are wide at a coarse step: at 3 mV, U exceeds
  `|μ| + 3σ_raw` by about 6 mV. Finer steps cost more decisions per draw.
- At the 20 µA test bias the row 11 stretch cannot be met at any supply.
- Rows 6 and 7 are separate limits. A circuit near the row 6 limit needs τ near
  80 ps to meet row 7, much less than the row 8 limit of 250 ps.

## Consequences

- Issues #2–#6 run against this table. #6's offset bench follows row 4.
- The bench work must account for every noise source under row 5 and supply
  a direct charge instrument for row 9.

[sar-req]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/a7d1250ce68bd0b192bcf5ab9b512b7c4b8beeae/spec/comparator-requirement.md#L24-L29
[pin-charge]: https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/sim/klt-corner-verification/README.md#L278-L288
[residue-bench]: https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/sim/comparator-kickback/testbench/tb_kickback.spice#L45-L55
