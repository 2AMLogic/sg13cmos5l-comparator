# 0006: Measurement definitions for kickback into the SAR ADC array source (R5, R6, R9)

- **Status**: proposed
- **Date**: 2027-01-01
- **Issue**: [#24](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/24)
- **Changes spec rows**: it fixes test conditions that the SAR ADC use profile
  leaves undefined, for R5, R6 and R9, and the voltage of "full overdrive"
  that R3, R4, R6 and R7 share. It changes no target and no bound. The profile
  rows are themselves `proposed` (DR-0003), so the classification is unclear
  and this record takes both reviews: EE and market.
- **Supersedes**: none
- **Numbering**: this record was 0004 until `main` gave that number to the
  [topology comparison](0004-topology-comparison.md). The campaign's decks
  and records cite it as DR-0004. No definition changed with the number.

This record was written before the first graded run of R5, R6 or R9, at commit
`8523e3b`. The R6 qualification rule changed after the run, and review
found that R9 lacked settling evidence. Both changes are described in
[Changed after the graded run](#changed-after-the-graded-run).
The campaign it governs is recorded under
[`sim/array-source-kickback/`](../../sim/array-source-kickback/).

## Source

- **Requirement.** [`spec/comparator-requirement.md`][req] of
  `2AMLogic/sg13cmos5l-sar-adc` at
  `1d3a4500a5814abeda94577535379b8c8e37f38f`, `Status: proposed`. Rechecked on
  2027-01-01 with the consumer's `main` at `3ebad8a`: `1d3a450` is still the
  last commit to change the file.
- **Profile.** [DR-0003 and the profile rows][pr28] were an open pull request
  when this record was written, and `main` at `0d83f56` had no R5, R6 or R9
  row. PR #28 merged at 18:35 UTC on 2027-01-01 (`6b1fee0`), while the graded
  run was on the fleet. The rows are on `main` with status `proposed`. This
  record adopts no row. It fixes the items that the profile lists under
  "Not yet defined" for R5, R6, R9 and full overdrive.
- **Consumer clarification.** None existed when this record was written. The
  five open points were put to the consumer as [sg13cmos5l-sar-adc#32][q] on
  2027-01-01, with the readings below. The consumer answered in
  [`spec/comparator-requirement-interpretation.md`][note] (`041685b`,
  `Status: proposed`, "not a decision record"), merged at 18:56 UTC the same
  day while the campaign was on the fleet. It was read after the campaign
  record was written. [Against the consumer's note](#against-the-consumers-note)
  says where this record agrees with it and where it does not. The
  differences are taken in by a new record and a rerun, not here.

Every verdict made under this record is against the consumer's **proposed**
limit, at the sampled common modes only. The first campaign ran the ported
**schematic** netlist (`ng=1`, no junction geometry, mismatch off). See
[the DUT change](#dut) below.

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
- **What the "with" arm must show.** The profile does not apply the ±2 % pin
  check to this run, because the residue is the error being measured. Its
  departure from the programmed differential at `t0` is reported and does not
  remove the point. In its place: both arms hang on the same ideal sources,
  and at the start of S2's ramp the two arms' `vinp − vinn` agree to 1 µV.
  Up to that instant the arms have the same sources and the same history, so
  a setting error shows there and residue cannot. Every other check below
  applies to the "with" arm unchanged.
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
| Applied stimulus | `vinp − vinn` at `t0` within ±2 % of the programmed value. Not applied to the R6 "with" arm, whose departure is reported (see R6) |
| Arms agree (R6 pairs) | `vinp − vinn` of the two arms within 1 µV of each other at the start of S2's ramp |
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
- **Drift.** Measure the charge that moves in 1 ns with no step before and
  after the steps. For each pin divide the larger magnitude by the smallest
  absolute span of its four steps. Take the larger pin allowance in fF.
- **Settling (proposed after review).** At each of the six endpoints from
  21 through 26 ns, read the fixture ammeter and sample voltage and charge.
  Sample voltage and charge again 0.4 ns earlier. On each pin, check the
  two antiphase and two common steps separately before averaging. The change
  in `ΔQ/ΔV` between the two sets of samples must be ≤ 1 fF. This compares
  0.4 and 0.8 ns of dwell after each ramp. Also require
  `max(|I_start|, |I_end|) × 1 ns / |ΔV|` ≤ 1 fF at the regular endpoints.
  The 1 ns is the interval between readings. The proposed resolution is
  1 % of the 100 fF limit. A missing check, zero span at either dwell, failed
  decision or failed settling check leaves the point without a verdict.
- **Verdict.** Add the largest of the settling checks to the drift allowance
  for the margin. Compare the largest of the four averaged values to 100 fF.
  Pass if value + margin ≤ 100 fF, miss if value − margin > 100 fF, otherwise
  withhold the verdict. The checks test convergence over a finite interval.
  They cannot rule out arbitrarily slow charge transfer.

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
  At 0.1 mV the ±2 % check must **flag** this arm, and at 100 mV it must not.
  That shows the check sees a pin that is off its programme.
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

## Changed after the graded run

### R9 settling

The original campaign sampled each step 0.8 ns after its ramp and used
only idle drift as the margin, with the first antiphase span as divisor.
Idle current does not establish that a step response has settled. Neither
the endpoint currents nor the shorter dwell readings were recorded.
**All 270 R9 verdicts are withdrawn.** The proposed checks above apply to
future runs. The [campaign clarification][correction] gives the evidence
and explains how to replay the archived measurements.

### R6 qualification

The graded run's values had been read when this change was made. It is stated
here so that a reader can judge it.

- **As written before the run** (`8523e3b`, 18:18 UTC): the ±2 % pin check
  applied to both R6 arms, as issue #24 asks. A "with" arm outside ±2 % had
  its pair withheld and the point had no R6 term.
- **What changed.** PR #28 gained a rule at 18:24 UTC (`eb94673`) and merged at
  18:35 UTC: the ±2 % check does not apply to the R6 run with the preceding
  strobe, its departure is reported, and it does not disqualify the point.
  What that run must show instead was left to this record. The first graded
  job launched at 18:34 UTC. The conflict was found after the run.
- **Now.** The "with" arm follows the profile, and the two arms must agree
  before the preceding strobe (R6 above).
- **Effect on the recorded campaign.** Eight points at 0.1 mV had a "with" arm
  2.0 to 3.9 µV off a 0.1 mV programme. Under the first rule they had no R6
  term. Under this one they have a term, 4.9 to 7.6 µV. No R5 or R9 verdict
  changes, and R6 has no verdict of its own. The new check passes everywhere:
  the arms differ by 0 V at all 270 points. The simulation was not rerun; the
  same values were graded again.

### DUT

[DR-0005](0005-finger-and-junction-netlist.md) merged after the campaign and
binds a netlist with one card per drawn finger and junction geometry. The
definitions here do not depend on the netlist. The campaign's results do:
they hold for the port it ran, `comparator-sg13g2-d0e54c9-port`, and R5, R6
and R9 have not been graded on the netlist bound now. Grading reads the DUT
from the campaign's own decks, so the archived runs can still be checked.

## Against the consumer's note

The note confirms the five readings, adds to them and corrects one. This
record is not changed to match: the campaign ran under the text above, and
changing a definition now would grade old runs by a rule they were not built
for. The campaign's second record,
[`…-consumer-note.md`](../../sim/array-source-kickback/records/20270101-182110-83d5164-consumer-note.md),
gives the figures.

| Point | The note | This record | Effect on the campaign |
|---|---|---|---|
| Full overdrive | The same formula and `a` | | None |
| R5 window and the drop across `R_s` | The same | | None |
| R5 reference | Each pin's own level at the start of the ramp | The programmed level | Pin peaks shift by up to 6.85 µV. The R5 verdicts are unchanged |
| R6 pair, reading time, calibration, "with" arm | The same | | None |
| R6 signs | Both signs of the next trial | Positive next trial only | The other sign is not measured |
| R6 value for R8 | The 0.1 mV readings only | The larger of 0.1 mV and 100 mV | Both are recorded for each point. The two differ at 96 points, by at most 1.6 µV |
| R9 state, span, motions | The same | | None |
| R9 same-direction sweep at 0.50 and 0.70 V | Grade only the half inside 0.50 to 0.70 V | The whole sweep, 0.45 to 0.55 V and 0.65 to 0.75 V | The graded half is missing. At 0.600 V the span matches, but all three common modes lack settling evidence |
| History at the first DAC step | Run it beside full overdrive where a row misses, without a verdict | Not defined | Not measured |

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
- DR-0003's profile says a row has no verdict until a record fixes what it
  leaves undefined. This record is that one for R5, R6, R9 and full overdrive,
  and it is `proposed`. Until it is ratified, the verdicts made under it are
  proposed too, and R6 still has no ratified value to enter in R8.
- When this record is ratified, the "Not yet defined" entries of
  `target-spec.md` for R5, R6, R9 and full overdrive point here. This PR does
  not edit that table.
- Rows 9 and 10 keep their own fixtures, limits and records. Nothing here
  replaces them.

[correction]: ../../sim/array-source-kickback/records/20270101-182110-83d5164-clarification.md
[req]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/comparator-requirement.md#L14-L57
[adc-spec]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/1d3a4500a5814abeda94577535379b8c8e37f38f/spec/target-spec.md
[pr28]: https://github.com/2AMLogic/sg13cmos5l-comparator/pull/28
[q]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/issues/32
[note]: https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/041685ba72e512307b0f416adcf9e4e83426d60f/spec/comparator-requirement-interpretation.md
