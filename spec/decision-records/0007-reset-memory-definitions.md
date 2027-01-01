# 0007: Measurement definitions for reset memory (R7)

- **Status**: proposed
- **Date**: 2027-01-01
- **Issue**: [#25](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/25)
- **Changes spec rows**: it fixes test conditions that the SAR ADC use profile
  leaves undefined for R7: the reference history, how pin levels are set, held,
  changed and read, the decision checks, the capture time, the bracket width
  and the controls. It changes no target and no bound. The profile rows are
  themselves `proposed` ([DR-0003](0003-sar-adc-requirement-disposition.md)),
  so the classification is unclear and this record takes both reviews: EE and
  market.
- **Supersedes**: none

This record was committed before the first graded run of R7. The campaign it
governs is recorded under [`sim/reset-memory/`](../../sim/reset-memory/).

The number 0004 is claimed by two open pull requests (#30 and #32). 0006 is
left for whichever of them renumbers.

## Source

- **Requirement.** [`spec/comparator-requirement.md`][req] of
  `2AMLogic/sg13cmos5l-sar-adc` at
  `1d3a4500a5814abeda94577535379b8c8e37f38f`, `Status: proposed`. R7 reads:
  "Change in the 50 % point after a full-overdrive decision of either sign,
  one period earlier", with the basis "Incomplete reset in 3.125 ns".
- **Consumer's bench note.** [`spec/comparator-requirement-interpretation.md`][note]
  at `041685b`, `Status: proposed`, "not a decision record". It confirms the
  full-overdrive formula and says that R7 runs both signs of the preceding
  decision. Its last line leaves the reference history of R7 unanswered.
- **Question to the consumer.** [sg13cmos5l-sar-adc#34][q], filed on
  2027-01-01 before any graded run, lists the five readings marked **asked**
  below. It had no answer when the campaign was submitted. Every reading here
  is therefore this repository's own. A different answer is taken in by a new
  record and a rerun. Nothing is regraded under a rule it was not built for.
- **Open record for R5, R6 and R9.** DR-0004 of pull request #30 (proposed,
  not merged, read at `cc74cf1`) proposes the same full-overdrive voltage and
  the same way of setting a pin through `C_s`. Both are restated here, so
  this record does not depend on that one merging unchanged. That campaign
  also found the decision 64 to 152 ps earlier after a strobe one period
  before. A change of delay is not a change of threshold, and R7 is the
  threshold.

Every value made under this record is for the **schematic** netlist bound by
`sim/dut.json`, with noise and mismatch off, at the sampled common modes and
source sizes only, and against the consumer's **proposed** R8 limits.

## Definitions

### Fixture

The whole latch, `comparator_dut`. 20 µA into `ibias`. 10 fF from `dout` to
ground and 10 fF from `doutb` to ground. Each input pin connects to `C_s`, and
the far plate of `C_s` connects through `R_s` = 200 Ω to an ideal source.
`C_s` is 10.15 pF and 12 pF. Nothing else is on a pin: no helper resistor and
no switch. The pin voltage is set by initial condition to the common mode.

The clock swings from 0 to the supply with 100 ps edges, 3.125 ns between the
start of a rising ramp and the start of the next falling ramp, and 6.25 ns
between rising ramps. Each run measures the levels, both edge times, the high
time and the spacing of its own clock.

### Full overdrive

`V_FO = min(a·VDD, 2·V_CM, 2·(VDD − V_CM))`, with `a` = 0.851827: the
consumer's formula, confirmed in its note. The same value is used at both
source sizes.

### How a pin level is set, held, changed and read

- **Set and changed.** A pin moves only when its ideal source moves, as a top
  plate does when bottom plates switch. A source step reaches the pin scaled
  by `C_s/(C_s + C_in)`, so each source is trimmed: while a recorded signal
  `cal` is high the source adds the integral of (target − pin voltage), with a
  100 ps loop time constant. The trim acts through `R_s` and `C_s` and adds no
  DC path.
- **Held.** `cal` is low from 1.0 ns before each rising ramp. From there
  until the next programme step, which comes after that strobe's falling
  ramp, the source stands still. Each run records the largest `cal` and the
  span of each source over that window, for the preceding and the probed
  strobe.
- **Read (asked, point 3).** The level of a probe is `vinp − vinn` at its own
  pins at `t0`, the start of the probed rising ramp. The programmed number is
  not used. Probes are ordered by this reading.
- **What this excludes.** Every probe's pins are set again before `t0`, in
  every history. Charge that the preceding strobe leaves on the source is
  therefore not in R7. R6 counts it, and R8 adds the two.

### Programme of one probe

Each probe is its own instance of the latch and starts from the operating
point with `clk` low. `t0` is the start of its probed ramp.

| Time | Event |
|---|---|
| `t0` − 12.5 ns | S1: initialising strobe at −`V_FO`. `dout` ends low |
| `t0` − 9.375 ns | Sources step to the level of the S2 slot; trim on |
| `t0` − 7.25 ns | Trim off, sources still |
| `t0` − 6.25 ns | S2: the preceding strobe, or no pulse |
| `t0` − 3.0 ns | Sources step to the probed level; trim on |
| `t0` − 1.0 ns | Trim off, sources still |
| `t0` | S3: the probed strobe |
| `t0` + 3.12 ns | Capture |
| `t0` + 4.225 ns | The held outputs are read again, 1.0 ns after the falling ramp ends |

### Histories

| Name | S2 slot | Preceding decision |
|---|---|---|
| reference | pins at −`V_FO`, **no clock pulse** | none one period earlier. S1 ended 9.375 ns before `t0` |
| negative | pins at −`V_FO`, pulse | low, repeating S1. `dout` stays low |
| positive | pins at +`V_FO`, pulse | high. `dout` changes to high |

- **Reference (asked, point 1).** The programme of the negative history with
  the pulse one period earlier removed and nothing else changed. This is the
  pair R6 uses ("with and without a preceding strobe"), and it matches the
  requirement's basis: the first strobe after a long reset is what the
  following ones are compared with. It is one bracket, as the profile's
  formula needs.
- **Initialisation (asked, point 2).** All three histories share S1 at
  −`V_FO`. Without it the output latch has no defined state at the operating
  point. The mirrored set (S1 at +`V_FO`) is not run. With mismatch off the
  two halves of the netlist are identical, but this record does not count
  that as a measurement.
- **Output-dependent threshold (asked, point 5).** After the positive history
  the latch holds the other output than in the reference. A threshold that
  depends on the held output is counted in R7, because the converter's next
  decision sees it. The long-reset control below reports it separately.

### Decision and capture (asked, point 4)

Capture is 3.12 ns after `t0`, 5 ps before the falling ramp starts. A probe
decides **high** when `lp` ≥ 90 % and `ln` ≤ 10 % of supply inside the latch,
`dout` ≥ 90 % and `doutb` ≤ 10 % at capture, and both outputs still hold those
levels 1.0 ns after the falling ramp ends. **Low** is the mirror. Anything
else is **unresolved** and is neither. The latch nodes are part of the check
because after the negative history a low decision leaves `dout` where it was,
and only the latch shows that this strobe resolved. The time at which
`|lp − ln|` passes half the supply is recorded for every probe.

R3's 2.0 ns is not the capture time. A probe that resolves after 2.0 ns is
slow, which R3 grades. It still shows on which side of the threshold it sits.

### Qualification of a probe

From the probe's own waveforms. A failed or missing check withholds its
history at that point.

| Check | Condition |
|---|---|
| Corner applied | Temperature, supply, common mode, `C_s` and `V_FO` read back as requested |
| Initialisation | `vinp − vinn` at the start of S1's ramp within ±2 % of −`V_FO`. `dout` ≤ 10 % and `doutb` ≥ 90 % at S1's capture |
| Preceding decision (negative, positive) | `vinp − vinn` at the start of S2's ramp within ±2 % of ±`V_FO`. At S2's capture the latch nodes and both outputs show a decision of that sign |
| Sources still | `cal` is zero, and the largest and smallest value of each source agree as printed, from 1.0 ns before the ramp to the start of the falling ramp, for S2 and for S3. "As printed" is defined below |
| Pins | Each pin within 1 mV of the common mode at `t0` |
| Reset | `lp` and `ln` ≥ 90 % of supply at `t0` |

**What the source check can show.** The simulator prints a measured value to
six digits. Two extremes agree when they differ by no more than 1 nV plus 1.5
units of the sixth digit. For a source near 0.5 V that unit is 1 µV, so the
check shows a source that stepped by 1.5 µV or more and nothing finer. Below
that, the claim that a source stands still rests on how it is built: its
correction is a capacitor that only the trim current charges, and that
current is `cal` times a finite gain, with `cal` measured at exactly zero.
The differential level at the pins is read 1.0 ns before `t0` and at `t0`,
and those two readings are small numbers that print to better than 1 pV.
A measurement of each source's movement during the strobe at that resolution
needs a deck change and is not in this campaign.

### Search

Six probes per history, each on its own instance.

- **Two finders** at −20 and +20 µV programmed. They run first.
- **Four bracket probes**, one clock period later, at the estimate −2, −0.5,
  +0.5 and +2 µV.

The estimate comes from the finders. During their probed strobe the deck
tracks `lp − ln` of both and holds the two values at one instant, when the
first finder's latch common mode falls through 75 % of supply. There the latch
is still linear in its input, so the two held values extrapolate to the level
that would give zero. The estimate is held on a capacitor before the bracket
probes are programmed from it, and its span over their strobe is checked
(the two extremes agree as printed; the estimate is below 1 µV in size, so
that is finer than 1 pV wherever the check matters).

**The estimate is not evidence.** It only places four probes. A bracket is
read from decisions. A wrong estimate gives probes that all decide one way,
and then there is no bracket.

### Bracket

Order the six probes of a history by their measured level. `a` is the highest
level that decides low and `b` the lowest that decides high. The bracket
`(a, b)` is valid only if

1. at least one probe decides low and one high,
2. every low lies below every high (one transition),
3. every unresolved probe lies strictly between `a` and `b`, and
4. `b − a` ≤ **4 µV**.

Otherwise the history has no bracket, with the reason recorded, and the point
has no R7 value.

**Why 4 µV.** For a reference bracket of width `w_r` and a bracket of width
`w` after the decision, `U − L ≤ w_r + w`. At the limit that is 8 µV, 11 % of
the tighter R8 limit of 70 µV. With the inner pair resolved the widths are
1 µV and the uncertainty is 2 µV, 3 % of 70 µV. The outer pair is there for
the points where a probe 0.5 µV from the threshold does not resolve in the
strobe.

### Bounds for #26

For the reference `(a, b)` and each of the negative and positive brackets
`(c, d)`: the signed change lies in `[c − b, d − a]`, and its magnitude
between `L = max(0, c − b, a − d)` and `U = max(d − a, b − c)`. The point
reports `max(L₊, L₋)` and `max(U₊, U₋)`, each taken independently. Two equal
1 µV brackets give `L` = 0 and `U` = 1 µV, not zero.

### Controls

A point has an R7 value only if all three pass at that point.

- **Disturbance.** The positive history again, with 10 nA drawn from the
  internal node `np` of each probed instance. The current starts at the end
  of S2's falling ramp and does not switch again, so nothing moves near `t0`
  or capture. It leaves `np` below `nn` when the probed ramp starts and keeps
  the two halves unbalanced through the decision: a stated imbalance on an
  internal node. `np − nn` at `t0` is recorded. Required: `L` of this
  history against the reference is above zero and exceeds `U` of the
  undisturbed positive history by more than 4 µV, the widest bracket allowed.
- **Long reset.** The negative and the positive history with the probed
  strobe 5 periods later, so 34.375 ns of reset in place of 3.125 ns, with the
  pins stepped to the probed level at the same 3.0 ns before `t0`. Required:
  `L` against the reference is zero for both signs. A change that a long
  reset does not remove is not reset memory as the requirement's basis
  describes it. If `L` is above zero for the positive sign alone, the
  threshold depends on the held output, and the point is withheld until a
  record says how that enters R7.
- **Repeat.** The long-reset run carries the reference again. Its bracket
  and the main run's must overlap (`L` = 0). The two runs differ in transient
  length and in which instances share the time steps.

### Coverage, order and subset rule

1. `memory`: reference, negative, positive and the disturbance, at
   45 points × 2 source sizes × 3 common modes = 270 units.
2. `long`: reference and both long-reset histories, at the same 270 units.

Solver: `reltol` 1e-5, `vntol` 0.1 nV, `abstol` 1 fA, `chgtol` 1e-18 C, and a
largest time step of 10 ps, in both runs.

There is no subset. A unit that is missing, errors or fails a check is listed
with its reason and is not a pass. No histories are rerun with other levels
after the results are read. A point without a bracket stays without a value.

A value at the three common modes is not a value for the range 0.50 to
0.70 V.

## Bring-up before the graded run

Single units were run on the submitting host to make the bench work, all at
tt, 27 °C, 1.20 V, 10.15 pF and 0.600 V. They are not results and are not
recorded as such. What they changed:

- **Solver.** `reltol` 1e-6 with a 5 ps step and `reltol` 1e-5 with a 10 ps
  step gave the same three estimates within 0.001 µV and the same resolve
  times within 1 ps. The campaign uses the second.
- **Disturbance.** The first form drew 0.2 µA from `np` and stopped at `t0`.
  It moved the threshold by 0.3 µV in programmed terms, and the pin reading
  at `t0` by 8.4 µV within the last nanosecond. The cause of that pin
  movement was not established, so that form was dropped. The form above,
  a current that does not switch, was probed at 20 nA: the threshold moved by
  about −52 µV, the pins read their programme within 0.001 µV, and the
  estimate was 1.2 µV off. The campaign uses 10 nA so that the estimate
  stays closer where the shift is larger. **10 nA itself was not probed
  before the run.**
- **Long reset.** One unit of the `long` run: the reference repeated within
  0.001 µV of the `memory` run, and both long-reset brackets overlapped it.
- **Pins.** Every probe's measured differential at `t0` was within 0.001 µV
  of its programme.

A 12-unit pilot on the fleet (three corners, two cases) was submitted and
cancelled: it waited 600 s for capacity and never launched. The slow corners
were therefore not seen before the graded run.

## Changed after campaign units were read

The campaign decks were built from commit `67a5bf3` and did not change. The
grader changed twice while the campaign was running. Both changes are stated
here because they were made after results had been seen.

- **Full overdrive read-back**, before any campaign unit was read. The grader
  compared the printed `V_FO` with the formula to 1 µV. A six-digit value of
  about 1 V cannot agree that closely, so every unit was withheld. The
  comparison is now relative, one part in 10⁵. Found on a single local unit.
- **Source stillness**, after the first 90 `long` units were read. The grader
  compared the printed extremes of each source to 1 nV. One unit
  (sf, 125 °C, 1.32 V, 10.15 pF, 0.500 V, negative long-reset history) was
  withheld because a source at −1.09215 mV printed as −1.09215 and −1.09216
  mV. That is one unit of the sixth digit, not a movement the data can show.
  The same comparison passed every source near 0.5 V without being able to
  see less than 1 µV there. The rule is now the one in the table above. The
  change moved that one history from withheld to valid and changed no other
  of the 90 units. It makes the check weaker than first written, and the
  first wording claimed more than the printed values support.

Two further changes do not touch a grade. A unit with no simulation result is
now listed with the diagnostic the tool gave (for example a shard that never
launched), and the stored envelope is a reduced copy of the tool's report
(see the bench README), with the SHA-256 of the full report kept inside it.

## Alternatives considered

- **A fixed ladder of levels.** Rejected. The threshold is not known in
  advance to a few µV, and a ladder fine enough over a safe range needs many
  times the instances.
- **Bisection along one transient on one instance.** Rejected. Each probe
  would follow the previous probe's decision, so the history before S1 would
  differ from probe to probe.
- **Two batch rounds, coarse then fine.** Rejected for this campaign: the
  second round's levels would be chosen after the first was read.
- **An ideal voltage source on the pins.** Rejected. The requirement's source
  is the condition, and a simpler one needs its own equivalence evidence at
  both loads.
- **A shortened reset as the disturbance.** Rejected. The pins need about
  2 ns to be set to a fraction of a µV, so the reset cannot be cut short with
  the levels still known. The sibling's 1 ns reset showed nothing.
- **The mean of the two signs as the reference.** Rejected as the graded
  reading: it is not a history that can be run, and it hides a shift common
  to both signs. The two brackets are recorded, so it can be computed.
- **Capture at 2.0 ns.** Rejected: it would turn a slow decision into a
  threshold shift.

## Consequences

- #26 takes `max(L)` and `max(U)` per point from the campaign's
  `results.json`. Until this record is ratified they are proposed values.
- When this record is ratified, the "Not yet defined" entry of
  `target-spec.md` for the R7 history points here. This PR does not edit that
  table.
- The answer to [sg13cmos5l-sar-adc#34][q] may change a reading. That needs a
  new record and a rerun.

[req]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/comparator-requirement.md#L55
[note]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/041685ba72e512307b0f416adcf9e4e83426d60f/spec/comparator-requirement-interpretation.md
[q]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/issues/34
