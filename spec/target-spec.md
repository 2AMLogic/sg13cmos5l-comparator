# Target specification

This file holds the only copy of the target table. Its ratification state is the
`Status:` line of
[DR-0001](decision-records/0001-target-spec-ratification.md), which binds only
once the PR that carries it has merged. A later change needs a new decision
record.

These are targets. Nothing in this repo has been designed or simulated yet, so no
row has a result. Figures quoted from
[sg13g2-comparator at d0e54c9][sib] are the sibling's, not this block's.

## Table

"Both" means the row is graded on the schematic netlist and again on the
extracted netlist. A schematic pass does not settle such a row: the extracted
result decides.

| # | Parameter | Target | Stretch | Type | Applies to | State | Source |
|---|---|---|---|---|---|---|---|
| 1 | Supply | 1.2 V ±10 % (1.08–1.32 V), low-voltage devices | — | corner | both | ratified | [sibling][sib], DR-0002 row 5 |
| 2 | Clock | 33.3 MHz (30 ns period, 10 ns strobe). A test condition, not a speed limit | — | corner | both | ratified | [sibling][sib], DR-0002 row 5 |
| 3 | Input common mode | 0.600 V. Range OPEN | — | corner | both | 0.600 V ratified; range open | [sibling][sib]; [DR-0037][sib37] (range study ended early) |
| 4 | Offset, uncalibrated, \|mean\| + 3σ | ≤ 15 mV | ≤ 8 mV | statistical | both | ratified | value: [sibling][sib], judgment; statistic: DR-0001 here |
| 5 | Input-referred noise, whole latch | ≤ 1.0 mV rms | ≤ 0.6 mV rms | statistical | both | ratified | [sibling][sib], judgment, checked against an 8-bit use |
| 6 | Decision time, 50 mV overdrive | ≤ 1.5 ns | ≤ 0.8 ns | corner | both | ratified | [sibling][sib], DR-0002 row 3 |
| 7 | Decision time, 0.1 mV overdrive | ≤ 2.0 ns | — | corner | both | ratified | [sibling][sib], DR-0002 row 3 |
| 8 | Regeneration time constant τ | ≤ 250 ps | — | corner | both | ratified | [sibling][sib], DR-0002 row 3 |
| 9 | Kickback charge, per side, peak | ≤ 25 fC | ≤ 8 fC | corner | both | ratified | [sibling][sib], DR-0002 row 4 |
| 10 | Kickback residue, differential, signal-dependent | ≤ 100 µV | ≤ 30 µV | corner | both | ratified | [sibling][sib], DR-0002 row 4 |
| 11 | Average power at 33.3 MHz, bias included | OPEN | ≤ 20 µW | corner | both | stretch ratified; target open | [sibling][sib], DR-0002 row 5 |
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
  that one current.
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
   previous decision. Both polarities; the slower one is graded. No added output
   load. Noise sources off.
7. **Decision time, 0.1 mV.** As row 6 at 0.1 mV. This is a noiseless probe of
   regeneration depth. With noise on, a 0.1 mV input gives a random decision.
8. **τ.** `(t(0.1 mV) − t(1 mV)) / ln 10`, from the runs of rows 6–7 with 1 mV
   added.
9. **Kickback charge.** 1 mV differential. Each input is driven from an ideal
   source through 1 kΩ, with 100 fF to ground at the input pin. The charge is
   `max |q(t) − q(t_ref)|` of the current integrated at that node, with `t_ref`
   1 ns before the strobe edge and a window of 15 ns from 1 ns after `t_ref`.
   The larger side is graded. Integrate the current directly; peak volts × 100 fF
   is not accepted. The instrument is checked against a known injected charge.
   The peak voltage excursion is reported at every point.
10. **Kickback residue.** Each input is driven through 1 GΩ with 1 pF to ground.
    Take the differential input displacement from 1 ns before the strobe edge to
    25 ns after it. The graded value is the absolute difference between that
    displacement at 1 mV and at 100 mV input. Both raw displacements are
    reported.
11. **Average power.** Static supply current × supply, plus switching energy per
    decision × 33.3 MHz. The bias reference current is included.
12. **Area.** Bounding box of the DRC-clean, LVS-matched layout.
13. **Signoff.** `klt drc --deck sg13cmos5l` and `klt` LVS against the exported
    netlist, with deck coverage and any unchecked verdict stated.

## Statistical rows

### Offset (row 4)

- **Bench.** The whole latch with its real clock. A differential input staircase
  with one decision per level, a step of at most 3 mV, and a range wide enough
  that no draw ends at either edge. 10 fF on each output.
- **Statistic.** `|μ| + 3σ` over the draws, with σ corrected for the step
  (`σ² = σ_raw² − step²/12`). μ, σ and the 95 % confidence interval on σ are
  reported.
- **Run count and seed.** 200 draws at each of the 45 points; `setseed 20260916`
  at every point. Mismatch sections `mos_<corner>_mismatch` with `mm_ok=1` on
  every transistor card.
- **Controls.** Off: `mm_ok=0`, same seed, gives zero spread. On: the spread is
  not zero, and two equal devices draw different values. A 0.5 mV source in
  series with one input moves μ by 0.5 mV.
- **Verdict.** The point estimate at every point. A failed draw is listed and
  replaced by nothing: a point with a missing draw has no verdict.

### Noise (row 5)

- **Bench.** Transient noise on the whole latch with its real clock. Noise is
  applied at the input and inside the circuit, at least for the input pair,
  latch pair and reset devices, with the density calibrated for this circuit.
  Sources left out are listed. An AC `.noise` result is a lower bound and does
  not grade the row.
- **Statistic.** σ from the probit slope of the decision fraction at −1 mV and
  +1 mV, with a 0 mV rung as a check. If a rung saturates, report the bound, not
  a value.
- **Run count and seed.** At least 400 trials per rung at each of the 45 points
  (about 7 % standard error per point, scaled from the sibling's 15 % at 80).
  Seed 20260916 is recorded. The sibling found that ngspice 46 transient noise
  ignores the seed; if it still does, the record says so, shows that samples do
  not repeat, and rests precision on the trial count.
- **Controls.** Off: every noise source scaled to zero gives the same decision in
  every trial of a rung. On: the ±1 mV rungs give mixed decisions.
- **Verdict.** σ at every point. The grid mean is reported and is not the
  verdict. Mismatch is off.

## What the numbers mean to a user

No user of this block has set any value. The reference use below is a yardstick
chosen for this spec: an **8-bit SAR converter, 1.2 V peak-to-peak differential
full scale**, inputs centred on 0.600 V.

`LSB = 1.2 V / 2⁸ = 4.69 mV`; quantization noise `= LSB/√12 = 1.35 mV rms`.

| comparator noise | SNR loss `10·log10(1 + (vn/1.35)²)` | effective bits lost |
|---|---|---|
| 0.6 mV (stretch) | 0.8 dB | 0.13 |
| 1.0 mV (target) | 1.9 dB | 0.31 |
| 1.305 mV (sibling, grid mean) | 2.9 dB | 0.47 |

At 10 bits (LSB 1.17 mV) 1.0 mV would cost about 1.6 bits, so the noise target
supports an 8-bit claim and no higher one.

**Offset is judgment.** 15 mV is 3.2 LSB and 8 mV is 1.7 LSB of the reference
converter. In a single-comparator SAR a fixed offset shifts every code alike
rather than bending the transfer curve, so whether 15 mV is acceptable depends on
the user's offset budget, which nobody has given.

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
| Area (row 12) | A first DRC-clean, LVS-matched layout, and an integrator's area budget. |

[sib]: https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/README.md#target-specification-ratified--dr-0002
[sib37]: https://github.com/2AMLogic/sg13g2-comparator/blob/d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f/spec/decision-records/0037-input-common-mode-window-early-stop.md
