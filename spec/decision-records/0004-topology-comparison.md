# DR-0004: a second stage or a preamplifier for noise and kickback together

Status: proposed

Process record: it changes no spec row and no bound. Every figure here is
graded against `spec/target-spec.md` as it stands. Issue
[#5](https://github.com/2AMLogic/sg13cmos5l-comparator/issues/5).

## Decision

1. **The preamplifier ahead of the unchanged latch is the circuit carried
   forward for the kickback miss.** Of the three circuits it is the only one
   inside the 25 fC limit at all three points run first, at 3.7 to 5.3 fC,
   with timing inside rows 6 to 8 and a noise bound of at most 0.58 mV.
   On the 45-point grid its kickback is 3.66 to 5.35 fC at every point. Its
   noise bound is 0.287 to 0.617 mV at the 15 grid points whose noise run
   returned; the other 30 have no noise value yet.
2. **It is a candidate, not the bound design.** `sim/dut.json` still names
   the latch. Before the preamplifier can replace it, it needs fingers and
   junction geometry by the method of DR-0005, offset with mismatch on, and
   the input common-mode range. None of that is done here.
3. **The double-tail latch is dropped.** It keeps the input stage and so
   keeps the kickback: 23.1 to 31.8 fC against the baseline's 23.5 to
   31.5 fC. It is faster, which is not the miss being solved.
4. **Neither candidate is needed for noise, on this evidence.** With a
   thermal noise source on every transistor the unchanged latch is at 0.26
   to 0.41 mV. The 1.305 mV that made noise a miss on the sibling comes from
   a flicker density used as white noise (below). The preamplifier makes
   noise worse, 0.30 to 0.56 mV, and stays inside the 1.0 mV target at the
   three points and at the 15 grid points that returned. None of these
   figures is a row 5 grade yet.
5. **No target changes.** The preamplifier's supply power is 48 to 74 µW
   against the baseline's 28 to 39 µW. Row 11 has no target; its 20 µW
   stretch is missed by all three circuits.
6. **Open before ratification: nothing from the 45-point noise run.** Its
   third collection has all 45 points (second addendum); the first and the
   second left 30 and 16 outstanding. Items 1 and 4 and the section "45
   points" quote the first collection; the second addendum has the complete
   figures.

## What was compared

Three circuits behind the same `comparator_dut` pins, through the same
benches, at the same conditions, all schematic with `ng=1` and no junction
geometry:

| Circuit | Netlist | What changes |
|---|---|---|
| baseline | `sim/topology-comparison/netlists/baseline.spice` | nothing: the latch of DR-0002 as it was before DR-0005, one finger per device |
| double-tail | `design/candidates/doubletail.spice` | the input stage no longer feeds the latch sources; its drains gate a second, separately clocked latch |
| preamplifier | `design/candidates/preamp.spice` | an always-on differential pair with triode PMOS loads drives the unchanged latch |

Each candidate was drawn in xschem, netlisted with `klt netlist`
(`design/netlist.py --candidate <name>`), and sized once by the rules in
[`design/candidates/README.md`](../../design/candidates/README.md). The input
pair, bias device and clocked switch keep the widths of the baseline, so
nothing in `sg13g2-comparator#665` is repeated.

One size was corrected before any recorded run. The preamplifier was first
drawn with a 20 µm tail device, which is 40 µA. An exploratory run, not
committed, showed its load leaving triode at ss / 125 °C / 1.08 V. The tail
was set equal to the bias device (20 µA) and the load rule was written down.
No other width was tried and none was searched.

Method, benches and the rule for the pick:
[`sim/topology-comparison/README.md`](../../sim/topology-comparison/README.md).
The rule was committed (`864954e`) and pushed before any 45-point request of
this study was built.

## Headroom at 1.08 V, slow, −40 °C, 0.600 V common mode

One run per line on this PDK's models (`sim/topology-comparison/headroom/`).

**Preamplifier**, operating point:

| Quantity | ss / −40 °C / 1.08 V | ss / 125 °C / 1.08 V |
|---|---|---|
| Tail current | 17.05 µA | 20.57 µA |
| Tail device: V_DS against V_DSsat | 0.227 V against 0.106 V | 0.332 V against 0.169 V |
| Input pair: V_GS against V_TH | 0.373 V against 0.386 V | 0.268 V against 0.293 V |
| Input pair: V_DS against V_DSsat | 0.776 V against 0.090 V | 0.599 V against 0.148 V |
| Input pair g_m, per side | 0.269 mS | 0.194 mS |
| Output common mode | 1.003 V | 0.931 V |
| Load drop | 0.077 V | 0.149 V |

Small-signal gain at ss / −40 °C / 1.08 V: 2.46 at 10 kHz, 2.41 at 100 MHz,
2.10 at 300 MHz, 1.10 at 1 GHz. The tail and the pair are saturated with more
than 0.12 V to spare. The pair runs in weak inversion (V_GS below V_TH). The
second column is the point where the triode load drops most.

**Double-tail and baseline**, one strobe with 1 mV at the input:

| Quantity | double-tail | baseline |
|---|---|---|
| Tail current while integrating | 143 µA | 147 µA |
| Bias device: V_DS against V_DSsat | 0.142 V against 0.124 V | 0.146 V against 0.124 V |
| Input pair V_TH, g_m | 0.378 V, 1.06 mS | 0.379 V, 1.01 mS |
| Integration time | 504 ps | 424 ps |
| Differential signal at the end of integration | 3.48 mV | 6.65 mV |
| Decision time | 0.80 ns | 1.26 ns |
| Correct decision | yes | yes |

The bias device of both has 0.02 V of margin over saturation at this point.
That is the baseline's own first stage, unchanged, so the double-tail adds no
headroom problem and removes none.

**Neither option is dropped for headroom.** Both bias and decide at the
low-headroom point.

## Three points, three circuits

Record: [`sim/topology-comparison/records/20270101-three.md`][three]. Every
run is a batch-fleet job on ngspice 47 and the pinned PDK commit. Noise is 464
whole-circuit trials per point and circuit: 64 pilot trials choose the rung
pair, 400 fresh trials per rung give σ. `U` adds the flicker estimate.

| Point | Circuit | t_d 50 mV (ns) | t_d 0.1 mV (ns) | τ (ps) | Kickback (fC) | Noise σ (mV) | U (mV) | Power (µW) |
|---|---|---|---|---|---|---|---|---|
| tt / 27 °C / 1.20 V | baseline | 0.710 | 1.106 | 62.0 | **27.10** | 0.312 ± 0.014 | 0.353 | 32.4 |
| | double-tail | 0.539 | 0.773 | 36.8 | **27.37** | 0.297 ± 0.014 | 0.340 | 44.5 |
| | preamplifier | 0.582 | 1.063 | 74.9 | 4.55 | 0.375 ± 0.017 | 0.410 | 59.1 |
| ss / −40 °C / 1.08 V | baseline | 0.811 | 1.662 | 167.3 | 23.49 | 0.257 ± 0.016 | 0.306 | 27.9 |
| | double-tail | 0.569 | 1.153 | 125.6 | 23.14 | 0.278 ± 0.019 | 0.323 | 33.9 |
| | preamplifier | 0.743 | 1.572 | 178.6 | 3.66 | 0.298 ± 0.021 | 0.341 | 48.3 |
| ff / 125 °C / 1.32 V | baseline | 0.661 | 0.963 | 47.6 | **31.46** | 0.410 ± 0.020 | 0.442 | 38.8 |
| | double-tail | 0.551 | 0.711 | 21.7 | **31.78** | 0.352 ± 0.016 | 0.388 | 61.4 |
| | preamplifier | 0.505 | 0.842 | 51.9 | 5.35 | 0.555 ± 0.032 | 0.579 | 73.6 |
| Limit | | ≤ 1.5 | ≤ 2.0 | ≤ 250 | ≤ 25 | | ≤ 1.0 | open |

Bold is a miss. Power is the supply integral at 33.3 MHz and includes the
bias reference and the preamplifier's steady current: the static supply
current is 20.2 to 20.9 µA for the baseline and the double-tail, and 37.2 to
44.4 µA for the preamplifier.

Controls, every circuit and point: with every source scaled to zero, four
samples give the same decision at every rung and every raw source value is
zero; at nominal density every source is active (33 of 33, 33 of 33, 44 of
44). One zero-noise case does not decide: the double-tail at
ss / −40 °C / 1.08 V with 0 mV at the input stays undecided in the window in
all four samples. With noise on, all 464 trials at that rung decide.

What the three points show:

- **Kickback follows the first stage.** The double-tail keeps the baseline's
  input stage and has the baseline's kickback, within 0.4 fC at each point.
  The preamplifier puts an always-on pair between the pins and the clocked
  stage and cuts the charge to 3.7 to 5.3 fC, under the 8 fC stretch.
- **The preamplifier costs noise and power.** Its σ is above the baseline's
  at all three points (0.555 against 0.410 mV at the worst one), and its
  supply power is 1.7 to 1.9 times the baseline's.
- **The double-tail is faster** (t_d at 0.1 mV 0.71 to 1.15 ns against 0.96
  to 1.66 ns) and no quieter within the error of these runs.
- **The baseline's noise bound is 0.31 to 0.44 mV here**, inside the 1.0 mV
  target. See "The sibling's noise figure" below before reading that as a
  pass.

## The pick

The rule is in [`sim/topology-comparison/README.md`][rule]. It was committed
in `864954e` at 19:27 UTC on 2027-01-01 and says what had been run by then:
the headroom points, one typical-corner timing and kickback run of each
candidate, and the preamplifier's three-point kickback run. No noise result
existed. Applied to the table above:

| Circuit | Noise misses | Kickback misses | Timing misses | Eligible |
|---|---|---|---|---|
| baseline | 0 of 3 | 2 of 3 | 0 of 3 | (not a candidate) |
| double-tail | 0 of 3 | 2 of 3 | 0 of 3 | no |
| preamplifier | 0 of 3 | 0 of 3 | 0 of 3 | yes |

Exactly one candidate is eligible, so clause 2 picks the **preamplifier**.
The pick and the three-point envelopes were committed (`5823dc1`) before the
45-point requests were built.

## 45 points, the preamplifier

Record: [`sim/topology-comparison/records/20270101-grid.md`][grid]. The grid
is the five process corners, three supplies and three temperatures of the
latch baseline.

| Row | Quantity | Range over 45 points | Limit | Verdict |
|---|---|---|---|---|
| 6 | Decision time, 50 mV | 0.442 to 0.790 ns | ≤ 1.5 ns | inside at 45 of 45 |
| 7 | Decision time, 0.1 mV | 0.817 to 1.572 ns | ≤ 2.0 ns | inside at 45 of 45 |
| 8 | τ | 51.9 to 178.6 ps | ≤ 250 ps | inside at 45 of 45 |
| 9 | Kickback charge | 3.66 to 5.35 fC | ≤ 25 fC (stretch ≤ 8 fC) | inside both at 45 of 45 |
| 11 | Supply power | 48.3 to 73.6 µW | open (stretch ≤ 20 µW) | stretch missed at 45 of 45 |
| 5 | Noise | σ 0.235 to 0.594 mV, `U` 0.287 to 0.617 mV at the 15 points that returned | ≤ 1.0 mV (stretch ≤ 0.6 mV) | `U` inside the target at 15 of 15; **30 of 45 have no value** |

Every timing and kickback point passed its output gates. The kickback residue
is at most 1.8 µV. The latch baseline on the same grid and benches is at 23.5
to 31.5 fC and misses the limit at 38 of 45 points
(`sim/klt-corner-verification/records/`). Rows 6 to 8 are not graded by these
numbers: the netlist has no fingers and no junction geometry.

Controls at all 45 points: the zero-noise runs give the same decision in every
sample at every rung with every source at zero, and all 44 sources are active
at nominal density.

**The 45-point noise run is incomplete.** It was submitted as six fleet jobs.
15 of 45 points returned all 464 trials and are valid; the largest σ among
them is 0.594 ± 0.036 mV at ss / 125 °C / 1.32 V, and `U` is above the 0.6 mV
stretch at 1 of them. The other 30 points have no noise value: their jobs were
still waiting for fleet capacity, or still running, when this record was
written. The record lists each point and each job. The shard map is committed
so that the run can be re-attached instead of repeated
(`sim/topology-comparison/README.md`).

*The run is complete as of the third collection; the second addendum below
has all 45 points and supersedes the counts of this paragraph and of the
table above.*

Two grid points repeat points of the three-point run with fresh trials, and
agree within the errors: 0.304 ± 0.014 against 0.298 ± 0.021 mV at
ss / −40 °C / 1.08 V, and 0.518 ± 0.028 against 0.555 ± 0.032 mV at
ff / 125 °C / 1.32 V. Noise rises with temperature: every point at 125 °C that
returned is at 0.45 mV or more, every point at −40 °C at 0.31 mV or less.

## What the noise figures are, and are not

Each trial is one strobe of the whole circuit with a white current source
across every transistor, in both clock phases, and no source at the input
pins. Mismatch is off. `trnoise` cannot be seeded on ngspice 47, so the seed
20260916 is recorded and the precision rests on the trial count. Every sample
reports raw source values and a repeated draw refuses the point.

They are **not a row 5 grade**, for three reasons:

1. Row 5 asks for 45 points. 15 of 45 returned for the preamplifier; the
   baseline and the double-tail have three.
2. Row 5 asks for a measured bound on every omitted source. Flicker noise is
   omitted, and what stands in for it is an estimate at a static bias
   (0.165 mV, 0.082 mV for the preamplifier circuit; the method note shows
   the arithmetic).
3. One conductance per device and phase is used at every point, calibrated at
   tt / 27 °C / 1.20 V.

## The sibling's noise figure

`sg13g2-comparator` reports 1.305 mV for the whole latch and grades it a miss
of its noise target. Its input noise density, 36.27 nV/√Hz, is index 120 of a
`dec 20 1 1e9` output spectrum of the loop-broken sub-model, which is 1 MHz,
divided by the gain. Repeated here on the ported netlist the same analysis
gives 59.46 nV/√Hz and gain 1.639, so the same 36.27 nV/√Hz
(`sim/topology-comparison/calibration/submodel-spectrum.txt`). But the
spectrum falls as 1/f from 1 Hz through 1 MHz and is still falling there. It
levels near 7.5 to 8.2 nV/√Hz between 100 MHz and 1 GHz. So the number the
sibling injects as white noise over the whole band is a flicker value, 4.4 to
4.9 times the thermal floor.

A control run shows the size of it on one circuit and one bench. The ported
latch, with the sibling's injection (that density at the pins plus its
internal block, ±1 mV rungs, 400 trials per rung), gives 1.240 ± 0.077 mV at
tt / 27 °C / 1.20 V, 1.260 ± 0.079 mV at ss / −40 °C / 1.08 V and
1.465 ± 0.104 mV at ff / 125 °C / 1.32 V. That agrees with the sibling's
1.305 mV. The same latch with a thermal source on every transistor gives
0.312, 0.257 and 0.410 mV.

This matters for the premise of issue #5. The kickback miss is real on this
PDK (38 of 45 points in the latch baseline). The noise miss was inherited
from the sibling's figure, and on this evidence it is a calibration effect:
the unchanged latch is at 0.31 to 0.44 mV at the three points. That is not
yet a row 5 pass, for the reasons in the section above.

## What is not shown

- **Fingers and junctions.** All three netlists are `ng=1` without junction
  geometry. No timing figure here grades a timing row. While this study ran,
  DR-0005 drew the latch core with fingers and junctions and bound that
  netlist in `sim/dut.json`. It reports 1.551 ns for the slower 50 mV decision
  at ss / −40 °C / 1.32 V with devices alone, over the 1.5 ns limit. The
  baseline here is the latch before that change, pinned in
  `sim/topology-comparison/netlists/`, and the regeneration bench used here
  times the rising output only. None of the three circuits carries the cost
  DR-0005 measured. The preamplifier
  drives the latch input pair's gate capacitance with 0.1 to 0.2 mS of load
  conductance, and drawn junctions on `pop`/`pon` will slow it.
- **Offset.** Not run. Mismatch is off in every run here. The preamplifier
  adds its own pair and loads; the double-tail adds `M11`/`M12`.
- **Input common-mode range.** One common mode, 0.600 V.
- **Layout, extraction, DRC, LVS** of either candidate.
- **Kickback residue of the double-tail at ss / −40 °C / 1.08 V.** Its
  decision with the large floating source did not reach the rail in the
  window, so that point has no residue value.
- **The 45-point run**: see above for what returned.

## Evidence

| What | Where |
|---|---|
| Candidate schematics, netlists, sizing rules | `design/candidates/` |
| Bindings | `sim/candidates/*.dut.json` |
| Baseline netlist as simulated | `sim/topology-comparison/netlists/` |
| Method and the rule | `sim/topology-comparison/README.md` |
| Headroom runs | `sim/topology-comparison/headroom/` |
| Density calibration, γ, spectra | `sim/topology-comparison/calibration/` |
| Noise source lists | `sim/noise/*.json` |
| Three-point requests and envelopes | `sim/topology-comparison/campaigns/20270101-three/` |
| Three-point record | `sim/topology-comparison/records/20270101-three.md` |
| 45-point requests, envelopes, record | `sim/topology-comparison/campaigns/20270101-grid/`, `sim/topology-comparison/records/20270101-grid.md` |
| 45-point noise run, complete | `sim/topology-comparison/records/20270101-grid-6of6.md` |
| Tests | `sim/tests/test_topology.py` |

## Addendum: a later collection of the 45-point noise run

A later collection of the same run, with four of the six jobs finished, is
recorded in [`sim/topology-comparison/records/20270101-grid-4of6.md`][later].
29 of 45 points are valid. σ is 0.235 to 0.594 mV, the largest being 0.594 ±
0.036 mV at ss / 125 °C / 1.32 V. `U` is 0.287 to 0.617 mV: inside the 1.0 mV
target at 29 of 29, and above the 0.6 mV stretch at 1 (`ss/125/1.32`). The
other 16 points still have no noise value: `ff/-40/1.08`, `ff/-40/1.20`,
`ff/-40/1.32`, `ff/27/1.08`, `ff/27/1.20`, `ff/27/1.32`, `sf/-40/1.20`,
`sf/-40/1.32`, `sf/125/1.08`, `sf/125/1.20`, `sf/125/1.32`, `sf/27/1.08`,
`sf/27/1.20`, `sf/27/1.32`, `tt/125/1.20`, `tt/125/1.32`. Their jobs had not
been run by the fleet when this step ended. Decision item 6 stands, with 16
points outstanding instead of 30.

The first collection stays as evidence: its envelope is
`campaigns/20270101-grid/preamp/noise.collected-2of6.envelope.json.gz`, the
one the record `20270101-grid` names by sha256. The numbers in the sections
above are that first collection's and are not rewritten here.

## Addendum: the 45-point noise run complete

The third collection of the same run is recorded in
[`sim/topology-comparison/records/20270101-grid-6of6.md`][final]. It supersedes
the point counts of items 1 and 4 and of the section "45 points, the
preamplifier" above. Those figures stay as the first collection had them;
the first and second collections keep their envelopes and their records.

All 20,880 trials are present: 45 points of 464, each point and trial id
once, no error placeholder, 464 distinct draws at every point and no
unresolved trial at the chosen pair. Every point passed its output gates.
The run is the six fleet jobs of the first submission. The four that had
finished were collected, not repeated. The two the fleet had not run,
`klt-sim-f6d30854b2e13d1dcf9f4f475849` and
`klt-sim-f6d30854b2e13d1d4b1f36439c4c`, were launched again under their own
ids from the committed shard map (`sim/topology-comparison/README.md`,
"Finishing a noise run collected before every shard"). Each ran about
19 minutes on ngspice 47 and the pinned PDK commit.

| Row | Quantity | Over 45 points | Limit | Verdict |
|---|---|---|---|---|
| 5 | Noise σ | 0.235 to 0.594 mV, mean 0.386 mV | | |
| 5 | Noise `U` | 0.287 to 0.617 mV | ≤ 1.0 mV (stretch ≤ 0.6 mV) | inside the target at 45 of 45; above the stretch at 1 of 45 |
| 9 | Kickback charge | 3.66 to 5.35 fC | ≤ 25 fC (stretch ≤ 8 fC) | inside both at 45 of 45 |
| 5 and 9 | `U` ≤ 1.0 mV and kickback ≤ 25 fC at the same point | | | 45 of 45 |

- **Worst point:** `ss/125/1.32`, σ 0.594 ± 0.036 mV, `U` 0.617 mV. It is
  the only point above the 0.6 mV stretch, by 0.017 mV, about half a
  standard error. The next largest are `ss/125/1.20` at 0.599 mV and
  `tt/125/1.20` at 0.570 mV. No point is above the 1.0 mV target.
- **Invalid points:** none. Every point has its verdict.
- **Grid mean of σ:** 0.386 mV, against 0.385 over the 29 points of the
  second collection. By temperature, 15 points each: 0.292 mV at −40 °C,
  0.363 mV at 27 °C and 0.504 mV at 125 °C. Every point at 125 °C is at
  0.442 mV or more and every point at −40 °C at 0.331 mV or less. By process
  the means run from 0.367 mV (`fs`) to 0.395 mV (`ss`); by supply 0.366 mV
  at 1.08 V, 0.389 mV at 1.20 V and 0.404 mV at 1.32 V.
- **Pairs:** the pilot trials chose ±0.2 mV at 10 points and ±0.5 mV at 35;
  none needed ±1 mV. The largest standard error of σ is 0.036 mV.
- **Controls** at all 45 points: with every source at zero the decision is
  the same in every sample at every rung, and all 44 sources are active
  with noise on. These are the envelopes of the first collection, reused.
- **Agreement with the three-point run**, on fresh trials: 0.368 ± 0.017
  against 0.375 ± 0.017 mV at tt / 27 °C / 1.20 V, 0.304 ± 0.014 against
  0.298 ± 0.021 mV at ss / −40 °C / 1.08 V, and 0.518 ± 0.028 against
  0.555 ± 0.032 mV at ff / 125 °C / 1.32 V.

**The choice still holds, and nothing in it changes.** The preamplifier is
inside the 25 fC limit and the 1.0 mV target at every one of the 45 points,
under the study's assumptions: a thermal source on every transistor, one
calibrated density per device and phase, mismatch off, the flicker estimate
in `U`, and a schematic netlist with one finger per device and no junction
geometry. The baseline's kickback miss at 38 of 45 points is unchanged. This
completes the comparison that item 1 and the rule for the pick were waiting
for. It does not make the preamplifier the bound design (item 2), and it is
not a row 5 grade: of the three reasons in "What the noise figures are, and
are not", the first now reads that the preamplifier has 45 points and the
baseline and the double-tail have three, and the other two stand. The noise
stretch is missed at one point, which is a stretch and not the target. A
measured miss would have been recorded here the same way; there is none.

[three]: ../../sim/topology-comparison/records/20270101-three.md
[grid]: ../../sim/topology-comparison/records/20270101-grid.md
[rule]: ../../sim/topology-comparison/README.md#rule-for-picking-the-option
[later]: ../../sim/topology-comparison/records/20270101-grid-4of6.md
[final]: ../../sim/topology-comparison/records/20270101-grid-6of6.md
