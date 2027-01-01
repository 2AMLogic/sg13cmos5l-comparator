# Target specification

This file holds the only copy of the target table. Its ratification state is the
`Status:` line of
[DR-0001](decision-records/0001-target-spec-ratification.md), which binds only
once the PR that carries it has merged. A later change needs a new decision
record.

The [SAR ADC use profile](#sar-adc-use-profile-rows-r1-to-r9) is a second set
of rows, added by
[DR-0003](decision-records/0003-sar-adc-requirement-disposition.md). Its state
is the `Status:` line of that record, on the same terms. It changes no row of
the table.

In the State column, **ratified** rows are ratified by DR-0001. **Proposed**
rows carry a target and a test condition that the work runs against, but are not
ratified. **Open** items are not ratified and lack the evidence named in
[Open items](#open-items).

The SG13CMOS5L comparator has yet to be designed and simulated. Its performance
rows are unmeasured. The quoted measurements come from
[sg13g2-comparator at d0e54c9][sib].

## Table

"Both" means the row is graded on the schematic netlist and again on the
extracted netlist. A schematic pass does not settle such a row: the extracted
result decides.

| # | Parameter | Target | Stretch | Type | Applies to | State | Source |
|---|---|---|---|---|---|---|---|
| 1 | Supply | 1.2 V ±10 % (1.08–1.32 V), low-voltage devices | — | corner | both | proposed | [sibling][sib], DR-0002 row 5 |
| 2 | Clock | 33.3 MHz (30 ns period, 10 ns strobe). A test condition, not a speed limit | — | corner | both | ratified | [sibling][sib], DR-0002 row 5 |
| 3 | Input common mode | 0.600 V. Range OPEN | — | corner | both | 0.600 V proposed; range open | [sibling][sib]; [DR-0037][sib37] (range study ended early) |
| 4 | Offset, uncalibrated, \|mean\| + 3σ | ≤ 15 mV | ≤ 8 mV | statistical | both | proposed | value: [sibling][sib], judgment; statistic: DR-0001 here |
| 5 | Input-referred noise, whole latch | ≤ 1.0 mV rms | ≤ 0.6 mV rms | statistical | both | proposed | [sibling][sib], judgment, checked against an 8-bit use |
| 6 | Decision time, 50 mV overdrive | ≤ 1.5 ns | ≤ 0.8 ns | corner | both | proposed | [sibling][sib], DR-0002 row 3 |
| 7 | Decision time, 0.1 mV overdrive | ≤ 2.0 ns | — | corner | both | proposed | [sibling][sib], DR-0002 row 3 |
| 8 | Regeneration time constant τ | ≤ 250 ps | — | corner | both | proposed | [sibling][sib], DR-0002 row 3 |
| 9 | Kickback charge, per side, peak | ≤ 25 fC | ≤ 8 fC | corner | both | proposed | [sibling][sib], DR-0002 row 4 |
| 10 | Kickback residue, differential, signal-dependent | ≤ 100 µV | ≤ 30 µV | corner | both | proposed | [sibling][sib], DR-0002 row 4 |
| 11 | Average power at 33.3 MHz, bias included | OPEN | ≤ 20 µW | corner | both | open (target and stretch) | [sibling][sib], DR-0002 row 5 |
| 12 | Area | OPEN | — | corner (one result) | layout | open | none: the sibling's table has no area row |
| 13 | Signoff | DRC and LVS clean; rows 1–11 re-checked on the extracted netlist | — | corner (pass/fail) | layout and extracted | ratified | practice of the sibling blocks |

## Conditions shared by the electrical rows (1–11)

- **Grid.** Five MOS corners (tt, ss, ff, sf, fs) × −40, 27, 125 °C × 1.08,
  1.20, 1.32 V: 45 points. A row is met only if every point meets it. A point
  with no value is listed and is not a pass.
- **Inputs.** Common mode 0.600 V at every supply. "Overdrive" and "offset" are
  differential (`vinp − vinn`).
- **Bias.** 20 µA into `ibias`, with the reference branch inside the block. This
  is a test condition carried from the sibling. It is not a ratified design
  choice. A record that uses another current states it and grades rows 4–11 at
  that one current. At 20 µA the reference current alone draws 21.6–26.4 µW
  across the three supplies, before any switching, so this condition cannot meet
  the row 11 stretch of 20 µW.
- **Netlist.** Timing evidence (rows 6–8) needs the finger counts and junction
  areas that will be drawn. An `ng=1` netlist with no junction geometry may be
  run for comparison, but it does not grade a timing row.
- **Mismatch.** Off (`mm_ok=0`, `mos_<corner>` sections) for every corner row.
  On for row 4 only.
- **Records.** Each record names the PDK commit, simulator version, netlist hash
  and, for extracted runs, the extraction settings.

## Test condition per row

1. **Supply.** The three supply values of the grid. The clock swings to the same
   supply.
2. **Clock.** 100 ps edges, 10 ns high, 30 ns period.
3. **Input common mode.** 0.600 V. No claim is made at any other value.
4. **Offset.** See [Statistical rows](#statistical-rows).
5. **Noise.** See [Statistical rows](#statistical-rows).
6. **Decision time, 50 mV.** Time from the clock crossing 50 % of supply
   (rising) to `dout` crossing 50 % of supply, on a strobe that has to flip the
   previous decision. Record the crossing in each direction and verify the
   expected decision by the end of the strobe. Grade the slower delay. A missing
   or wrong decision in either direction leaves the point without a pass.
   No added output load. Noise sources off.
7. **Decision time, 0.1 mV.** As row 6 at 0.1 mV. This is a noiseless probe of
   regeneration depth. With noise on, a 0.1 mV input gives a random decision.
8. **τ.** Use the timing bench of row 6 at 1 mV and 0.1 mV overdrive magnitude.
   At each grid point, pair delays by output direction. For each of rising and
   falling, compute `τ = (t_direction(0.1 mV) − t_direction(1 mV)) / ln(10)`.
   Report both values and grade the larger. All four runs must give a valid
   flip as in row 6. A missing flip or a nonpositive fitted τ leaves the point
   without a valid τ.
9. **Kickback charge.** At +1 mV differential, drive each input from an ideal
   voltage source through 1 kΩ and shunt the driven node to ground with 100 fF.
   Connect that RC junction to the DUT pin through a series 0 V ammeter. With current positive
   out of the DUT, the equivalent sum is `i_pin = C·dVnode/dt + (Vnode − Vsource)/R`.
   Let `t0` be the start of the rising clock ramp. Integrate signed pin current
   from `t0 − 1 ns` to each time `t`, then take the peak absolute integral over
   `t0 ≤ t ≤ t0 + 15 ns`. Grade the larger of the two pin peaks and report the
   peak voltage excursion on each side. A point is graded only if it qualifies
   under [Kickback qualification](#kickback-qualification-rows-9-and-10).

   To check each probe, replace the DUT with a 30 µA rectangular current pulse
   into the pin for 1 ns starting at `t0`. Keep the settled RC network connected.
   At the end of the pulse the signed integral must read +30 fC within 1 %,
   and the peak magnitude over the window must agree within the same tolerance.
   At pulse end the capacitor holds about 3 fC and the resistor has carried 27 fC.
10. **Kickback residue.** Drive each input through 1 GΩ with 1 pF to ground.
    For each of 1 mV and 100 mV differential input, measure the signed change in
    `vinp − vinn` from `t0 − 1 ns` to the end of the 30 ns cycle, immediately
    before the next rising ramp starts (`t0 + 30 ns`, left-hand limit).
    Report both displacements and grade the absolute difference between them,
    only at a point that qualifies under
    [Kickback qualification](#kickback-qualification-rows-9-and-10).
11. **Average power.** Static supply current × supply, plus switching energy per
    decision × 33.3 MHz. The bias reference current is included.
12. **Area.** Bounding box of the DRC-clean, LVS-matched layout.
13. **Signoff.** `klt drc --deck sg13cmos5l` and `klt` LVS against the exported
    netlist, with deck coverage and any unchecked verdict stated.

## Kickback qualification (rows 9 and 10)

A charge or a displacement says nothing about kickback unless the latch made the
intended decision on the intended input. Each grid point is checked from the
waveforms of the run that is graded; a decision seen in another bench, such as
row 6, does not count. `t0` is the start of the graded rising clock ramp. The
branches checked are the driven one for row 9 and both floating ones for
row 10. All their inputs are positive, so the expected output is high.

- **Fresh, correct decision.** `dout` is at or below 10 % of supply at
  `t0 − 1 ns` and at `t0`, rises through 50 % after `t0` and no later than
  `t0 + 15 ns`, and is at or above 90 % of supply just before the next rising
  ramp (`t0 + 30 ns`, left-hand limit). An output that is already high, or
  never crosses, is not a decision.
- **Applied stimulus (row 10).** `vinp − vinn` at the DUT pins at `t0` is within
  ±2 % of the programmed value: 0.98–1.02 mV and 98–102 mV. The programmed
  source value is not evidence of what reached the pins.
- **Initialization drive.** A bench may set the pins or the previous output
  state with an earlier cycle or a temporary drive. A temporary drive must be
  off from `t0 − 1 ns` to `t0 + 30 ns`, shown by its recorded control signal.

If evidence for a condition is missing or the condition fails, that row has no
verdict at that point, whatever the measured value. Rows 9 and 10 are qualified
separately. List each unqualified point with the failed condition; as under
[Grid](#conditions-shared-by-the-electrical-rows-111), it is not a pass.

The sibling recorded both failures at one point: the floating pins held 0.58 mV
and 58 mV for programmed 1 mV and 100 mV, and the driven branch's output was
high before the strobe, while all three final outputs read high
([record][sib-qual]). The 2 % tolerance is this spec's judgment.

## Statistical rows

A point can be graded only after its controls pass.

### Offset (row 4)

- **Bench.** The whole latch with its real clock. A differential input staircase
  with one decision per level, a step of at most 3 mV, and a range wide enough
  that no draw ends at either edge. 10 fF on each output.
- **Statistic.** Each draw's offset is known only to lie between the last level
  that decides low and the first that decides high. Record the midpoint of that
  interval and let `h = step/2`. A draw with more than one transition has no
  interval. Let μ and σ_raw be the sample mean and sample standard deviation
  (N − 1 divisor) of the 200 midpoints, and `e = h·√(200/199)`. The offsets
  consistent with the recorded intervals have `|mean| + 3σ` between
  `L = max(0, |μ| − h) + 3·max(0, σ_raw − e)` and
  `U = |μ| + h + 3·(σ_raw + e)`.
- **Resolution.** A point passes a limit if `U ≤ limit` and misses it if
  `L > limit`. If neither holds, or σ_raw is zero with mismatch on, halve the
  step and rerun all 200 draws with the same seed, draw order and input span.
  If the next step is below the bench's declared voltage resolution, record the
  point as resolution-limited with no verdict against that limit. No correction
  for the step is subtracted from σ_raw. Report the step, μ, σ_raw, the 95 %
  confidence interval of σ_raw, L and U.
- **Run count and seed.** 200 draws at each of the 45 points; `setseed 20260916`
  at every point. Mismatch sections `mos_<corner>_mismatch` with `mm_ok=1` on
  every transistor card.
- **Controls.** With `mm_ok=0` and the same seed, require σ_raw = 0. With
  mismatch on, require σ_raw > 0 and verify that two nominally equal devices
  draw different values. A 0.5 mV series input
  source must shift μ by 0.5 mV in the expected direction. Use the same draws
  and a staircase step that divides 0.5 mV for this control.
- **Verdict.** L and U, as above, at every point. A failed draw is listed and
  replaced by nothing: a point with a missing draw has no verdict.

### Noise (row 5)

- **Bench.** Use transient noise on the whole latch with its real clock and
  calibrate the noise density for this circuit. An AC `.noise` result is a
  lower bound and does not grade the row.
- **Source allocation.** In the run record, list each physical noise source
  from every device and resistor exactly once. Mark each as injected internally,
  represented by an equivalent source at the input pins, or omitted and
  subject to the bounds below. Identify the physical sources represented by
  each pin source. The sibling's pin source represents the input pair, so a
  port that keeps it adds no internal copy of the same noise.
- **Omitted sources.** State `σ_omit`, an upper bound on the combined
  input-referred rms contribution of the omitted sources, and how it was
  obtained. The conservative bounds are `L = max(0, σ − σ_omit)` and
  `U = σ + σ_omit`. If the included and omitted contributions are shown to be
  uncorrelated, use `L = σ` and `U = √(σ² + σ_omit²)`. If both the actual
  omitted rms `b` and its input-referred correlation `ρ` with the included
  noise are known, use `L = U = √(σ² + b² + 2ρσb)`. This last case requires
  the actual `b` even when `ρ` is known. With every source included, use
  `L = U = σ`. Without a bound on the combined omitted contribution, the
  point has no verdict.
- **Correlated sources.** Sources that the device model correlates, such as
  drain and induced gate noise in PSP103, are injected with that correlation.
  A bench that cannot do so injects one and counts the other as omitted.
- **Statistic.** Start at −1 and +1 mV, with a 0 mV rung as a check. Let
  `p_lo` and `p_hi` be the fractions deciding in favor of the positive input
  at the two outer voltages. For `0 < p_lo < 0.5 < p_hi < 1`, estimate the
  input-referred rms of the included noise as
  `σ = (V_hi − V_lo) / (Φ⁻¹(p_hi) − Φ⁻¹(p_lo))`, where Φ is the standard normal
  CDF.
- **Saturated or off-center rungs.** If the initial pair misses that condition,
  retain its counts. Use pilot trials to locate the transition and bisect in
  input voltage to find two rungs near the 16 % and 84 % decision fractions.
  Fix those voltages, then take fresh independent grading trials at both.
  Use only that pair for the retry estimate. If the transition cannot be
  resolved or the fresh fractions still miss the condition, report the voltages
  and counts with no verdict. A unanimous rung alone supplies no numeric σ.
- **Run count and seed.** At least 400 independent grading trials per rung at
  each of the 45 points. Record voltages and decision counts for every rung and
  the base seed 20260916. The sibling found that ngspice 46 transient noise
  ignores the seed; if it still does, the record says so, shows that samples do
  not repeat, and rests precision on the trial count.
- **Controls.** Repeat trials from the same reset state. With all noise sources
  scaled to zero, require identical decisions at each grading rung. At nominal
  noise density, verify activity at every pin and internal source in the
  allocation list, and mixed decisions at both voltages used for the estimate. Apply
  these controls at the retry voltages when a retry is needed.
- **Verdict.** Report `σ` and the total bounds `L` and `U` at each point where
  available. For each limit, pass if `U ≤ limit`, miss if `L > limit`, and
  record no verdict otherwise. The row meets a limit only if every point
  passes it. Report the grid mean of `σ` for comparison. Mismatch is off.

[Worked grading examples](grading-examples.md) give synthetic inputs and
expected results for rows 4, 5 and 8–10, and for the pin limits, the pin level
after a source step, R4 and R6 to R8 of the profile below.

## SAR ADC use profile (rows R1 to R9)

The [SG13CMOS5L SAR ADC][sar-req], a 10-bit, 10 MS/s converter, plans to use
this block and has stated what it needs at the comparator pins
([issue #8][i8]). [DR-0003][dr3] takes that requirement in as the rows below
and gives the disposition of each. They are pinned to the consumer's file at
commit `1d3a450`, where it is marked `Status: proposed`. A later version of
that file changes nothing here without a new record.

The profile does not replace any row of the [table](#table). A block that
meets the profile still has to meet rows 1–13 under their own conditions.
Every profile row is **proposed** and **unmeasured**: no bench in this repo
applies the profile's conditions yet.

### Profile conditions

For rows R1 to R9 only, these replace the clock, the common mode and the
loads of rows 1–11. The Grid, Bias and Records conditions
[above](#conditions-shared-by-the-electrical-rows-111) apply unchanged. The
Netlist condition covers R3 and R4 as it covers rows 6–8. Mismatch is on for
R2, as for row 4, and off for the other rows. The common-mode term of R8 is
the exception: it is [not yet defined](#not-yet-defined).

- **Strobe.** One `clk`: high evaluates, low resets. Period 6.25 ns (160 MHz),
  3.125 ns high, 3.125 ns low, 100 ps edges. It swings to the supply.
- **Input common mode.** 0.600 V nominal. The rows are to hold from 0.50 to
  0.70 V. They are graded at 0.500, 0.600 and 0.700 V at least, with a verdict
  at each. Passing at those values does not show the range. That needs the
  span rule named under [Open items](#open-items). Until that rule exists, a
  profile row can be met at the graded values and not over the range.
- **Input source.** Each pin connects to a capacitor C_s, and the far plate of
  C_s connects through R_s = 200 Ω to an ideal source. C_s is 10.15 pF and
  12 pF. The pin voltage is set by initial condition. The pin has no other DC
  path, except that a 1 GΩ helper is allowed. Input values are those at the
  pins.
- **Switching state.** The sources do not move from the `clk` rise until the
  output is captured.
- **Output load.** 10 fF from `dout` to ground and 10 fF from `doutb` to
  ground.

### Profile table

| # | Parameter | Target, 10.15 pF source | Target, 12 pF source | Type | Applies to | State | Nearest row (kept) |
|---|---|---|---|---|---|---|---|
| R1 | Input-referred noise at the pins, differential rms, whole latch | ≤ 0.42 mV | ≤ 0.35 mV | statistical | both | proposed | 5 |
| R2 | Offset, uncalibrated, \|mean\| + 3σ | ≤ 12.6 mV | ≤ 10.7 mV | statistical | both | proposed | 4 |
| R3 | Decision time, 0.1 mV overdrive, both polarities | ≤ 2.0 ns | ≤ 2.0 ns | corner | both | proposed | 7 |
| R4 | Regeneration time constant τ | ≤ 250 ps | ≤ 250 ps | corner | both | proposed | 8 |
| R5 | Peak disturbance of each pin from the strobe | ≤ 2.4 mV | ≤ 2.4 mV | corner | both | proposed | 9 |
| R6 | Residual differential error at the next decision | counted in R8 | counted in R8 | corner | both | proposed | 10 |
| R7 | Reset memory, input-referred | counted in R8 | counted in R8 | corner | both | proposed | none |
| R8 | \|R6\| + \|R7\| + \|offset change for a 20 mV common-mode step\| | ≤ 80 µV | ≤ 70 µV | corner | both | proposed | none |
| R9 | Input capacitance, each pin | ≤ 100 fF | ≤ 100 fF | corner | both | proposed | none |

The requirement gives no stretch values. The two limits of R1, R2 and R8 are
the consumer's allocations at the converter input, referred to the pins for
each array load. Each limit gets its own verdict.

### Test condition per profile row

- **R1, noise.** Transient noise on the whole latch. Apply a constant
  differential input at five or more levels spanning about ±2σ, with at least
  500 decisions at each. Fit a Gaussian CDF to the fraction of ones. Report σ,
  its confidence interval and the fitted centre. The source allocation,
  omitted-source bounds, correlated-source rule, seed rule and controls of
  [row 5](#noise-row-5) apply, with the zero-noise control at every level.
  The mixed-decision control applies to every level used in the fit, and the
  levels must lie on both sides of the 50 % point. At ±2σ, 500 decisions give
  about 11 of the rarer one, so a unanimous level means that the levels are
  misplaced or the noise is not active. Keep its counts, move the levels as
  row 5 does for a saturated rung, and take fresh trials at all of them. If a
  fresh level is still unanimous, the point has no verdict.
  Grade row 5's bounds L and U against each limit.
- **R2, offset.** The bench, statistic, resolution rule, 200 draws, seed and
  controls of [row 4](#offset-row-4). Grade its bounds L and U against each
  limit.
- **R3, decision time at 0.1 mV.** Time from `clk` crossing 50 % of supply
  (rising) to the later of `dout` and `doutb` crossing 50 % of supply. The
  previous strobe decides at full overdrive of the opposite sign. Run both
  polarities and grade the slower. Verify the expected decision before the
  clock falls. A missing or wrong decision in either polarity leaves the point
  without a pass. Noise sources off.
- **R4, τ.** Use the R3 bench at three or more overdrive magnitudes that
  include 0.01 mV and 1 mV. For each polarity, fit a least-squares line to
  delay against ln(overdrive); τ is the negative of its slope. Report both
  values and the largest fit residual, and grade the larger τ. Every run must
  give a valid flip as in R3. A missing flip or a nonpositive τ leaves the
  point without a valid τ.
- **R5, peak disturbance.** At 0.1 mV and at 100 mV overdrive, and at both
  source sizes, take the largest departure of each pin from its applied
  value, from the `clk` rise to the decision. Grade the larger pin. Report the
  peak pin charge beside it: the signed current integral of row 9, started at
  the start of the rising clock ramp, with its peak magnitude taken over the
  same window as the voltage. That window lies inside one strobe and ends no
  later than the clock fall. Row 9's 15 ns window does not apply, because it
  spans more than two periods of this clock.
- **R6, residue at the next decision.** Two runs at each source size with the
  same programmed next trial: one with a preceding strobe, one period earlier,
  that decides at full overdrive of the opposite sign, and one without that
  strobe. The result is the difference between the two runs' `vinp − vinn` at
  the pins, 2.0 ns after the next `clk` rise. It can depend on the input of
  the next trial, which the requirement does not give. That input is
  [not yet defined](#not-yet-defined), so R6 has no value to enter in R8 until
  a record fixes it.
- **R7, reset memory.** The change in the input level that gives 50 % ones,
  after a full-overdrive decision one period earlier. Noise sources off, so
  each level gives one fixed decision and the 50 % point is known only to lie
  in a bracket: between the highest level that decides low and the lowest that
  decides high. A search with more than one transition has no bracket and no
  value. For a reference bracket (a, b) and a bracket (c, d) after the
  decision, the change lies between `c − b` and `d − a`. Report both brackets
  and the bounds on the magnitude,
  `L = max(0, c − b, a − d)` and `U = max(d − a, b − c)`, for each sign of that
  decision. Take the larger L and the larger U of the two signs. A control
  with a deliberate, stated disturbance of reset (a shortened reset, or an
  imbalance left on the internal nodes) must give L above zero. Without it the
  row has no value.
- **R8, residual sum.** The third term is the change in the 50 % point for a
  20 mV step of input common mode, bracketed as in R7. If it is measured with
  mismatch off, a control with a stated imbalance between the two halves of
  the circuit must show that the bench sees a change. Without it the term has
  no value. Report each term at each grid point and source size. The
  requirement's "worst case over the grid" has two readings: the largest sum
  found at any one point, and the sum of each term's largest magnitude over
  the grid. The second is never smaller. Report both, each formed once with L
  and once with U of the two bracketed terms. The row passes a limit if the
  second, formed with U, meets it, and misses if the first, formed with L,
  exceeds it. Otherwise it has no verdict: narrow the brackets if their width
  decides, or wait for the record that settles the reading. A point that lacks
  a term has no verdict.
- **R9, input capacitance.** The charge into each pin over the settled input
  range, divided by that range. Grade the larger pin.

R5 and R6 are graded only at points that qualify as
[rows 9 and 10](#kickback-qualification-rows-9-and-10) require. Every R5 run,
and the R6 run without the preceding strobe, must show a fresh and correct
decision and the programmed differential at the pins within ±2 %. The ±2 %
check does not apply to the R6 run with the preceding strobe. The residue left
on its pins is the error that R6 measures, and for a next input below 3.5 mV a
residue of 70 µV would fail the check. Report the departure. It does not
disqualify the point. What that run must show instead is
[not yet defined](#not-yet-defined).

### Not yet defined

The requirement does not settle the items below. A later decision record fixes
each one before the first graded run of the row it affects, from the
consumer's answer where there is one. Until then that row has no verdict.

| Rows | Not defined | Bench tracked by |
|---|---|---|
| R3, R4, R6, R7 | The voltage of "full overdrive". R4 uses the R3 bench | [#24][i24], [#25][i25], [#27][i27] |
| R1 to R8 | How the input levels are set, held and changed between strobes at pins that have no DC path. A step at the ideal source reaches the pin reduced by C_s / (C_s + C_in) | [#24][i24], [#25][i25], [#26][i26], [#27][i27] |
| R5 | Where the window "`clk` rise to decision" ends | [#24][i24] |
| R5, R6 | The check times that qualify a point. Those of rows 9 and 10 assume a 30 ns cycle | [#24][i24] |
| R6, R8 | The magnitude and polarity of the next trial's input, and how several cases combine into one R6 value. What the run with the preceding strobe must show about its decision and its pin level, so that a setting error is not read as residue and residue does not remove the point | [#24][i24] |
| R7, R8 | The history that the changed threshold is compared with | [#25][i25] |
| R8 | Whether mismatch is on for the common-mode term, its statistic and draw count if so, the two common-mode values of each step, and whether the step is applied between decisions. Which reading of "worst case over the grid" is meant | [#26][i26] |
| R9 | The settled input range and the state of the clock | [#24][i24] |

## What the numbers mean to a user

No user set any value in the [table](#table). Since its values were chosen,
the [SG13CMOS5L SAR ADC][sar-req], a 10-bit converter, has stated a
requirement ([issue #8][i8]), which is marked proposed. It is taken in as the
[use profile](#sar-adc-use-profile-rows-r1-to-r9) above, and the table keeps
its targets. The reference use below is the yardstick chosen for the table: an
**8-bit SAR converter, 1.2 V peak-to-peak differential
full scale**, inputs centred on 0.600 V.

`LSB = 1.2 V / 2⁸ = 4.69 mV`; quantization noise `= LSB/√12 = 1.35 mV rms`.

| comparator noise | SNR loss `10·log10(1 + (vn/1.35)²)` | effective bits lost |
|---|---|---|
| 0.6 mV (stretch) | 0.8 dB | 0.13 |
| 1.0 mV (target) | 1.9 dB | 0.31 |
| 1.305 mV (sibling, grid mean) | 2.9 dB | 0.47 |

At 10 bits (LSB 1.17 mV) 1.0 mV would cost about 1.6 bits, so the noise target
supports an 8-bit claim and no higher one. R1 of the profile is the 10-bit
user's own figure.

**Offset is judgment.** 15 mV is 3.2 LSB and 8 mV is 1.7 LSB of the reference
converter. In a single-comparator SAR a fixed offset shifts every code alike
rather than bending the transfer curve, so whether 15 mV is acceptable depends on
the user's offset budget. The SAR ADC's proposed requirement allocates 15 mV at
the converter input, which is 12.6 or 10.7 mV at the comparator pins (R2).

The residue target, 100 µV, is 0.02 LSB.

### Kickback in volts

No driving stage is named, so the row stays a charge limit. For a capacitance C
at one input, `V = Q/C` bounds the excursion when nothing restores the charge
during the event:

| C per input | at 25 fC | at 8 fC |
|---|---|---|
| 100 fF | 250 mV | 80 mV |
| 500 fF | 50 mV | 16 mV |
| 1 pF | 25 mV | 8 mV |
| 5 pF | 5 mV | 1.6 mV |

A source that restores charge during the event shows less: the sibling measured
143 mV peak at 1 kΩ and 100 fF for 31.46 fC. Much of the single-ended kick is
common to both inputs; row 10 bounds what depends on the signal.

## Open items

| item | missing evidence |
|---|---|
| Common-mode range (row 3) | A bounded study of this block with a stated rule for the span between sampled points. The sibling's ended without one. |
| Average power target (row 11) | A bias and sizing study on the finger-and-junction netlist of the chosen circuit, and a user's power budget. On the sibling about 95 % of power was the 20 µA test current, and no swept current met every target. |
| Average power stretch (row 11) | One stated bias that meets ≤ 20 µW together with rows 4–10 at every grid point. The 20 µA test bias cannot. |
| Area (row 12) | A first DRC-clean, LVS-matched layout, and an integrator's area budget. |

[sar-req]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/comparator-requirement.md
[dr3]: decision-records/0003-sar-adc-requirement-disposition.md
[i8]: https://github.com/2AMLogic/sg13cmos5l-comparator/issues/8
[i24]: https://github.com/2AMLogic/sg13cmos5l-comparator/issues/24
[i25]: https://github.com/2AMLogic/sg13cmos5l-comparator/issues/25
[i26]: https://github.com/2AMLogic/sg13cmos5l-comparator/issues/26
[i27]: https://github.com/2AMLogic/sg13cmos5l-comparator/issues/27
[sib]: https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/README.md#target-specification-ratified--dr-0002
[sib-qual]: https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/sim/comparator-kickback-cm-band/campaigns/20261130-578-sfcold.md
[sib37]: https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/spec/decision-records/0037-input-common-mode-window-early-stop.md
