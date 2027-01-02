# DR-0009 — Resize the tail branch and halve the latch-pair finger count

Status: proposed

2027-01-02 · [Issue #4](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/4)
· Process record. No change to a [target or test condition](../target-spec.md).

## Decision

Change three things in the [DR-0005](0005-finger-and-junction-netlist.md)
netlist and keep everything else: topology, lengths, the 20 µA reference,
the input pair, the reset devices and the strip rule (merged diffusion,
0.50 µm columns, source at both ends).

| Devices | DR-0005 | This record | Total width (µm) |
|---|---|---|---|
| MT, tail mirror | 4 × 10 µm | 8 × 10 µm | 40 → 80 |
| MSW, clocked switch | 4 × 10 µm | 2 × 10 µm | 40 → 20 |
| M3–M6, latch pairs | 4 × 0.75 µm | 2 × 1.5 µm | 3, unchanged |
| M1, M2 | 2 × 6 µm | unchanged | 12 |
| M7, M8 | 4 × 1.5 µm | unchanged | 6 |
| M9, M10 | 2 × 1.5 µm | unchanged | 3 |

The bound netlist is `comparator-sg13g2-d0e54c9-mt8-sw2-l2`, 34 finger
cards, SHA-256
`ce71022f932949f719f20481bb6c109f4598ccdd343a87235a563be3a97ccd1a`.
`sim/dut.json` binds it. The xschem schematic, `design/geometry.py`, both
exports and the drawn core carry the same counts, and `design/netlist.py`
and `layout/core/stitch.py` check them against each other.

The MT and MSW widths now differ from the port. The
[DR-0002](0002-reuse-sg13g2-latch.md) device-card test allows exactly those
two differences and pins the hash of the unchanged reference file.

`comparator_dut_analog` keeps the port's 40 µm tail and switch. It is not
this latch's front end, and after this change it does not carry this
latch's tail current either. No result here uses it.

## The steps

Each step is a per-finger netlist built by
[`sim/latchgeom/steps.py`](../../sim/latchgeom/steps.py) from a frozen copy
of the DR-0005 export. The table gives the slower of rising and falling
`dout` on the schematic at ss/−40 °C/1.32 V, ss/−40 °C/1.08 V and
tt/27 °C/1.20 V.

| Step | Change | Tail replica at ss/−40 (µA) | 50 mV (ns) | 0.1 mV (ns) | τ (ps) |
|---|---|---|---|---|---|
| `dr0005` | start | 80.63 | 1.551 / 1.439 / 1.136 | 2.196 / 2.739 / 1.716 | 85.8 / 243.0 / 85.9 |
| `sw2` | MSW 4 → 2 fingers | 80.63 | 1.101 / 1.088 / 0.831 | 1.694 / 2.300 / 1.352 | 81.4 / 233.2 / 78.9 |
| `mt8_sw2` | MT 4 → 8 fingers | 161.26 | 0.572 / 0.629 / 0.471 | 0.942 / 1.645 / 0.810 | 61.5 / 217.7 / 55.8 |
| `mt8_sw2_l2` | M3–M6 4 → 2 fingers | 161.26 | 0.571 / 0.625 / 0.470 | 0.920 / 1.507 / 0.794 | 57.3 / 181.3 / 53.3 |

- **Halve the switch.** DR-0005's ratio probe found a wider switch slower.
  Two fingers take 0.30 to 0.45 ns off the 50 mV time at the same tail
  current. The finger stays 10 µm wide, like the reference device.
- **Restore the tail current.** DR-0005 made MT four copies of the 10 µm
  reference, which halved the port's 160 µA. Eight copies give 161.26 µA
  in the ss/−40 °C replica and 172.50 µA at tt/27 °C, with the mirror still
  built from equal fingers. This is the largest step: 0.36 to 0.53 ns at
  50 mV.
- **Two latch fingers instead of four.** The total width stays 3 µm. τ at
  ss/−40 °C/1.08 V falls from 217.7 to 181.3 ps and the 0.1 mV time from
  1.645 to 1.507 ns. The 50 mV time moves by 4.1 ps or less. The drains
  on `ln` and `lp` stay shared.

Seven more legs ran at the same corners and are in the
[step tables](../../sim/latchgeom/campaigns/20270102-resize/steps.md).

- Six mirror fingers (`mt6_sw2`, `mt6_sw2_l2`) meet the three rows at the
  three corners before wires, with 1.827 and 1.697 ns at 0.1 mV at
  ss/−40 °C/1.08 V. At the 16 % that DR-0005's wires added there, those
  would be about 2.12 and 1.97 ns against 2.0 ns. Eight were taken.
- One switch finger (`mt8_sw1_l2`) is 40 to 60 ps faster again at 50 mV.
  It was not taken. A single finger cannot have the source at both ends,
  and the rows are met without it.
- One finger for every latch and reset device (`mt6_sw2_one`) has the
  lowest τ at ss/−40 °C/1.08 V, 177.5 against 186.8 ps, and the slowest
  50 mV time of the six-finger legs. A single finger has no shared drain
  column, so its drain junction is twice as large.

Widths of the input pair, latch pairs and reset devices were not searched.
[sg13g2-comparator#665](https://github.com/2AMLogic/sg13g2-comparator/issues/665)
lists those searches, on a schematic with one finger per device. This
record changes the tail branch and a finger count, for decision time.

## Evidence

The [resize record](../../sim/latchgeom/records/20270102-resize.md) holds
the runs. All grids ran on the Spot fleet with ngspice 47 at PDK
`f7bca32694fe3d58be0cc7d9df4b9f5db7161a14`.

**Rows 6 to 8 are met at all 45 points, on the schematic, on the extracted
devices and on the wired core, in both directions.** Every one of the 810
flips is valid. The slowest point of every row and copy is
ss/−40 °C/1.08 V.

| Copy | 50 mV, limit 1.5 ns | 0.1 mV, limit 2.0 ns | τ, limit 250 ps |
|---|---|---|---|
| Schematic, per finger | 0.625 ns | 1.507 ns | 181.3 ps |
| Extracted devices | 0.625 ns | 1.507 ns | 181.3 ps |
| Devices and wires | 0.720 ns | 1.747 ns | 218.1 ps |

The 50 mV time is also inside the 0.8 ns stretch value at all 45 points
on all three copies. The schematic and the extracted devices agree at
every point to the printed digit. The extraction binds 34 fingers to 12 devices with zero
mismatches in count or in `as/ad/ps/pd`. Wires add 56 to 102 ps at 50 mV
(13 to 18 %), 115 to 240 ps at 0.1 mV (16 to 21 %) and 8 to 37 ps of τ.
The core passes `klt drc --deck sg13cmos5l` with 33 of 45 curated rules
checked.

## What it costs

The same benches ran on the DR-0005 netlist and on this one. Kickback diagnostics and
power ran at 45 points. Noise and the corrected offset pilot ran at tt/27 °C/1.20 V,
ss/−40 °C/1.08 V and ff/125 °C/1.32 V, listed in that order.

| Quantity | DR-0005 | This record |
|---|---|---|
| Charge diagnostic, worse side (fC) | 23.40 to 31.28 | 20.50 to 28.35 |
| Residue diagnostic, 29 to 55 ns (µV) | 2.70 to 14.07 | 3.45 to 14.30 |
| Average power with the 20 µA reference (µW) | 27.73 to 38.81 | 26.86 to 36.18 |
| Noise σ, white part (mV) | 0.265 ± 0.017, no value, 0.352 ± 0.016 | 0.362 ± 0.017, 0.320 ± 0.024, 0.457 ± 0.023 |

- **Noise rose.** σ rose by 0.10 mV at tt/27 °C/1.20 V and at
  ff/125 °C/1.32 V, about four standard errors of the difference. The step
  that restores the tail current carries it: +0.09 and +0.07 mV, 2.5 and
  2.7 standard errors. The other two steps moved σ by 1.6 standard errors
  or less. With the static-bias flicker estimate of
  [DR-0004](0004-topology-comparison.md), 0.165 mV, the three points read 0.398,
  0.360 and 0.486 mV against row 5's 1.0 mV.
- **The cold slow point now has a noise value.** On the DR-0005 netlist 21
  of 800 grading trials had not resolved when the bench read the output.
  Here none is unresolved.
- **Neither kickback row has a grid verdict.** The archived measurements
  lack the required pre-edge outputs, crossings, pin inputs at the edge
  and 60 ns endpoints. The corrected ff/125 °C/1.32 V probe measured
  28.35 fC on a fresh driven decision, a miss of row 9's 25 fC. The peak
  excursions were 139.27 mV on `vinp` and 142.66 mV on `vinn`. Both
  floating inputs missed their tolerance and one output was already high,
  so row 10 has no value there.
- **Power fell** by 0.9 to 2.6 µW at every point.
- **Offset remains open.** The 200-draw runs used a 6 ns period with 2.9 ns
  high. Sixteen first crossings came after the clock had fallen fully.
  The [30 ns pilot](../../sim/latchgeom/campaigns/20270102-resize/steps.md#corrected-30-ns-pilot)
  uses four draws per point and cannot establish a change in spread.
  A new 200-draw comparison is needed.

**Later measurement.** The
[offset and kickback record](../../sim/latchgeom/records/20270102-steps-30ns.md)
fills both gaps at the three points. With 200 draws, σ moved from 2.80–2.81 mV
to 2.86–2.92 mV, less than one standard error. Row 9 is missed at
ff/125 °C/1.32 V on every step, 31.26 fC before the resize and 28.32 fC after
it, and DR-0005 also missed at tt/27 °C/1.20 V. Row 10 is met at all three
points. There is still no grid verdict for either kickback row.

Three points are not a grade of row 4 or row 5, which ask for 45. The SAR
ADC profile's noise row R1 (0.42 mV) has its own conditions and was not
run. The 0.457 mV at ff/125 °C/1.32 V is above that number under row 5's
conditions.

## Limits and remaining work

- **This is a wired core, not a block.** The output stage is schematic
  with one finger per device and no junction geometry. No full block is
  drawn. LVS and the full PDK DRC are outstanding.
- **The extraction is first order.** It leaves out lateral coupling, via
  resistance and diffusion and poly parasitics, so the wired delays may
  read low. The margins at ss/−40 °C/1.08 V are 253 ps on the 0.1 mV row
  and 32 ps on τ. A full extraction could use them up.
- **The statistical rows are not graded.** Noise and offset ran at three
  points, not 45.
- Kickback, the SAR ADC profile rows and the input common-mode range are
  not changed by this record. No profile row has been graded on this
  netlist.

The DR-0005 netlist, its campaigns and its records stay as they are.
`sim/latchgeom/reference/comparator-dr0005.spice` keeps that export so
its decks rebuild byte for byte.
