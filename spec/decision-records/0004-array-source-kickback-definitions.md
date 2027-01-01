# 0004: Measurement definitions for kickback into the SAR ADC array source (R5, R6, R9)

- **Status**: proposed
- **Date**: 2027-01-01
- **Issue**: [#24](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/24)
- **Changes spec rows**: it fixes test conditions that the SAR ADC use profile
  leaves undefined, for R5, R6 and R9, and the voltage of "full overdrive"
  that R3, R4, R6 and R7 share. It changes no target and no bound. The profile
  itself is still proposed in [PR #28][pr28] (DR-0003), so the classification
  is unclear and this record takes both reviews: EE and market.
- **Supersedes**: none

This record was written before the first graded run of R5, R6 or R9. The
campaign it governs is recorded under
[`sim/array-source-kickback/`](../../sim/array-source-kickback/).

## Source

- **Requirement.** [`spec/comparator-requirement.md`][req] of
  `2AMLogic/sg13cmos5l-sar-adc` at
  `1d3a4500a5814abeda94577535379b8c8e37f38f`, `Status: proposed`. Rechecked on
  2027-01-01 with the consumer's `main` at `3ebad8a`: `1d3a450` is still the
  last commit to change the file.
- **Profile.** [DR-0003 and the profile rows][pr28] are proposed in PR #28 and
  not merged. `main` at `0d83f56` has no R5, R6 or R9 row. This record adopts
  no row. It says how the three quantities are measured, so that the numbers
  exist when the rows are decided.
- **Consumer clarification.** None existed. The five open points were put to
  the consumer as [sg13cmos5l-sar-adc#32][q] on 2027-01-01, with the readings
  below. No answer had been given when the campaign ran. An answer that
  differs is taken in by a new record and a rerun.

Every verdict made under this record is against the consumer's **proposed**
limit, on the **schematic** netlist (`ng=1`, no junction geometry, mismatch
off), at the sampled common modes only.

## Definitions

### Source and programme

Each input pin connects to `C_s`, and the far plate of `C_s` connects through
`R_s` = 200 Ω to an ideal source. `C_s` is 10.15 pF and 12 pF. Nothing else is
on a pin: no helper resistor and no switch. The pin voltage is set by initial
condition. After that a pin moves only when its ideal source moves, as a top
plate does when bottom plates switch.

A source step reaches the pin scaled by `C_s/(C_s + C_in)`, and `C_in` is not
known in advance to the 2 % that qualification needs. So each source is
**trimmed**: while a recorded control signal `cal` is high, the source adds the
integral of (applied value − pin voltage), with a 100 ps loop time constant.
The trim acts through `R_s` and `C_s` and adds no DC path. `cal` is low from
`t0 − 1 ns`, and the source then stands still until the end of the run.

`t0` is the start of the graded rising clock ramp. The clock swings to the
supply with 100 ps edges and 3.125 ns between 50 % points.

| Time | Event |
|---|---|
| 0 | Pins at the common mode, by initial condition |
| 0.2 to 2.1 ns | Sources step to −V_FS differential; trim on |
| `t0` − 12.5 ns | S1: initialisation strobe at −V_FS. `dout` ends low |
| `t0` − 6.25 ns | S2: the preceding strobe, at −V_FS |
| `t0` − 3.0 to `t0` − 1.0 ns | Sources step to the graded input; trim on |
| `t0` − 1.0 ns onward | Trim off, sources still |
| `t0` | S3: the graded strobe |

### Full overdrive (shared with #25 and #27)

`V_FS = min(a·VDD, 2·V_CM, 2·(VDD − V_CM))`, with `a` = 0.851827.

`a·VREF` is the largest differential the consumer's array can put on the pins:
its full-scale input at the first decision, with `VREF = VDD`
([consumer spec][adc-spec], "Comparator pins and converter input"). The other
two terms keep both pins inside [0, `VDD`] at the profile's fixed common
modes, which the array's own common mode (`VDD/2`) would do by itself.

| `V_FS` (V) | `V_CM` 0.500 V | 0.600 V | 0.700 V |
|---|---|---|---|
| `VDD` 1.08 V | 0.920 | 0.920 | 0.760 |
| `VDD` 1.20 V | 1.000 | 1.022 | 1.000 |
| `VDD` 1.32 V | 1.000 | 1.124 | 1.124 |

The largest value was chosen because the requirement says "full" and gives no
number. `a·VREF/2`, the largest overdrive that can come before a near-zero
trial in a binary search, is the other reading. It is smaller and is not run.

"Opposite sign" is negative here: every graded decision is positive
(`vinp > vinn`, `dout` rises). The mirrored polarity is not run. With mismatch
off the two halves of the netlist are identical, but this record does not
count that as a measurement.

### R5, peak disturbance

- **Runs.** 0.1 mV and 100 mV programmed, each after S1 and S2 at −V_FS.
- **Applied value.** The pin's programmed voltage, `V_CM ± x/2`. The trim puts
  the pin on it before `t0 − 1 ns`. What the pin has moved by `t0` is reported.
- **Window.** From `t0` to the decision. The decision is the later of `dout`
  rising and `doutb` falling through `VDD/2`, as in R3. The window starts at
  the foot of the ramp, not at its 50 % point, so coupling during the first
  half of the edge counts.
- **Result.** The largest absolute departure of each pin from its applied
  value in the window. The pin voltage is read at the pin, so it includes the
  kick current times `R_s` while that current flows.
- **Charge.** The signed integral of pin current from `t0`, positive when the
  DUT pushes charge out of its pin into the source (the pin then rises). Its
  largest absolute value in the same window is reported for each pin.
- **Verdict.** Each overdrive has its own verdict: the larger pin against
  2.4 mV. The row is met at a point only if both overdrives pass.
- **Also reported, not graded.** The same peaks over the whole evaluation
  phase (to the start of the falling ramp), and the peak in the 1 ns after
  the falling ramp starts.

### R6, residue at the next decision

- **Runs.** Two arms on **one pair of ideal sources**, so the programmed next
  trial is identical by construction. The "with" arm's clock has S1, S2 and
  S3. The "without" arm's clock has S1 and S3 only. Nothing else differs.
  The sources are trimmed on the "without" arm; the "with" arm is not trimmed,
  so what S2 leaves on its pins stays there.
- **Next trial.** Programmed at 0.1 mV and at 100 mV, one pair each.
- **Reading.** `vinp − vinn` of each arm 2.0 ns after the 50 % point of the S3
  rise (`t0` + 2.05 ns), and their signed difference, with minus without. The
  same difference at `t0` is reported beside it.
- **Why S2 cannot show a fresh output.** Both arms need `dout` low before S3.
  The "without" arm has no S2, so `dout` is low from S1 on, in both arms. S2
  then decides negative with `dout` already low. Its decision is shown inside
  the latch instead (below).
- **For #26.** Both signed values at every point. R6 has no limit of its own:
  80 µV (10.15 pF) and 70 µV (12 pF) apply to the R8 sum. The term proposed
  for that sum is the larger magnitude of the two. A point where either pair
  fails qualification has no R6 term.

### Qualification for the 6.25 ns cycle

Checked in each graded run, from that run's own waveforms. A failed or missing
check withholds the verdict for that run at that point.

| Check | Condition |
|---|---|
| Corner applied | Temperature, supply, common mode and `C_s` read back as requested |
| Applied stimulus | `vinp − vinn` at `t0` within ±2 % of the programmed value |
| Fresh decision | `dout` ≤ 10 % of supply at `t0` − 1 ns and at `t0`, and `doutb` ≥ 90 % at `t0` |
| Correct decision | `dout` rises and `doutb` falls through 50 % after `t0` and before the falling ramp starts (`t0` + 3.125 ns); `dout` ≥ 90 % and `doutb` ≤ 10 % at `t0` + 3.12 ns |
| Drive off | `cal` is zero from `t0` − 1 ns to `t0` + 3.125 ns. Over the same window each source's trim and the programme do not change (maximum − minimum ≤ 1 nV) |
| Initialisation | `dout` ≤ 10 % at the end of S1's evaluation |
| Preceding decision (runs with S2) | `vinp − vinn` at the start of S2's ramp within ±2 % of −V_FS. At 3.1 ns into S2 the latch nodes show a negative decision: `lp` ≤ 10 % and `ln` ≥ 90 % of supply. `dout` ≤ 10 % at the end of S2's evaluation |

That a pin meets only its source and its DUT is a property of the deck. A unit
test reads it from the circuit file.

### R9, input capacitance

- **Clock state.** Low. The array settles while the latch is in reset, and the
  consumer's referral factor `k` is the charge sharing of that settling.
  Capacitance during evaluation is larger in principle and is **not measured**.
- **Latch state.** After S1 to S3 at 160 MHz with 100 mV applied, starting
  1.05 ns after the last falling ramp ends. Not the DC state, which the latch
  does not reach at this rate.
- **Settled range.** Each pin between `V_CM` − 50 mV and `V_CM` + 50 mV: the
  pin levels of the largest graded input. Over the three common modes this
  covers 0.45 to 0.75 V.
- **Movements.** Antiphase (the pins exchange levels) and common (both pins
  move together), each once down and once up, 1 ns apart.
- **Result.** For each pin and movement, charge into the pin divided by the
  measured change of pin voltage, averaged over the two directions. The
  ammeter sits between `C_s` and the pin, so no fixture capacitance is counted.
- **Drift.** The charge that moves in 1 ns with no step is measured before and
  after the steps. The larger, divided by the span, is the drift bound in fF.
- **Verdict.** The largest of the four values against 100 fF: pass if value +
  bound ≤ 100 fF, miss if value − bound > 100 fF, otherwise no verdict.

### Control

The DUT is replaced, in every arm, by a stand-in that injects a known charge
or presents a known capacitance, and gives an output to time. All cards of the
graded run are kept except those that read nodes inside the latch.

- **Injection.** +30 µA into `vinp` and −20 µA into `vinn` for 1 ns from `t0`
  (1 ps edges). Expected, per pin: charge `I × 1 ns`; departure when the pulse
  starts to fall `I·R_s + I × 0.9995 ns / C_s`, which is 8.954 / −5.969 mV at
  10.15 pF and 8.499 / −5.666 mV at 12 pF; after the pulse only `Q/C_s` is
  left. The resistive part is 6 mV and 4 mV.
- **Residue.** The "with" arms get a tenth of that pulse at S2. Expected R6:
  `(3 fC + 2 fC)/C_s`, 492.6 µV and 416.7 µV, at `t0` and at the reading time.
  At 0.1 mV this must **fail** the ±2 % check, and at 100 mV it must pass.
- **Capacitance.** 50 fF on `vinp` and 80 fF on `vinn` in the R9 arm.
- **Tolerance.** 1 % on every expected value.
- **Scope.** The stand-in has no transistor, so the control runs at one process
  and temperature, at all three supplies and all six source and common-mode
  cases. A failed control invalidates the measurement it checks, at every
  point of that case.

### Coverage, order and subset rule

1. `array_control`: 18 units.
2. `array`: 45 points × 2 source sizes × 3 common modes = 270 units. This is
   the graded run.
3. `array_halfstep`: the same 270 units at half the maximum time step.

There is no subset. A unit that is missing or errors is listed and is not a
pass. A verdict that differs between runs 2 and 3 is listed as dependent on
the time step and is withdrawn. The largest change of each quantity between
the two runs is reported as its numerical tolerance.

A pass at the three common modes is not a pass for the range 0.50 to 0.70 V.

## Alternatives considered

- **Set every graded input by initial condition alone.** Rejected. The graded
  strobe would then be the first after a DC start. The baseline record shows
  the kick depends on where the `tail` node starts, and at 160 MHz it never
  reaches its DC value.
- **A switch or resistor to set the pins between trials.** Rejected. It adds a
  DC path that the requirement excludes, and it would erase the residue R6
  looks for.
- **Give the "without" arm an earlier positive strobe so that S2 flips
  `dout`.** Rejected. The two arms would then differ in more than one pulse.
- **End the R5 window at a fixed time.** Rejected as the graded value: a fixed
  2.05 ns cuts slow decisions short and a fixed 3.125 ns counts what happens
  after the decision. The second is reported.
- **Grade R9 in the DC reset state.** Rejected: the input pair sits deeper in
  weak inversion there than it does between strobes, which reads low.

## Consequences

- #25 and #27 use the `V_FS` above.
- When DR-0003's profile is on `main`, its "Not yet defined" entries for R5,
  R6, R9 and full overdrive point here.
- Rows 9 and 10 keep their own fixtures, limits and records. Nothing here
  replaces them.

[req]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/comparator-requirement.md#L14-L57
[adc-spec]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/target-spec.md
[pr28]: https://github.com/2AMLogic/sg13cmos5l-comparator/pull/28
[q]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/issues/32
