# Topology comparison (issue #5)

Three circuits run through the same benches: the latch baseline, a
double-tail latch and a static preamplifier ahead of that latch
(`design/candidates/`). Each is bound by a file in `sim/candidates/`.

**The baseline is the latch before DR-0005**: one finger per device, no
junction geometry, pinned in [`netlists/`](netlists/README.md). The study was
run before `sim/dut.json` was bound to the finger-and-junction netlist, and
the two candidates have the same one-finger treatment. Nothing here was run on
the netlist of DR-0005.
Results are in `records/`; the decision is
[DR-0004](../../spec/decision-records/0004-topology-comparison.md).

All three netlists are schematic, `ng=1`, no junction geometry. Per
`spec/target-spec.md`, such a netlist does not grade a timing row.

## Order of work

1. **Headroom** (`headroom/`): one operating point or one strobe per request at
   ss, −40 °C, 1.08 V, 0.600 V common mode, run on this host
   (`topology.py headroom`).
2. **Three points** (`campaigns/20270101-three/`): tt/27 °C/1.20 V,
   ss/−40 °C/1.08 V and ff/125 °C/1.32 V, every bench on every circuit. The
   second is the low-headroom point the issue names. The third has the largest
   kickback charge of the latch baseline.
3. **The rule below picks one option.** It was committed before any 45-point
   request of this study was built.
4. **45 points** (`campaigns/20270101-grid/`) for the picked option only.

## Rule for picking the option

Written after the headroom runs and after one typical-corner run of each
candidate's timing and kickback benches, and after the preamplifier's
three-point kickback run. No noise result and no three-point timing result
existed yet.

A point counts for a circuit only if its output gates pass: a fresh, correct
decision in the timing bench and the 1 kΩ output gate in the kickback bench.

1. A candidate is **eligible** if, at all three points, kickback charge is at
   or below 25 fC, the noise upper bound `U` is at or below 1.0 mV, and the
   decision-time and τ limits of rows 6 to 8 are met.
2. If exactly one candidate is eligible, it is picked. If both are, the one
   with the lower average power (supply integral) at tt/27 °C/1.20 V is picked.
3. If neither is eligible, the candidate that misses fewer of the two targets
   the issue is about (noise, kickback), counted over the three points, is
   picked. A tie goes to the lower power. The record then says that neither
   candidate meets both.
4. The latch baseline is graded by the same two targets. If it meets both at
   all three points, the record says that no topology change is needed for
   them, and the 45-point run still covers the candidate picked by 1 to 3.

Power has no target (row 11 is open), so it only breaks ties.

## Benches

| Bench | Source | Changed here |
|---|---|---|
| regeneration (decision time, τ, power) | `sim/kltsim/benches/regeneration.*` | nothing |
| kickback (direct charge, residue) | `sim/kltsim/benches/kickback.*` | nothing |
| noise | `sg13g2-comparator` `transient_noise_full` at `d0e54c9` | sources, rungs, timing; see below |

Average power is the supply integral of the regeneration bench. The supply of
instance A feeds the whole DUT and its bias reference, so the preamplifier's
steady current is in it.

## Noise bench

ngspice puts no device noise into a transient. Each trial is one strobe of the
whole circuit with a white current source across every transistor
(`sim/kltsim/noise.py`). One `klt sim` Monte Carlo sample is one trial, as on
the sibling. Mismatch is off.

- **Sources** (`sim/noise/<dut>.json`): every transistor of the DUT is listed
  once. The density is `sqrt(4kT·γ·g)`, with one `g` for the evaluate phase and
  one for the reset phase, each gated by the clock. No source sits at the input
  pins: the input pair is injected like every other device.
- **`g`** (`calibration/<circuit>.tt_1p20_27.json`, `topology.py calibrate`):
  `|gm| + |gds|` from one noise-free transient at tt/27 °C/1.20 V and +1 mV.
  Evaluate: time average from the clock crossing half supply until the
  regenerating nodes differ by 100 mV. Reset: the value 0.1 ns before the clock
  ramp. The same `g` is used at every point, as the sibling uses one density.
  It was not recalibrated per point; on the sibling the latch conductances move
  by about ±20 % between extreme corners, which is ±10 % in density.
- **γ** (`calibration/device-noise.txt`, `calibration/probe.sh`): the PDK
  model's drain noise over `4kT·gm` is 0.60 to 1.01 for the NMOS sizes used and
  1.14 to 1.81 for PMOS, at 100 MHz and 10 GHz. The bench uses 1.0 and 1.5.
- **Timing**: clock ramp at 1 ns, decision read at 4 ns, 20 ps noise samples and
  20 ps largest step, `reltol=1e-2` (the sibling's settings, strobe unchanged).
- **Rungs**: 0, ±1 mV as the spec starts, plus ±0.2 and ±0.5 mV, all in every
  sample. Samples 0 to 63 are the pilot: they only choose, per point, the
  symmetric pair whose fractions lie nearest 16 % and 84 %. The 400 samples
  after them are the grading trials, and σ is the two-rung probit estimate of
  the spec on that pair. The ±1 mV counts of the grading samples are reported
  as well.
- **Seed**: `monte_carlo.seed = 20260916` is recorded. `trnoise` ignores it on
  ngspice 47 (`klt sim` says so in each envelope), so precision rests on the
  trial count. Every sample reports three raw source values; a point with a
  repeated triple is refused.
- **Controls**: `noise_zero` scales every source to zero and must give the same
  decision in every sample at every rung. `noise_activity` reports the rms of
  every source at nominal density.

### What the noise number leaves out

- **Flicker noise.** The sources are white. Flicker is slow against one strobe
  and acts as a drifting offset. The record states an estimate from the PDK
  model, keeps it out of σ, and adds it in quadrature to give `U` (below).
- **Induced gate noise.** Not injected. At the input pins it drives ideal
  sources in this bench and changes nothing.
- **Time variation of `g`** within a phase, and its change with corner.

So the figures here rank the three circuits under one method. They are not a
row 5 grade: row 5 needs a measured bound on what is omitted, and here `U`
stands on an estimate. The 45 points exist for the preamplifier only
(`records/20270101-grid-6of6.md`); the baseline and the double-tail have three.

### Flicker estimate in `U`

`U = sqrt(σ² + σ_f²)` with `σ_f` = 0.165 mV for every circuit. That is the
loop-broken sub-model's input density, which is 1/f up to 1 MHz
(36.27 nV/√Hz there, `calibration/submodel-spectrum.txt`), integrated from
1 Hz to 1 GHz. It is an estimate at a static bias, not a measurement on the
clocked circuit. Row 5 asks for a measured bound, so `U` here is not a row 5
bound.

The preamplifier stage alone, with the latch in reset
(`calibration/preamp-spectrum.txt`), has 8.64 µV/√Hz at 1 Hz at its input and
a gain of 2.29. Over the same band that is 0.039 mV, and with the latch's
figure divided by the gain the whole preamplifier circuit comes to 0.082 mV.
The record still uses 0.165 mV for it, the larger figure. The double-tail's
second stage was not estimated separately; it carries the baseline's figure.
The same file puts the stage's thermal floor at 14.1 nV/√Hz at the input,
against 7.5 to 8.2 nV/√Hz for the latch sub-model.

### The sibling's input density

`sg13g2-comparator` takes its input noise density from the loop-broken
sub-model: output spectrum index 120 of a `dec 20 1 1e9` sweep, which is
1 MHz, divided by the gain. `calibration/submodel-spectrum.txt` repeats that
analysis here and gives the same 59.46 nV/√Hz and gain 1.639, so 36.27 nV/√Hz.
The spectrum falls as 1/f from 1 Hz to 1 MHz and is still falling there; it
levels near 7.5 to 8.2 nV/√Hz between 100 MHz and 1 GHz. The 1 MHz value is
flicker noise, and the sibling injects it as white noise over the whole band.

`noise_sib` runs the baseline with the sibling's injection (that pin density
plus its internal block) as a control, to show what the port gives under the
sibling's calibration.

## Reproduce

```sh
source sim/env.sh
python3 design/netlist.py --candidate doubletail --check
python3 sim/kltsim/topology.py headroom sim/topology-comparison/headroom
python3 sim/kltsim/topology.py calibrate --dut sim/candidates/baseline.dut.json \
    --decision-nodes x1.ln,x1.lp --out <file>
python3 sim/kltsim/topology.py allocate --dut sim/candidates/baseline.dut.json \
    --calibration <file>
python3 sim/kltsim/topology.py build <campaign>/<circuit> --dut <binding> \
    --points three --runs regeneration,kickback,noise,noise_zero,noise_activity
(cd <campaign>/<circuit> && klt sim <run>.request.json --backend batch \
    --require-pdk-match --wait-for-capacity 600 -o artifacts/<run> \
    --report-out <run>.envelope.json)
python3 sim/kltsim/topology_report.py <campaign>
```

The headroom requests are single points with `backend: local`. Everything else
goes to the batch fleet.

### Finishing a noise run collected before every shard

The 45-point noise run is six fleet jobs (`--hosts 6`). When a record lists
shards as not collected, the run's shard map is committed next to the request
as `noise.batch-shards.json.gz`. From a fresh checkout, `--resume` on the
directory that holds the map finished the run (2027-01-01, with `sim/env.sh`
sourced):

```sh
cd sim/topology-comparison/campaigns/<id>/<circuit>
mkdir -p artifacts/noise
gunzip -c noise.batch-shards.json.gz > artifacts/noise/batch-shards.json
klt sim noise.request.json --backend batch --resume --hosts 2 --timeout-s 300 \
    --require-pdk-match --wait-for-capacity 600 -o artifacts/noise \
    --report-out artifacts/noise.resumed.envelope.json.gz
```

The map as committed had four shards `collected`, one `submitted` and never
launched, and one left `launching` when the client was stopped. Neither of
the two had an instance: `klt sim --job-status <id>` read both `pending`,
never started, and `--list-jobs` did not list them. `--resume` then

- harvested the 13,920 units of the four `collected` shards without running
  them again;
- launched the `submitted` shard under its recorded job id; and
- probed the `launching` shard, found no `status.json` and no instance, and
  launched that recorded job id again in the same run.

Nothing was uploaded or billed twice. `--hosts 2` keeps each outstanding
shard's unit list as recorded, so each planned group matches its recorded job
and is launched under that job's id. With `--hosts 6` the plan re-splits the
never-launched shard's units over the free hosts as new jobs: the same
trials under new job ids. A plain `--attach <map>` launches the `submitted`
shard but waits only 600 s for a `launching` one, so it leaves that shard for
a second `--resume`. `--wait-for-capacity` applies to `--resume` and is
ignored with `--attach`: both launches were refused with `batch_no_capacity`
(`shared_vcpu_budget`) before they landed, about 3 and 14 minutes in.

The partly collected envelopes stay as evidence, each under its own name,
and the finished run has its own record:
`python3 sim/kltsim/topology_report.py <campaign> <record-name>`.
The tool reads `noise.envelope.json.gz`, so the finished collection takes
that name and the earlier one is copied to
`noise.collected-<n>of6.envelope.json.gz` first.

`campaigns/20270101-grid/preamp/` holds three collections of one run:

| File | Jobs collected | Record |
|---|---|---|
| `noise.collected-2of6.envelope.json.gz` | 2 of 6 | `records/20270101-grid.md` (names it by sha256) |
| `noise.collected-4of6.envelope.json.gz` | 4 of 6 | `records/20270101-grid-4of6.md` |
| `noise.envelope.json.gz` | 6 of 6 | `records/20270101-grid-6of6.md` |

`noise.batch-shards.json.gz` is the map as the second collection left it,
the one the resume was run from. A finished run retires its map, so the
finished run's six job ids are in its envelope (`environment.remote`).
