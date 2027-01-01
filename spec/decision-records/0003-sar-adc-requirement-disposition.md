# 0003: Disposition of the SAR ADC comparator requirement

- **Status**: proposed
- **Date**: 2027-01-01
- **Issue**: [#8](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/8)
- **Changes spec rows**: yes. It adds rows R1 to R9 and their conditions to
  `target-spec.md` as a use profile. It changes no target, stretch or test
  condition of rows 1–13. Needs an EE review, a market review and operator
  ratification.
- **Table**: [`../target-spec.md`](../target-spec.md#sar-adc-use-profile-rows-r1-to-r9)
- **Supersedes**: none

The PR that carries this record changes the spec: it adds rows. `CLAUDE.md`
requires an EE review, a market review and the operator's ratification of its
head before it is merged. The record stays `proposed` after that merge, and so
does every profile row.

## Context

The SG13CMOS5L SAR ADC plans to use this comparator by pinned reference. It
filed what it needs as issue #8: seven conditions that apply to every row, and
nine bounds, R1 to R9. DR-0001 kept its own targets and left the answer to #8.

**Source answered.** [`spec/comparator-requirement.md`][req] of
`2AMLogic/sg13cmos5l-sar-adc` at `1d3a4500a5814abeda94577535379b8c8e37f38f`.
That was the last commit to change the file when it was read on 2027-01-01,
with the consumer's `main` at `3ebad8a`. Its status line reads
**`Status: proposed`**. The [error budget][budget] that supplies its numbers is
also marked proposed. The consumer's [target specification][adc-spec] is
ratified for scope only, and lists its comparator row as a proposed design
target.

**The request changed after it was filed.** Issue #8 carries a copy of the file
at [`2b82d44`][req-filed]. When the issue was written, that text was in an
open pull request. The consumer merged it on 2026-12-28 and changed the file
nine more times up to 2026-12-31. This record answers the later text.

| Item | Copy in issue #8 (`2b82d44`) | Answered here (`1d3a450`) |
|---|---|---|
| R1 noise at the pins | ≤ 0.50 mV | ≤ 0.42 mV at the 10.15 pF source, ≤ 0.35 mV at 12 pF |
| R2 offset | ≤ 15 mV | ≤ 12.6 mV, ≤ 10.7 mV |
| R5 peak disturbance | differential ≤ 5 mV and each pin ≤ 25 mV, at 1 pF | each pin ≤ 2.4 mV, at both source sizes |
| R8 residual sum | ≤ 100 µV | ≤ 80 µV, ≤ 70 µV |
| Source capacitance | 1 pF and 8 pF | 10.15 pF and 12 pF |
| Strobe | 2.75 ns high, 3.50 ns low | 3.125 ns high, 3.125 ns low |
| Row 6 here (50 mV decision ≤ 1.5 ns) | "Implied by R3" | "Not carried"; R3 and R4 do not imply it |
| Row 9 here (kickback charge) | R5 restates it as a voltage | "The charge limit stays with the comparator repo" |

The bound and the grading text of R3, R4, R6, R7 and R9 are the same in both
versions. So are the grid, netlist, common-mode, switching-state and
output-load conditions.

The later limits of R1, R2 and R8 are the consumer's allocations at the
converter input (0.500 mV, 15.0 mV and 100 µV) divided by a referral factor for
each source size (1.1855 and 1.3991) and rounded down. That arithmetic
reproduces from the inputs the source states
([example](../grading-examples.md#pin-limits-of-the-sar-adc-profile-r1-r2-r5-and-r8)).

## Decision

1. Rows R1 to R9 and the seven conditions enter `target-spec.md` as the
   **SAR ADC use profile**, pinned to the commit above. The profile is a
   separate table from rows 1–13.
2. Rows 1–13 keep every target, stretch and test condition. A block that meets
   the profile still has to meet rows 1–13 under their own conditions. Row 6
   (50 mV decision time) and row 9 (kickback charge) stay. The source no
   longer says that R3 or R5 stands in for either.
3. Every profile row is **proposed and unproven**. No bench in this repo
   measures any of them under the profile's conditions. None is recorded as
   met, and none as unmeetable.
4. The profile follows the pinned commit, not the consumer's `main`. A later
   change to the consumer's file changes nothing here until a new record names
   the old and the new commit.
5. Where this spec already has a stricter rule for the same kind of
   measurement, that rule applies to the profile row too. These are the
   "changed form" entries below. None of them loosens what was asked.
6. A later record may ratify a profile row once a reproducible 45-point
   campaign under the profile's conditions establishes its disposition, met or
   missed. That is the rule DR-0001 sets for rows 1–13.

The requirement gives no stretch values, so the profile has none.

### Conditions

| Condition | Requested | Disposition | Reason and effect |
|---|---|---|---|
| Grid | tt, ff, ss, sf, fs × 1.08, 1.20, 1.32 V × −40, 27, 125 °C. Every bound holds at every point. A failed point is reported | Adopted | Already this spec's Grid condition: the same 45 points and the same every-point rule. That condition adds that a point with no value is not a pass |
| Netlist | Schematic first. The bound applies to the extracted netlist | Adopted, changed form | This is "both" in this spec: the extracted result decides. Changed: R3 and R4 are graded only on a netlist with the finger counts and junction areas that will be drawn, as rows 6–8 are |
| Input common mode | 0.600 V nominal. Rows hold from 0.50 to 0.70 V | Adopted, changed form | The range is the profile's condition. Rows are graded at 0.500, 0.600 and 0.700 V at least, with a verdict at each. Changed: a pass at three values is not recorded as a pass for the range. That needs a rule for the span between sampled points, which is the missing evidence of row 3's open item. Row 3 stays 0.600 V with its range open |
| Input source, per pin | C_s from the pin, then R_s = 200 Ω to an ideal source. C_s = 10.15 pF and 12 pF. Pin voltage set by initial condition. No other DC path; a 1 GΩ helper is allowed | Adopted | Profile rows only. Read as a series path: pin, C_s, R_s, source. Rows 9 and 10 keep their own sources. No bench here has this source (#24) |
| Switching state | Array settled and not switching from strobe edge to capture | Adopted | The bench holds its sources still from the `clk` rise until the output is captured |
| Output load | 10 fF on each output | Adopted | On `dout` and on `doutb`, profile rows only. Row 4 already uses this load. Rows 6–8 stay unloaded |
| Strobe | One `CLK`: high evaluates, low resets. 6.25 ns period (160 MHz), 3.125 ns high, 3.125 ns low, 100 ps edges | Adopted | Profile rows only. The polarity is that of the `clk` pin. Row 2 (33.3 MHz, ratified) stays the clock of rows 1–11 |

### Bounds

"Evidence today" says what is recorded and under which conditions. None of it
measures the profile row.

| Row | Requested | Nearest row here | Disposition | Evidence today | Bench tracked by |
|---|---|---|---|---|---|
| R1 | Input-referred noise at the pins ≤ 0.42 mV rms (10.15 pF source), ≤ 0.35 mV (12 pF) | Row 5: ≤ 1.0 mV, stretch ≤ 0.6 mV. Kept | Adopted, changed form. The statistic is the consumer's fit over five or more levels. Row 5's source allocation, omitted-source bounds and controls apply, with mixed decisions required at every fitted level | None here: no noise bench. The sibling's circuit measured 0.910 to 1.773 mV over 45 points at 33.3 MHz, above both limits at every point | #5 (bench), #27 |
| R2 | Offset, \|mean\| + 3σ ≤ 12.6 mV, ≤ 10.7 mV | Row 4: ≤ 15 mV, stretch ≤ 8 mV. Kept | Adopted, changed form. Row 4's statistic, 200 draws, seed, controls and bounds apply unchanged. Only the limits, the strobe and the common-mode values differ | None here: no offset bench. The sibling's whole latch at 33.3 MHz, 3σ without the mean, 60 draws: up to 10.54 mV in one campaign at 0.600 V; up to 12.09 mV at 0.600 V and 12.87 mV at 0.650 V in another | #6 (bench), #27 |
| R3 | Decision time at 0.1 mV ≤ 2.0 ns, both polarities, after a trial at full overdrive of the opposite sign | Row 7: ≤ 2.0 ns. Kept | Adopted, changed form. Same limit. Row 6's check of the flip applies, and so does the netlist rule above | Not timing evidence: 0.910 to 1.662 ns on the `ng=1` schematic at 33.3 MHz, unloaded, after a 0.1 mV trial. The sibling's extracted netlist gave no value at 0.1 mV | #4 (netlist), #27 |
| R4 | Regeneration time constant ≤ 250 ps, from the slope of decision time against ln(overdrive), 0.01 to 1 mV | Row 8: ≤ 250 ps. Kept | Adopted, changed form. Same limit. Fitted for each polarity over three or more overdrives, and the larger graded. Netlist rule as R3 | Not timing evidence: 42.6 to 167.3 ps from two overdrives (0.1 and 1 mV) on the `ng=1` schematic | #4 (netlist), #27 |
| R5 | Peak disturbance from the strobe: each pin ≤ 2.4 mV, `CLK` rise to decision, both source sizes, 0.1 mV and 100 mV overdrive | Row 9: charge ≤ 25 fC into 1 kΩ and 100 fF. Kept, not replaced | Adopted, changed form. A new quantity beside row 9. Points must qualify as rows 9 and 10 require. The peak charge is reported beside the voltage, over the same window inside one strobe and not over row 9's 15 ns | None in this source. Row 9's baseline is 23.49 to 31.46 fC, over 25 fC at 38 of 45 points | #24 |
| R6 | Residual differential error at the next decision: the difference between runs with and without a preceding strobe at full overdrive of the opposite sign, 2.0 ns after the next `CLK` rise, both source sizes. Limit: see R8 | Row 10: ≤ 100 µV at the end of a 30 ns cycle, 1 GΩ and 1 pF. Kept, not replaced | Adopted, changed form. A new quantity beside row 10. The run without the preceding strobe must qualify as rows 9 and 10 require. The ±2 % pin check does not apply to the run with it, because the residue is itself a departure from the programmed value. No verdict until the next trial's input is defined (below) | None. Row 10's baseline (2.03 to 14.63 µV at 43 valid points) is a different quantity in a different source, read 25 ns after the strobe | #24 |
| R7 | Reset memory: the change in the 50 % point after a full-overdrive decision of either sign, one period earlier. Limit: see R8 | None | Adopted, changed form. New row. Changed: with noise off the 50 % point is a bracket, so the change is reported as bounds L and U that carry into R8. A near-zero reading counts only beside a control that shows the bench can see memory | None here. A sibling characterization with 20 ns of reset and ±50 mV found the threshold within ±10 µV, but its sensitivity control failed | #25 |
| R8 | \|R6\| + \|R7\| + \|offset change for a 20 mV common-mode step\| ≤ 80 µV, ≤ 70 µV | None | Adopted, changed form. New row. "Worst case over the grid" has two readings, and the row passes only under the stricter one until a record settles which is meant. The bracketed terms enter with U for a pass and with L for a miss. A point that lacks a term has no verdict. A common-mode term read with mismatch off needs a control | None. The common-mode term has no bench, and the request does not yet define it well enough to grade | #26 |
| R9 | Input capacitance ≤ 100 fF at each pin, from the charge into the pin over the settled input range | None | Adopted. New row. Nothing in this spec bounds the load that the block puts on its source, and the consumer's pin limits assume this value | None: nothing here measures pin capacitance | #24 |

### What the request leaves undefined

The requirement's "How to grade it" text is the test condition of each profile
row. It does not settle the items below. A later decision record fixes each
one before the first graded run of the row it affects, from the consumer's
answer where there is one. Until then that row has no verdict.

- **Full overdrive** (R3, R6, R7, and R4 through the R3 bench): no voltage is
  given.
- **R1 to R8, pin levels**: how a level is set, held and changed at pins that
  have no DC path. R1 and R2 need it over 500 decisions or a staircase. R3,
  R4, R6 and R7 change the input between two strobes. So does R5 if an earlier
  decision sets the output that its fresh-decision check needs, and R8 if its
  common-mode step falls between decisions. A step at the ideal source reaches
  the pin reduced by C_s / (C_s + C_in). With 10.15 pF and the 100 fF of R9, a
  step meant to take the pins from −100 mV (an example value) to +0.1 mV
  leaves them at −0.88 mV, which has the wrong sign
  ([example](../grading-examples.md#pin-level-after-a-source-step-r3-r4-r6-and-r7)).
- **R5**: where the window "`CLK` rise to decision" ends.
- **R5, R6**: the check times that qualify a point. Those of rows 9 and 10
  assume a 30 ns cycle.
- **R6, and R8 through it**: the magnitude and polarity of the next trial's
  input, and how several cases combine into one R6 value. "Full overdrive of
  the opposite sign" describes only the preceding strobe. The input pair
  couples the switching back to the pins, so the reading can depend on the
  next input, and two benches that both follow the text could report
  different residues. Also open: what the run with the preceding strobe must
  show about its decision and its pin level. A setting error must not be read
  as residue, and residue must not remove the point where it is measured.
- **R7, and R8 through it**: the history that the changed threshold is
  compared with.
- **R8, common-mode term**: whether mismatch is on. With mismatch off, the two
  halves of the schematic are identical, so a near-zero result would not show
  that offset is insensitive to common mode. With mismatch on, the term differs
  from draw to draw and needs a statistic and a draw count. Also open: the two
  common-mode values of each step, and whether the step is applied between
  decisions.
- **R8, the sum**: whether "worst case over the grid" means the largest sum at
  any one point, or the sum of each term's largest magnitude over the grid.
  The second is never smaller. Until this is settled the row passes only if
  the second meets the limit, and misses only if the first exceeds it. The
  terms read from brackets enter the second with U and the first with L.
- **R9**: the "settled input range" and the state of the clock.

## Evidence

- [This repo's latch baseline][baseline]: schematic, mismatch off, `ng=1`, no
  junction geometry, 33.3 MHz. Its header says it is not evidence for a row of
  a laid-out circuit. It holds no offset, noise, memory or capacitance result.
- [Sibling README][sib] at `d0e54c9`: noise (complete injection, 80 trials per
  rung, grid mean 1.305 mV); whole-latch offset at 0.600 V (7.46 to 10.54 mV)
  and, in a second campaign, at three common modes (6.89 to 11.43 mV at
  0.550 V with 43 of 45 points valid, 6.91 to 12.09 mV at 0.600 V, 6.91 to
  12.87 mV at 0.650 V); and the extracted netlist (over 1.5 ns at 43 of 45
  points at 50 mV, no value at 0.1 mV).
- [Sibling memory characterization][sib-memory] at `d0e54c9`: all 45 points
  inside a 10 µV bracket after ±50 mV conditioning. Its short-reset control
  did not show a larger shift, and its record says that it does not support
  "no measurable memory".

The sibling numbers describe the circuit this block starts from, on another
process with the same low-voltage models, at 33.3 MHz. They are reasons to
expect difficulty. They are not results for this block.

## Use

This is the first requirement that a named user has set. The profile states
what that user, a 10-bit, 10 MS/s converter, asks at the comparator pins. Rows
1–13 keep the 8-bit yardstick of DR-0001. By that yardstick a block that meets
rows 1–13 and misses the profile still serves an 8-bit converter. It does not
serve this converter as budgeted.

The consumer gives two limits for R1, R2 and R8 because it has not yet
extracted its array. One array will have one load. Until the consumer says
which, both limits are graded and each gets its own verdict.

## Alternatives considered

- **Replace rows 4, 5 and 7–10 with R1 to R8.** Rejected. The consumer's limits
  are proposed, they depend on an array that is not extracted, and four of
  them moved within three days. Rows 6 and 9 have no counterpart in the
  request. Issue #8 forbids removing a target.
- **Tighten row 5 to 0.35 mV and row 4 to 10.7 mV.** Rejected. That makes one
  user's load-dependent pin limits the target for every use. It also changes
  the test conditions under which the baseline and the sibling are compared.
- **Answer "not adopted" until the consumer ratifies.** Rejected. The topology
  work in #5 would then choose a circuit without the only stated user need in
  view. A separate, pinned profile costs rows 1–13 nothing.
- **Adopt only R3 and R4, whose limits already match rows 7 and 8.** Rejected.
  Their conditions differ (strobe, load, history, fit range), so rows 7 and 8
  do not answer them.
- **Record R1 as unmeetable.** Rejected. Every sibling point is above it, but
  that is one circuit at one sizing on another process. Issue #8 asks for
  "unproven" where this repo has no evidence.

## Risks

- **R1** is well below anything measured on this circuit family. The sibling's
  quietest point is 0.910 mV. Larger input devices lower noise and raise
  kickback and input capacitance, which works against R5 and R9. `CLAUDE.md`
  records that no sizing tried on the sibling met 1.0 mV noise and 25 fC
  together.
- **R2** is a new risk. At 15 mV the sibling's circuit had margin. At 10.7 mV
  it has none: its largest 3σ at 0.600 V was 10.54 mV in one campaign and
  12.09 mV in another, before the mean is added.
- **R5** is sized by the consumer from 25 fC on 10.15 pF (2.46 mV). This
  circuit's baseline exceeds 25 fC at 38 of 45 points in another fixture. In
  a series source the pin also moves by the kick current times R_s while that
  current flows. The consumer's sizing counts charge only. Nothing here
  measures either effect in this source.
- The consumer's numbers may move again. Its file says that extraction must
  still establish the array load and transfer, that timing closure is open,
  and that its pins can sit between 0.447 and 0.753 V, outside the range it
  requests. Each move needs a new record here.
- The requested 20 mV common-mode step is smaller than the 21.3 mV that the
  consumer computes for its own pins.
- Three common modes and two source sizes make a profile row cost up to six
  times a row of rows 1–11.
- If the common-mode term of R8 is graded with mismatch on, it may dominate
  the sum. Nothing here measures it.
- R4 reaches down to 0.01 mV. If delay were linear in ln(overdrive), that
  decision would come about 0.58 ns (250 ps × ln 10) after the 0.1 mV one at
  the R4 limit. This is an estimate. The fitted slope does not fix the delay
  of one decade, and when the delays curve the last decade can take longer
  ([example](../grading-examples.md#time-constant-from-a-fit-r4)). A slow point
  can run out of the 3.125 ns strobe and leave R4 without a value.

## Consequences

- #24 to #27 track the benches that the profile needs. They wait on #4, #5 and
  #6 where those supply the netlist or the bench.
- #4, #5 and #6 still run against rows 1–13.
- The consumer has not been asked about the undefined items. Asking is the
  first step of the record that fixes them.
- Once merged, the profile changes only through a new record, as any part of
  the spec does. Rows 1–13 are unaffected either way.

[req]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/comparator-requirement.md
[req-filed]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/2b82d44c95c6caa6dec17799804c7deb760b7fa6/spec/comparator-requirement.md
[budget]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/error-budget.md
[adc-spec]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/3ebad8aaae919d964ac371ffc410dc006d16dfc8/spec/target-spec.md
[baseline]: ../../sim/klt-corner-verification/records/20261229-010234-6a87be4.md
[sib]: https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/README.md
[sib-memory]: https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/sim/comparator-memory/README.md
