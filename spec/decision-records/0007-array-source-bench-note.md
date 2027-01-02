# 0007: Array-source measurements under the consumer's bench note (R5, R6, R9)

- **Status**: proposed
- **Date**: 2027-01-02
- **Issue**: [#31](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/31)
- **Changes spec rows**: it fixes test conditions for R5, R6 and R9 that the
  SAR ADC use profile leaves undefined, for runs made after
  [DR-0006](0006-array-source-kickback-definitions.md). It changes no target
  and no bound: 2.4 mV, 100 fF and the 80 / 70 µV of the R8 sum stay as the
  consumer proposed them. The profile rows are `proposed` (DR-0003), so the
  classification is unclear and this record takes both reviews: EE and market.
- **Supersedes**: none. DR-0006 still governs the first campaign
  (`20270101-182110-83d5164`). This record governs the campaigns built by
  `sim/kltsim/array_note.py`.

This record was committed before any unit of the second campaign ran. One
local run at the nominal point, outside any campaign, was used to choose the
R9 timing. Its figures are under [R9](#r9-input-capacitance).

## Source

- **Requirement.** [`spec/comparator-requirement.md`][req] of
  `2AMLogic/sg13cmos5l-sar-adc` at `1d3a4500a5814abeda94577535379b8c8e37f38f`,
  `Status: proposed`. The limits come from here.
- **DR-0006.** The source, the trim, the clock, the programme, the
  qualification table and the control are kept except where this record says
  otherwise.
- **The consumer's note.** [`spec/comparator-requirement-interpretation.md`][note]
  at `041685ba72e512307b0f416adcf9e4e83426d60f`, `Status: proposed`, "not a
  decision record". It answers the five readings of DR-0006 and adds three
  measurements. A later version of the note changes nothing here without a
  new record.

Every verdict made under this record is against a **proposed** limit, at the
sampled conditions and on the DUT named in the campaign's own decks.

## What is adopted and what is declined

| Point of the note | Here | Why |
|---|---|---|
| Full overdrive `min(a·VDD, 2c, 2(VDD − c))`, `a` = 0.851827, the same at both source sizes | **Adopted**, as the graded history | It is DR-0006's formula |
| First DAC step `a·VDD/2` beside full overdrive, no verdict | **Adopted at every point** for R5 and R6 | R5 missed at all 270 points of the first campaign, so "wherever a row misses" is everywhere |
| R5 window: start of the rising ramp to the later output crossing `VDD/2` | **Adopted** | Unchanged from DR-0006 |
| R5 reference: each pin's own voltage at the start of the ramp | **Adopted** | A setting error is then not graded as disturbance. DR-0006 used the programmed level |
| R5 reads the pin, resistor drop included | **Adopted** | Unchanged |
| R5: record the node between `C_s` and `R_s` to show the split | **Declined** for this campaign | The peak charge in the window is reported, so the charge part `q/C_s` can be set beside the pin peak. The split is not graded |
| R6 pair differs only in the strobe one period earlier; source calibrated on the run without it | **Adopted** | Unchanged from DR-0006 |
| R6 for both signs of the next trial, each after full overdrive of the other sign | **Adopted** | DR-0006 ran the positive next trial only |
| R6 reading 2.0 ns after the 50 % point; the reading at the start of the ramp beside it | **Adopted** | Unchanged |
| R6 run with the earlier strobe shows a fresh decision of the other sign there; its pin level at the next rise is not a qualification | **Adopted** | See [R6](#r6-residue-at-the-next-decision) for how "fresh" is shown |
| A next decision that differs between the two runs is reported, not dropped | **Adopted** | DR-0006 withheld such a pair |
| Only the ±0.1 mV readings enter R8, the larger magnitude of the two signs | **Adopted** | DR-0006 proposed the larger of 0.1 mV and 100 mV |
| R9 with the clock low, after strobes at 160 MHz, `ΔV` the pin's own step, both motions | **Adopted** | Unchanged |
| R9 read "once the current into the pin has died away" | **Declined as written**; replaced by finite checks | The current does not die away on this time scale. See [Departures](#departures-from-the-note) |
| R9 same-direction sweep split at the common mode at 0.500 and 0.700 V | **Adopted** | DR-0006 graded the whole sweep |
| Time from the last fall to each endpoint stated | **Adopted** | Below |

## Definitions

### DUT and coverage

- **DUT.** The netlist that `sim/dut.json` binds when the campaign is built:
  the per-finger schematic of [DR-0005](0005-finger-and-junction-netlist.md),
  `design/comparator.fingers.spice`, with 20 µA into `ibias`. The record of a
  campaign takes the DUT name and hash from that campaign's decks.
- **Mismatch off.** The decks load the plain corner sections. No statistical
  section and no seed.
- **Fixture.** The 160 MHz fixture of the profile: each pin to `C_s`, then
  200 Ω, then an ideal source; 10 fF on each output; 100 ps clock edges.
- **Grid.** 5 process corners × −40, 27, 125 °C × 1.08, 1.20, 1.32 V = 45
  combinations, × 10.15 and 12 pF × 0.500, 0.600 and 0.700 V = 270 points.
- A pass at the three common modes is not a pass for the range between them.

### Histories

| History | Differential before the next trial | Verdict |
|---|---|---|
| Full overdrive | `V_FS = min(a·VDD, 2c, 2(VDD − c))` | graded |
| First step | `V_1 = a·VDD/2`: 0.460, 0.511, 0.562 V at 1.08, 1.20, 1.32 V | none |

The first step is never held by a rail on this grid. Every R5 and R6 run
exists once for each history. Nothing measured after the first step has a
verdict, enters R8 or replaces a graded value.

### R5, peak disturbance

- **Runs.** +0.1 mV and +100 mV, each after S1 and S2 at the negative history.
  The mirrored polarity is not run for R5: the note asks both signs for R3 and
  R6 only.
- **Reference.** Each pin's own voltage at `t0`, the start of the graded ramp.
  A hold circuit follows the pin with a 10 ps lag until `t0` and keeps the
  value. It reads the pin in an expression and has no terminal on it.
- **Window.** `t0` to the later of the two outputs crossing `VDD/2`.
- **Result.** For each pin, the largest `|v_pin(t) − v_pin(t0)|` in the
  window, read at the pin, so `i·R_s` is in it. The signed peak of the charge
  the DUT pushes out of the pin in the same window is reported.
- **Verdict.** At each level the larger pin against 2.4 mV, after full
  overdrive. The row is met at a point only if both levels pass.
- **Checks.** Those of DR-0006's qualification table: corner applied, the pin
  differential at `t0` within ±2 % of the programme, fresh decision, correct
  decision before the falling ramp starts, drive off, initialisation,
  preceding decision. A failed or missing check withholds the verdict.
- **Also reported, not graded.** The pin's distance from its programmed level
  at `t0`; the peaks over the whole evaluation phase; the peak in the 1 ns
  after the falling ramp starts; all of it again after the first step.

### R6, residue at the next decision

- **Runs.** For each sign `s` of the next trial and each level (0.1 mV,
  100 mV): one pair after history `−s·V`. The two arms of a pair hang on one
  pair of ideal sources. The arm "without" has S1 and S3 on its clock and its
  sources are trimmed on its own pins. The arm "with" has S1, S2 and S3 and is
  never trimmed. Four pairs after full overdrive, four after the first step.
- **The arms agree before the earlier strobe.** `vinp − vinn` of the two arms
  within 1 µV of each other at the start of S2's ramp.
- **The earlier strobe makes a fresh decision of sign `−s`.** The outputs
  cannot show it: both arms hold `−s` from S1 on, so S2 decides `−s` with the
  outputs already there. It is shown on the latch nodes of the "with" arm:
  both `lp` and `ln` ≥ 90 % of the supply at the start of S2's ramp (reset),
  and 3.1 ns into S2 the node of sign `−s` ≤ 10 % and the other ≥ 90 %
  (`lp` low for a negative decision, `ln` for a positive one). The pin
  differential at the start of S2's ramp is within ±2 % of `−s·V`.
- **±2 % at the next input.** Applied to the arm without the earlier strobe
  only. The other arm's departure from the programme at `t0` is reported.
- **Both arms.** Corner applied, initialisation, the output of sign `s` low
  before `t0`, drive off. The arm "without" must also decide correctly before
  the falling ramp starts.
- **The next decision of the arm "with".** Its sign is read on the latch
  nodes at `t0` + 3.12 ns and its time on the outputs. A decision of the
  other sign, or none, is reported as a changed decision. It does not remove
  the reading.
- **Reading.** `vinp − vinn` of each arm at `t0` + 2.05 ns (2.0 ns after the
  50 % point of the rise) and the signed difference, with minus without, in
  µV. The same difference at `t0` is a diagnostic.

### The R8 input (for #26)

At each point, from the two 0.1 mV pairs after full overdrive: the reading of
larger magnitude, kept with its sign. If either sign is missing or fails a
check, the point has no term. A ±100 mV reading of larger magnitude is
listed separately. No 100 mV reading and no first-step reading enters the
term. R6 has no limit of its own and gets no verdict here.

### R9, input capacitance

- **State.** Clock low, after S1 to S3 at 160 MHz with 100 mV applied. No
  clock edge after the last fall.
- **Why the timing changed.** One local run at `tt`, 27 °C, 1.20 V, 10.15 pF,
  0.600 V on the per-finger DUT, with no source step after the last fall,
  read the current from the fixture into `vinp`:

  | After the last falling ramp ends (ns) | 2.15 | 3 | 5 | 6 | 8 | 10 | 20 | 40 |
  |---|---|---|---|---|---|---|---|---|
  | Current (nA) | 118.7 | 80.5 | 45.6 | 37.4 | 27.5 | 21.7 | 10.5 | 5.1 |

  It falls about as 1/t (current × time is 0.26 to 0.21 fC) while the `tail`
  node rises from 0.42 to 0.51 V. DR-0006's first endpoint was at 2.15 ns,
  where this current alone reads 1.19 fF against its 1 fF check.
- **Endpoints.** Ten readings E0 to E9, 1 ns apart, at 24 to 33 ns. E1 is
  6.15 ns after the last falling ramp ends (18.85 ns) and E8 is 13.15 ns
  after it. Each source step is a 0.1 ns ramp that starts 0.1 ns after a
  reading, so a reading is 0.8 ns after its ramp.

  | Interval | Step | `vinp` | `vinn` |
  |---|---|---|---|
  | E0–E1 | none (drift) | c + 50 mV | c − 50 mV |
  | E1–E2, E2–E3 | opposite directions, there and back | to c − 50, to c + 50 | to c + 50, to c − 50 |
  | E3–E4 | `vinn` alone, not read | c + 50 | to c + 50 |
  | E4–E5, E5–E6 | same direction, down in two halves | to c, to c − 50 | to c, to c − 50 |
  | E6–E7, E7–E8 | same direction, up in two halves | to c, to c + 50 | to c, to c + 50 |
  | E8–E9 | none (drift) | | |

- **Spans.** For each pin: the opposite-direction sweep (100 mV, 1 ns), the
  whole same-direction sweep (100 mV, 2 ns, E4 to E6 and E6 to E8), its upper
  half (c to c + 50 mV) and its lower half (c − 50 mV to c), each 50 mV in
  1 ns. Levels are nominal: the pin's own change is what divides the charge.
- **Result.** For each pin, span and direction: the pin's own `ΔV`, the
  charge `ΔQ` into the pin between the two readings, and `ΔQ/ΔV`. The value
  of a span is the mean of its two directions, which cancels a steady drift.
- **Settling, each direction.** The same `ΔQ/ΔV` from samples 0.4 ns earlier
  at both ends must differ by ≤ 1 fF (0.4 against 0.8 ns of dwell). The larger
  endpoint current × the interval between the two readings ÷ `|ΔV|` must be
  ≤ 1 fF. These are DR-0006's checks with the actual span and interval.
- **Drift allowance.** The larger of the charges that move in E0–E1 and
  E8–E9, × the span's interval in ns, ÷ the smaller `|ΔV|` of its two
  directions.
- **Margin of a value.** Its drift allowance plus the largest of its four
  settling figures.
- **Eligible values.** The opposite-direction sweep at every common mode. At
  0.600 V the whole same-direction sweep. At 0.500 V its upper half (0.500 to
  0.550 V) and at 0.700 V its lower half (0.650 to 0.700 V). The other half
  (0.450 to 0.500 V, 0.700 to 0.750 V) is reported without a verdict, and so
  are the halves at 0.600 V and the whole sweep at 0.500 and 0.700 V.
- **Verdict.** If the arm did not decide at S3, or any eligible value has a
  missing reading, a zero span or a failed settling check: no verdict.
  Otherwise pass if every eligible value plus its margin is ≤ 100 fF, miss if
  any eligible value minus its margin is > 100 fF, else no verdict. The
  largest eligible value over both pins and both motions is the graded figure.
- The checks test convergence over a finite interval. They cannot rule out a
  slower transfer of charge.

### Control

A stand-in replaces every DUT. It keeps every measurement card: it has two
nodes that stand for the latch nodes. Tolerance 1 % on every expected value.
One process and temperature, three supplies, six source and common-mode
cases: 18 units for each of the two decks.

- **R5 and R6.** An arm with next-trial sign `s` after full overdrive gets
  `+s·30 µA` into `vinp` and `−s·20 µA` into `vinn` for 1 ns from `t0`. An arm
  after the first step gets half of that. Each "with" arm gets a tenth of its
  own pulse at S2. Expected per pin: charge `I × 1 ns`, peak change
  `I·R_s + I × 0.9995 ns / C_s`. Expected R6: `±5 fC/C_s` after full overdrive
  (492.6 µV at 10.15 pF, 416.7 µV at 12 pF) and `±2.5 fC/C_s` after the first
  step, the sign being that of the next trial. So each sign and each history
  has its own expected value. The ±2 % check must flag every 0.1 mV "with" arm
  and no 100 mV one.
- **R9, linear.** 50 fF on `vinp` and 80 fF on `vinn`: every span reads that.
- **R9, split.** `vinp` has 40 fF below the common mode and 140 fF above it;
  `vinn` the reverse. Both whole sweeps read 90 fF. Expected verdict: **miss**
  at 0.500 V (`vinp`, upper half) and at 0.700 V (`vinn`, lower half), pass at
  0.600 V. The expected value of each span comes from charge conservation on
  the pin, which is not exactly at the common mode when the sweep turns.
- **R9, unsettled.** 200 fF behind 50 kΩ (10 ns) on `vinp`, beside 50 fF. The
  expected outcome is **no verdict**, by a failed settling check.
- A failed or missing control invalidates the row it checks at every point of
  that source size and common mode: R5 and R6 for the first deck, R9 for the
  second.

### Coverage, order and the time-step rule

1. This record, then the bench, then one local unit of each deck at the
   nominal point. The R9 timing is shown there before the grid is submitted.
2. `array_control` and `array_r9_control`: 18 units each.
3. `array` (R5, R6) and `array_r9`: 270 units each. These are graded.
4. `array_halfstep` and `array_r9_halfstep`: the same at half the maximum
   time step.

There is no subset. A unit that is missing or errors is listed and is not a
pass. A verdict that differs between the two time steps is withdrawn. The
largest change of each quantity is reported as its numerical tolerance. The
R8 input has no verdict to withdraw: its change is reported.

**Clarification (2027-01-02, after the campaign).** The time-step check
compares the magnitude of the R8 input. When the two readings mirror each
other, rounding can switch which trial supplies the signed term. The data
retain that sign and both individual R6 readings.

## Departures from the note

These are this record's choices. A result under them is not a result under
the note as written.

- **R9 is not read "once the current has died away".** At the nominal point
  the current is still 5 nA 40 ns after the fall. The readings start 6.15 ns
  after it and carry the finite checks and the margin above. The choice of
  6.15 ns puts the endpoint figure near half its 1 fF tolerance at the nominal
  point. It is not derived from the requirement.
- **R9 is not the reset state of the running converter.** The converter's
  clock is low for 3.025 ns between edges. Here it has been low for 6 to 13 ns
  when the spans are read, so the input pair sits between its running state
  and its DC state. DR-0006 rejected the DC state because it reads low.

  **Correction (2027-01-02, after the campaign).** The original text
  (`52e5915`) ruled out any settled reading within the low phase. With the
  1 ns intervals and 0.4/0.8 ns dwells chosen here, E1 to E8 span 7 ns.
  The earlier nominal endpoint at 2.15 ns failed the 1 fF check at 1.19 fF.
  A [review probe](https://github.com/2AMLogic/sg13cmos5l-comparator/pull/39#issuecomment-8298124568)
  at the nominal point took opposite-direction readings 1.80, 2.35 and
  2.90 ns after the fall. With 0.55 ns intervals and 0.25/0.45 ns dwells,
  the largest endpoint figure was 0.81 fF and the largest dwell change
  was 0.103 fF. Both checks passed within the low phase for that motion at
  that point. The campaign timing and verdicts stand.
- **R9 value is the mean of two directions.** The note takes `ΔQ` of one
  traverse. Each direction is reported.
- **R9 split point.** The sources turn at the common mode. The pins turn
  within `C_in/(C_s + C_in)` of 50 mV of it. The pin voltages are recorded.
- **R5 runs one sign of the next trial.**
- **The first step is run at every point**, not only where a row misses.

## Alternatives considered

- **Keep DR-0006's R9 timing and withhold every point.** Rejected: it
  measures nothing, and the note asks for the time from the fall to be chosen
  and stated.
- **Subtract a fitted 1/t drift from R9.** Rejected: the fit would be a model
  of this DUT inside the measurement. The mean of two directions and the
  margin need none.
- **Grade R9 on the larger direction.** Not chosen: a single traverse carries
  the drift. Both directions are in the data.
- **One deck for everything.** Rejected for cost: 21 DUT instances over the
  longer R9 run. R5 and R6 share one deck so that they see the same sources
  and step; R9 has its own.
- **Drop the ±100 mV pairs after the first step.** Rejected: the comparison
  of histories would then be missing where the first campaign's readings were
  largest.

## Consequences

- The first campaign and its three records stand as they are. Its R9
  verdicts stay withdrawn.
- #26 takes the R8 input from the campaign's `results.json`
  (`r8_input_uv`), and only where it is not `null`.
- This record is `proposed`. Verdicts made under it are proposed too.
- `target-spec.md` is not edited here.

[req]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/comparator-requirement.md#L14-L57
[note]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/041685ba72e512307b0f416adcf9e4e83426d60f/spec/comparator-requirement-interpretation.md
