# 0008: Measurement definitions for reset memory (R7)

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
- **Numbering**. The first R7 campaign cites this proposal as DR-0007.
  The [array-source bench note](0007-array-source-bench-note.md) merged
  first with that number. Renumbering the R7 proposal changes no test
  condition.

**Correction, 2027-01-02.** The [first campaign's bounds are withdrawn at
all 270 units](../../sim/reset-memory/records/20270101-214757-67a5bf3-correction.md).
It lacked the pin common mode at S1 and S2, part of the evidence for a
fresh decision and the delayed reference. The definitions below include
the corrected checks. The first version of this record preceded the run.
[The consumer's answer](#the-consumers-answer) recounts the changes made
during that run, before the omissions were found in review.

## Source

- **Requirement.** [`spec/comparator-requirement.md`][req] of
  `2AMLogic/sg13cmos5l-sar-adc` at
  `1d3a4500a5814abeda94577535379b8c8e37f38f`, `Status: proposed`. R7 reads:
  "Change in the 50 % point after a full-overdrive decision of either sign,
  one period earlier", with the basis "Incomplete reset in 3.125 ns".
- **Consumer's bench note.** [`spec/comparator-requirement-interpretation.md`][note]
  at `24cec1a`, `Status: proposed`, "not a decision record". It confirms the
  full-overdrive formula, and its section "R7: reset memory (issue #34)"
  answers the five readings marked **asked** below.
- **Question to the consumer.** [sg13cmos5l-sar-adc#34][q], filed on
  2027-01-01 before any graded run, listed the five readings marked **asked**
  below with this repository's own. The campaign was submitted at 21:48 UTC
  that day. The consumer's answer, pull request #35 of its repository, merged
  at 22:36 UTC, before any result of the campaign was posted (its first jobs
  were collected from 22:24 UTC, and its units were first described at 23:19).
  Where the answer differs from what was asked, this record follows the answer.
- **Record for R5, R6 and R9.** [DR-0006](0006-array-source-kickback-definitions.md)
  (merged in #30 while this campaign was on the fleet; it was DR-0004 of pull
  request #30, read at `cc74cf1`, when this record was first written) proposes
  the same full-overdrive voltage and the same way of setting a pin through
  `C_s`. Both are restated here, so this record does not depend on that one.
  That campaign also found the decision 64 to 152 ps earlier after a strobe one
  period before. A change of delay is not a change of threshold, and R7 is the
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
  DC path. Every probe trims from its own pin level, which is what the
  consumer asks ("trim each probe from its own starting level"): a probe of the
  positive history steps down from near `+V_FO`, one of the reference or the
  negative history steps up from near `−V_FO`.
- **Held.** `cal` is low from 1.0 ns before each rising ramp. From there
  until the next programme step, which comes after that strobe's falling
  ramp, the source stands still. Each run records the largest `cal` and the
  span of each source over that window, for the preceding and the probed
  strobe.
- **Read (asked, point 3, confirmed).** Record both pin voltages and their
  differential at the start of every rising ramp. S1 and each active S2
  use those readings to verify full overdrive at the requested common mode.
  Order the probes by `vinp − vinn` at their own pins at `t0`, the start of
  the probed rising ramp.
- **What this excludes.** Every probe's pins are set again before `t0`, in
  every history. Charge that the preceding strobe leaves on the source is
  therefore not in R7. R6 counts it, and R8 adds the two.

### Programme of one probe

Each probe is its own instance of the latch and starts from the operating
point with `clk` low. `t0` is the start of its probed ramp.

| Time | Event |
|---|---|
| `t0` − 12.5 ns | S1: initialising strobe at −`V_FO`. `dout` ends low |
| `t0` − 9.375 ns | S1 starts falling |
| `t0` − 9.25 ns | Sources step to the level of the S2 slot, trim on |
| `t0` − 7.25 ns | Trim off, sources still |
| `t0` − 6.25 ns | S2: the preceding strobe, or no pulse |
| `t0` − 3.0 ns | Sources step to the probed level; trim on |
| `t0` − 1.0 ns | Trim off, sources still |
| `t0` | S3: the probed strobe |
| `t0` + 3.12 ns | Capture |
| `t0` + 4.225 ns | The held outputs are read again, 1.0 ns after the falling ramp ends |

The S1 slot trims from 0.2 ns after the start, 2.925 ns before its ramp, and
not the 3.0 ns of the other slots. The pins start at the common mode, so that
trim has less to move; the initialising level is checked at every probe.

### Histories

| Name | S2 slot | Preceding decision |
|---|---|---|
| reference | pins at −`V_FO`, **no clock pulse** | none one period earlier. S1 ended 9.375 ns before `t0` |
| negative | pins at −`V_FO`, pulse | low, repeating S1. `dout` stays low |
| positive | pins at +`V_FO`, pulse | high. `dout` changes to high |

- **Reference (asked, point 1; confirmed as the consumer's convention).** The
  programme of the negative history with the pulse one period earlier removed
  and nothing else changed: the sources are trimmed again in the empty slot,
  at the level `−V_FO`. This is the pair R6 uses ("with and without a
  preceding strobe"), and it matches the requirement's basis: the first strobe
  after a long reset is what the following ones are compared with. It is one
  bracket, as the profile's formula needs.
- **Initialisation (asked, point 2; confirmed).** All three histories share S1
  at −`V_FO`. Without it the output latch has no defined state at the operating
  point. The mirrored set (S1 at +`V_FO`) is not run. With mismatch off the
  two halves of the netlist are identical, but this record does not count that
  as a measurement.
- **Output-dependent threshold (asked, point 5; answered: counted).** After
  the positive history the latch holds the other output than in the reference.
  A threshold that depends on the held output is counted in R7, because the
  converter's next decision sees it. The consumer's answer makes this a
  requirement of R7: the full nominal change enters R7 and R8, whatever a long
  reset does to it. The long-reset run below reports that dependence and does
  not gate on it.

### Decision and capture (asked, point 4; confirmed, with one difference)

Capture is 3.12 ns after `t0`, 5 ps before the falling ramp starts. The
consumer's convention is the start of the falling ramp itself, `t0` + 3.125 ns.
The decks were built before the answer and measure at 3.12 ns; the clock has
not moved in those 5 ps, and a probe that has not reached the rails at 3.12 ns
is withheld as unresolved, never counted as resolved, so the earlier instant
can only make a bracket wider. A probe decides **high** when `lp` ≥ 90 % and
`ln` ≤ 10 % of supply inside the latch, `dout` ≥ 90 % and `doutb` ≤ 10 % at
capture, and both outputs still hold those levels 1.0 ns after the falling
ramp ends. **Low** is the mirror. Anything else is **unresolved** and is
neither. The latch nodes are part of the check because after the negative
history a low decision leaves `dout` where it was, and only the latch shows
that this strobe resolved. The time at which `|lp − ln|` passes half the
supply is recorded for every probe.

R3's 2.0 ns is not the capture time. A probe that resolves after 2.0 ns is
slow, which R3 grades. It still shows on which side of the threshold it sits.

**A fresh decision.** The consumer asks for three readings at each of S2 and
S3, so that a held or an unresolved probe cannot supply a bracket endpoint:

1. At S1 capture `lp` and `dout` must be low and `ln` and `doutb` high.
   At S2 capture, when present, all four must show the programmed sign.
2. At the start of each subsequent rising ramp both outputs must still
   hold the previous decision and both latch nodes must have returned to
   ≥ 90 % of supply. This retains a stricter precharge check than the
   consumer's > 10 %. The reference goes directly from S1 to S3.
3. At the new capture all four nodes must show the same decision under the
   90/10 % rule. The S3 outputs must also pass the later hold check.

For example, a negative S2 repeats S1. Even with unchanged outputs, `lp`
must be low at S1 capture, high before S2 and low again at S2 capture.
Seeing it reset at S3 alone cannot establish this sequence.

### Qualification of a probe

From the probe's own waveforms. A failed or missing check withholds its
history at that point.

| Check | Condition |
|---|---|
| Corner applied | Temperature, supply, common mode, `C_s` and `V_FO` read back as requested |
| Initialisation | `vinp − vinn` at the start of S1's ramp within ±2 % of −`V_FO`. Both latch nodes and both outputs show a low decision at S1 capture |
| Preceding decision (negative, positive) | `vinp − vinn` at the start of S2's ramp within ±2 % of ±`V_FO`. At S2's capture the latch nodes and both outputs show a decision of that sign |
| Outputs hold | Both outputs show S1's decision before S2 when present. At `t0` both show S2's decision, or S1's in the reference |
| Sources still | `cal` is zero, and the largest and smallest value of each source agree as printed, from 1.0 ns before the ramp to the start of the falling ramp, for S2 and for S3. "As printed" is defined below |
| Pins | At S1 and each active S2 the mean of the two pins is within 1 mV of `V_CM` and each pin is within the rails as defined below. At `t0` each pin is within 1 mV of `V_CM` |
| Reset | `lp` and `ln` ≥ 90 % of supply before S2 when present and at `t0` |

**Pin tolerances.** The [consumer][note] asks for the actual levels at
every rise. An equal shift of both pins leaves the differential unchanged.
The 1 mV limit on their mean at S1 and S2 extends the common-mode tolerance
at `t0` to the conditioning strobes. The 2 % full-overdrive check applies
to S1 and each active S2. At every rise, including S3, the difference of
the two printed voltages must agree with the direct differential reading
within the sum of one last printed digit per reading. Order probes by the
direct differential at S3. Both pins can print as 0.600000 V even when
their differential is 0.5 µV.

The full-overdrive formula targets ground or `VDD` on one pin at four of
the nine supply and common-mode pairs. At S1 and each active S2, require
each printed pin voltage to lie in **[−10 µV, `VDD` + 10 µV]**, inclusive.
The 1 mV common-mode and 2 % differential checks apply independently.

The [schematic bench check](https://github.com/2AMLogic/sg13cmos5l-comparator/pull/37#issuecomment-8299532064)
at ff, 125 °C, 1.32 V, 10.15 pF and `V_CM` = 0.500 V gave −2.97304 µV
and 0.999995 V at S1 for targets of 0 and 1 V. The grounded pin reached
−2.73 µV at S2. The trim stops 1 ns before the rise, and the solver's
`vntol` does not bound the pin's settling error. A 10 µV allowance at
both rails covers these residuals and equals one printed step at the
upper rail. It applies only at the sampled rises and says nothing about
excursions between readings.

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
3. every unresolved probe lies strictly between `a` and `b`.

A **graded** bracket, one whose uncertainty enters R8, must also satisfy

4. `b − a` ≤ **4 µV**.

The graded brackets are the reference, negative and positive of the nominal
run, and the nominal repeat in the long run. A missing graded bracket
leaves the point without an R7 value and the record gives the reason.
The three delayed histories (`lref`, `lneg`, `lpos`) require conditions 1
to 3 at any width. Their full intervals enter only the long-reset diagnostic.

**Why 4 µV.** For a reference bracket of width `w_r` and a bracket of width
`w` after the decision, `U − L ≤ w_r + w`. At the limit that is 8 µV, 11 % of
the tighter R8 limit of 70 µV. With the inner pair resolved the widths are
1 µV and the uncertainty is 2 µV, 3 % of 70 µV. The outer pair is there for
the points where a probe 0.5 µV from the threshold does not resolve in the
strobe.

**The disturbance is not graded.** Its interval only has to bound a shift, to
show that the bench sees one, so conditions 1 to 3 apply to it and 4 does not.
The consumer's answer says the same: a wider interval with valid endpoints can
still bound a shift, and what it cannot do is enter R8, which the disturbed
shift does not. The interval's width is reported, and a unit that passes the
control on an interval wider than 4 µV is marked in the record and in
`results.json`.

### Bounds for #26

For the reference `(a, b)` and each of the negative and positive brackets
`(c, d)`: the signed change lies in `[c − b, d − a]`, and its magnitude
between `L = max(0, c − b, a − d)` and `U = max(d − a, b − c)`. The point
reports `max(L₊, L₋)` and `max(U₊, U₋)`, each taken independently. Two equal
1 µV brackets give `L` = 0 and `U` = 1 µV, not zero.

### Controls

- **Disturbance (gates).** The positive history again, with 150 µA drawn from
  the internal node `np` of each probed instance **during reset only**. The
  current turns on 0.3 ns before `t0`, after the trim has stopped, and ramps
  to zero over the last 10 ps of reset. It is zero from `t0` on, so the
  decision runs under the same conditions as in the undisturbed history and
  only state left by the reset can move the threshold. Each probe records the
  gate during the reset and its maximum from `t0` to the hold reading, and
  `np` and `nn` just before the release and at `t0`. Required of every probe:
  the gate at full level during the reset and zero in the probed strobe, each
  within 10⁻⁶ of full scale, and `np` below `nn` at both instants by more than
  the printed resolution.
  - **Level.** The release drives current through `R_s` and moves the pins at
    `t0` itself, by 5.9 and 7.5 mV in the two scratch decks below. This history is
    therefore ordered by the pin differential at `t0` − 1.0 ns, after the trim
    and before the current, and its pin checks use that instant. Read at `t0`,
    the transient would pass for a threshold shift.
  - **Levels probed.** The four bracket probes sit at 1.5, 1.2, 0.8 and 0.5
    times the estimate, because the shift differs by more than an order of
    magnitude between corners.
  - **Gate.** One resolved transition (bracket conditions 1 to 3, any width),
    `L` against the reference above zero, and that `L` above `U` of the
    undisturbed positive history by more than 4 µV, the widest graded bracket
    allowed. Otherwise the point has no R7 value. A current that acts during
    the decision fails the probe whatever shift it produces.
- **Long reset (diagnostic, does not gate).** Delay S3 and its trim by five
  periods (31.25 ns) in all three histories, `lref`, `lneg` and `lpos`.
  Keep S1 and the S2 slot fixed, including the missing pulse for `lref`.
  S1 is then 43.75 ns old in all three histories. The conditioned reset
  lasts 34.375 ns. Each probe trims from 3.0 to 1.0 ns before its own rise.
  For each sign report the signed change against the delayed
  reference, its `L` and `U`, and the nominal signed change minus the
  long-reset signed change (`long_removed` in `results.json`). A nominal
  shift of [−6, −4] µV and a delayed shift of [−11, −9] µV give a positive
  difference of [3, 7] µV even though the magnitude increased.
  The consumer's answer is that a shift which survives the long reset is R7 too,
  since the converter's next decision sees it, so a persistent shift does not
  withhold the point. A failed bracket for a delayed history leaves that
  sign without a diagnostic. A failed `lref` bracket removes both diagnostics.
- **Repeat (a check on the fixture, gates).** The long run also carries
  `ref` at the nominal S1 age of 12.5 ns. Its bracket and the main run's
  must overlap (`L` = 0). The two runs differ in transient length and in
  which instances share the time
  steps, so a reference that moved between them would put the nominal brackets
  in doubt. The check is this repository's own; the consumer's answer does not
  mention it. When the nominal repeat has no valid graded bracket the
  check cannot be made, and the point is withheld for that.

### Coverage, order and subset rule

1. `memory`: reference, negative, positive and the disturbance, at
   45 points × 2 source sizes × 3 common modes = 270 units.
2. `long`: nominal repeat, delayed reference and both long-reset histories,
   at the same 270 units.

Solver: `reltol` 1e-5, `vntol` 0.1 nV, `abstol` 1 fA, `chgtol` 1e-18 C, and a
largest time step of 10 ps, in both runs.

Grade only the production grid and the generated measurement definitions.
Verify batch execution, the bound netlist, worker PDK stamp and exact corner
assignment, including jobs collected before a resume. Require a successful
corner, exit code zero, no error diagnostics and finite readings. Only the
optional timing crossings (`tres` and `ttrk`) can be null. A finite mid-rail
reading is an unresolved decision. Missing evidence cannot count as one.
List each missing or failed unit with its reason. No histories are rerun
with other levels after the results are read.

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
  before the run.** This form is
  [superseded](#disturbance-revised-after-review-2027-01-02).
- **Long reset.** One unit of the `long` run: the reference repeated within
  0.001 µV of the `memory` run, and both long-reset brackets overlapped it.
- **Pins.** Every probe's measured differential at `t0` was within 0.001 µV
  of its programme.

A 12-unit pilot on the fleet (three corners, two cases) was submitted and
cancelled: it waited 600 s for capacity and never launched. The slow corners
were therefore not seen before the graded run.

## Disturbance revised after review, 2027-01-02

The 10 nA form above stayed on through the decision. The
[review of `da433d3`](https://github.com/2AMLogic/sg13cmos5l-comparator/pull/37)
applied the same current only after the probed rise and the control still
passed, by 28.7 µV. Removed by `t0`, it moved nothing. That form shows that
the bench sees an offset in the decision, not that it sees state carried
through reset. It is replaced by the reset-only current defined under
[Controls](#controls).

The new current was sized on reduced scratch decks: one strobe, pins set by
initial condition, levels of ±20 µV, and the threshold extrapolated from
`lp − ln`. They are bench design checks, not R7 results. All ramps are 10 ps.

| Corner | Current | `reltol` | `np − nn` at `t0` | Pin differential at `t0` | Programmed threshold, less the reference |
|---|---:|---:|---:|---:|---:|
| ff, 125 °C, 1.32 V, 12 pF, 0.500 V | 150 µA | 3e-5 | −43.4 mV | 5.88 mV | −23.1 µV |
| ff, 125 °C, 1.32 V, 12 pF, 0.500 V | 200 µA | 1e-5 | −59.1 mV | 7.95 mV | −32.2 µV |
| ss, −40 °C, 1.08 V, 10.15 pF, 0.700 V | 150 µA | 1e-4 | −101 mV | 7.52 mV | −814 µV |
| ss, −40 °C, 1.08 V, 10.15 pF, 0.700 V | 200 µA | 1e-4 | −153 mV | 10.6 mV | −1322 µV |

200 µA was dropped because probes above the estimate at the slow corner would
approach or pass the 1 mV pin limit. **The full bench has not been run with
this disturbance**, and only these two corners were probed. Run a single unit
at each before the campaign. A corner where the estimate misses gives no
bracket and is withheld.

## The consumer's answer

The table describes the original grader at `b8f7246`. The campaign used the
decks built from `67a5bf3`. The grader changed after 162 `memory` units and
135 `long` units had been read on a scratch copy. The initial interpretation
missed checks in the consumer's note. The correction above
supersedes the historical counts and requires new measurements.

| Point | Asked | Consumer's answer | Taken as | Units moved |
|---|---|---|---|---|
| 1 Reference | No pulse, `−V_FO` held through the empty slot | Confirmed, as a convention; one reference for both signs; each history trims its own probe | Already so | 0 |
| 2 Initial state | `S1` at `−V_FO` | Three readings for a fresh decision | Only `dout` checked before S3, reset checked at S3 only | 0 under that incomplete check |
| 3 Measured input | `vinp − vinn` at the pins at `t0` | Confirmed | Already so | 0 |
| 4 Capture | 3.12 ns after `t0` | `t0` + 3.125 ns, with the fresh-decision readings | Kept at 3.12 ns (see above) | 0 |
| 5 Held state | Long reset must leave no change; a persistent shift withholds | A shift that survives a long reset is R7 and is counted; long reset is a diagnostic; only the disturbed control gates | Long reset reported, not gating; the repeat check kept as this repository's own | 2: `tt/−40/1.08` at both source sizes, 0.500 V, whose long-reset brackets were 22 µV wide while the nominal ones were graded |
| Width | 4 µV for every bracket | 4 µV for the three graded brackets; a wider interval with valid endpoints still bounds a shift for diagnosis and does not enter R8 | The disturbance's interval is open in width | 11: all at 0.500 V and 1.20 V at 125 °C or 1.32 V, where the disturbed interval is 9 to 17 µV wide with every probe resolved and one transition |

On the 108 of those units that had both runs, the original grader reported
91 values before those changes and 104 afterwards. Its long-reset
comparison mixed two different S1 ages, so it cannot establish what the
long reset removed.

**Why this is not a rule fitted to results.** The consumer wrote its answer
from the campaign's design, before any result of it was posted, and the note
says "No comparator was simulated". The two changes that moved units make the
control rules what the consumer wrote: one drops a gate the consumer rejects,
the other moves the width limit from a diagnostic to the brackets whose width
is an uncertainty in R8. The archived `results.withdrawn.json` preserves
those flags and comparisons for audit only.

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
  to both signs. The two brackets are recorded, so it can be computed. The
  consumer rejects it too.
- **Capture at 2.0 ns.** Rejected: it would turn a slow decision into a
  threshold shift.
- **A current that stays on through the decision.** Rejected after review: it
  passes on an offset applied during the decision alone.
- **Other levels or current for the first campaign.** Rejected: they would be
  chosen after its results were read, and need a new `memory` run. The revised
  disturbance applies to the new campaign only.

## Consequences

- #26 can take `max(L)` and `max(U)` only for qualified units of a new
  campaign. The first campaign supplies no R7 term at any point. A null
  bound cannot be treated as zero.
- When this record is ratified, the "Not yet defined" entry of
  `target-spec.md` for the R7 history points here. This PR does not edit that
  table.
- A change to the consumer's answer needs a new record and a rerun.

[req]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/comparator-requirement.md#L55
[note]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/24cec1a5654327316eee6c564541b08a4cc5fe77/spec/comparator-requirement-interpretation.md
[q]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/issues/34
