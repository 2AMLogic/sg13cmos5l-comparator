# sim

ngspice testbenches and results. `harness/` is the runner (`harness/README.md`);
`kltsim/` builds the `klt sim` latch benches (below).
Each experiment is `<slug>/testbench/`, with `records/`, `corners/` and
`netlist-snapshots/` added by recorded runs. Records are append-only.

| File | What it pins |
|---|---|
| `pdk.json` | IHP-Open-PDK `dev` commit, the model library, the OSDI object the harness loads |
| `toolchain.json` | ngspice floor (43; ngspice 42 cannot load these models) |
| `env.sh` | finds the PDK and refuses a wrong one (copied from `sg13cmos5l-bandgap`) |

## From a clean checkout

Needs `git`, Python 3.9+, ngspice 43+ built with OSDI, and network access.
Run everything from the repo root.

If a PDK store already holds the pinned `ihp-sg13cmos5l`, `ihp-sg13g2` and
`psp103.osdi` under `~/share/pdk` (the fleet does), skip to "Run".

### PDK and compiled models

The PDK ships Verilog-A but no `.osdi` files at this commit. The build script
is `sg13g2-bandgap`'s, at the commit `sg13cmos5l-bandgap` uses; it downloads a
checksum-checked `openvaf-r` and `libLLVM`.

```sh
git init -q sim/build/IHP-Open-PDK
git -C sim/build/IHP-Open-PDK fetch -q --depth 1 https://github.com/IHP-GmbH/IHP-Open-PDK f7bca32694fe3d58be0cc7d9df4b9f5db7161a14
git -C sim/build/IHP-Open-PDK checkout -q FETCH_HEAD

git clone -q https://github.com/2AMLogic/sg13g2-bandgap sim/build/sg13g2-bandgap
git -C sim/build/sg13g2-bandgap checkout -q 66f9d846130fc6f06ecaa24b1021c3304496f6b9
PDK_ROOT="$PWD/sim/build/IHP-Open-PDK" PDK=ihp-sg13cmos5l \
  SG13G2_TOOLS_CACHE="$PWD/sim/build/cache" \
  sim/build/sg13g2-bandgap/sim/tools/build-osdi.sh
```

`env.sh` looks in `sim/build/IHP-Open-PDK` first. An exported `PDK_ROOT` wins.

### Run

```sh
source sim/env.sh
export PYTHONPATH=sim
python3 -m harness.cli run sim/smoke --no-write      # typical, 27 C, 1.2 V
python3 -m harness.cli selftest sim/smoke --corners mos   # corner control
python3 -m unittest discover -s sim/tests            # pin refusals; no PDK needed
```

`selftest` runs the five MOS corners twice, once with every corner forced to
typical, and fails unless only the first run moves. It is ten small
simulations: on a shared dispatch host, send it to the batch fleet instead
(below).

To write a record, drop `--no-write`. The smoke bench is one point, so a
recorded run needs `--subset-reason "<why>"`.

### `selftest` on the batch fleet

`scripts/fleet-selftest.sh` runs it on the fleet's `cmos5l` image:

```sh
python3 <2am>/infra/aws/repo-script-submit.py --source-dir . \
  --script sim/scripts/fleet-selftest.sh --image-profile cmos5l \
  --requirements "" --output sim/build/fleet-selftest.log \
  --wait-for-capacity 600
```

## Latch benches (`klt sim`)

`kltsim/` holds the regeneration and kickback benches ported from
`sg13g2-comparator`, run on the DUT bound by `dut.json`. A campaign is 45
points per run (five MOS corners, three temperatures, three supplies), so it
goes to the batch fleet.

For batch runs, set `KLT_BATCH_PROVISION_SCRIPT` to the absolute path of
`2am/infra/aws/batch-fleet-provision.sh` and configure `KLT_BATCH_JOB_BUCKET`
or the bucket in the adjacent `batch-fleet.env`. The set preflight below
checks these settings even on a dry run.

```sh
source sim/env.sh
C=sim/klt-corner-verification/campaigns/<id>
python3 sim/kltsim/build.py $C
(cd $C && for r in *.request.json; do n=${r%.request.json}
  klt sim $r --backend batch --timeout-s 75 \
    --wait-for-capacity 600 -o artifacts/$n --report-out $n.envelope.json
done)
python3 sim/kltsim/probe_tail.py $C   # local single corners; tail_probe.json
python3 sim/kltsim/compare.py $C      # writes klt-corner-verification/records/<id>.md
```

`klt sim` exits nonzero when a bound is missed (kickback) and for the
reversed-polarity control, which must fail. `compare.py` compares every point
with `klt-corner-verification/reference/`, taken from the sibling at its
pinned commit, and exits nonzero if any difference above tolerance falls
outside the probe coverage. `probe_tail.py` tests whether the charge range
across forced tail voltages and the unforced run brackets the sibling value.
This tests sensitivity and leaves the cause open.

`compare.py` takes the DUT id, hash and core geometry from the campaign's own
decks, whatever `dut.json` binds today. It checks each deck against its
envelope's hash, rebuilds the stimulus around the archived netlist and
requires all five runs to use the same DUT and parameters. The saved requests
must match the builder and the request identities in the envelopes. The
original `20261229-010234-6a87be4` port predates those identities. Only its
exact envelope hashes from the committed comparison qualify for replay
without them. The original 55 ns kickback measurements remain diagnostic.
Only tail readings that identify the campaign's kickback deck can bracket
a difference. A different or partly identified probe stops the report.
When an older probe has no deck hashes, the report excludes its readings
and returns nonzero for unresolved differences. The sibling reference has `ng=1` and
no junction geometry, so on the per-finger DUT the differences include the
cost of drawing the core.

Rows 9 and 10 qualify independently. For each required output, the new
requests check low at 29 and 30 ns, a rising crossing after 30 ns through
45 ns and high at 60 ns. Row 10 also requires the floating inputs within
2% at 30 ns and measures displacement from 29 to 60 ns. A missing crossing
has no value. The old 55 ns screen is retained for diagnostic comparisons
with the sibling. It cannot qualify either row.

Row 9 also needs the charge peak and the voltage excursion of both driven
pins. Charge is positive out of the DUT. `kltsim/build.py:calibration` puts
a known pulse in place of the DUT, and `compare.py` gives no row 9 grade
unless the [stored run](latchgeom/campaigns/20270102-resize/kick-ff-signed/calibration.envelope.json)
comes from the current bench and reads +30 fC within 1% at the end of the
pulse and at the peak, on each pin. Rerun it after any change to the
kickback circuit. Decks made before the sign was corrected integrate the
current into the DUT. They replay from the frozen
`benches/kickback.into_dut.circuit.spice` with their own requests, and
cannot qualify for row 9.

Git keeps each campaign's requests, netlists, envelopes and receipts; the
per-corner decks and logs stay local.

## Array-source kickback (`klt sim`): R5, R6, R9

`kltsim/array_kickback.py` runs the DUT in the SAR ADC's array source (each
pin to 10.15 or 12 pF, then 200 Ω, then an ideal source) at 160 MHz, with
10 fF on each output. It measures the peak disturbance of each pin (R5), the
residue at the next decision (R6) and the input capacitance (R9) of the
consumer's requirement. Every definition is in
[DR-0006](../spec/decision-records/0006-array-source-kickback-definitions.md).
Rows 9 and 10 keep their own bench above; this one does not grade them.

A campaign is 270 units (45 points, two source sizes, three common modes),
the same again at half the maximum time step, and an 18-unit control in which
a stand-in with a known charge and a known capacitance replaces the DUT.

All three requests require a matching worker PDK. The builder sets
`models.pdk_expect.stamp_sha256` to the SHA-256 of the revision string in
`sim/pdk.json`, so a Git checkout on the submitting host needs no PDK store
marker. To check a request without launching jobs or writing a report,
run `klt sim array.request.json --dry-run` from the campaign directory.

```sh
source sim/env.sh
C=sim/array-source-kickback/campaigns/$(date -u +%Y%m%d-%H%M%S)-$(git rev-parse --short HEAD)
python3 sim/kltsim/array_kickback.py build "$C" &&
(cd "$C" && for n in array_control array array_halfstep; do
  klt sim "$n.request.json" --backend batch --require-pdk-match \
    --wait-for-capacity 600 -o "artifacts/$n" --report-out "$n.envelope.json" || exit 1
done)
```

Keep the reports uncompressed through any retries. If the fleet runs out of
capacity, rerun the interrupted `klt sim` command with `--resume` and the same
`-o` and `--report-out` paths. This keeps completed units. Then run any
remaining requests. Half-step units that never ran are listed in the record
and their verdicts stand unchecked.

Once the reports are final, describe the run in `$C/notes.md`. The record
quotes it. Grade before compressing the reports (about 28 MB per 270 units).
If both `.envelope.json` and `.envelope.json.gz` exist for a run, `grade`
stops unless the JSON bytes match. Move the stale copy aside before retrying.

```sh
python3 sim/kltsim/array_kickback.py grade "$C" &&
  (cd "$C" && gzip -9n array*.envelope.json)
```

`grade` checks the control first. A failed control invalidates the row it
vouches for, at every point of that source size and common mode. A run whose
pins, output or sources fail a qualification check gets no verdict, whatever
it measured. `results.json` holds every per-point value, including the signed
R6 values that the R8 sum (#26) needs.

Before grading, the requests and bodies must match the builder and the
identities in the simulation envelopes. DR-0006 was numbered 0004 when the
first campaign ran, so its decks and records cite DR-0004. The grader accepts
a deck with those two comments and no other difference. For every contributing corner, the
worker's assigned ID and the reported process, temperature, supply, source
size and common mode must match the same requested point. These requests
use the process name as the MOS section. The grader rejects per-corner
section or library overrides even when the corner ID matches. Each job
must have the matching body and pinned PDK stamp for the models it executed,
including jobs kept by `--resume`. A shard that never launched contributes
no values.

The DUT is read from the graded run's deck, whatever `dut.json` binds today,
and the half-step and control decks must be built from the same one. The
original campaign ran the port with `ng=1` and no junction geometry
(`comparator-sg13g2-d0e54c9-port`). `build` now takes the per-finger netlist
of [DR-0005](../spec/decision-records/0005-finger-and-junction-netlist.md),
which no campaign here has graded.

For R9 the grader checks endpoint current and compares each direction at
0.4 and 0.8 ns after the ramp. **The original campaign lacks these checks.
All 270 R9 verdicts are withdrawn**, including the 90 at 0.600 V. See the
[clarification](array-source-kickback/records/20270101-182110-83d5164-clarification.md)
for the read-only replay and corrections to the two original records.
Use a new campaign ID when building requests.

The requests set no limits, so `klt sim` reports successfully executed units
as passed. The verdicts are in `records/<id>.md` and `$C/results.json`.

`kltsim/array_against_note.py $C` writes a second record: how the campaign
stands against the consumer's bench note, from the same values.

The R6 reading is taken at a fixed 2.0 ns after the rise. To see how much of
one reading is the two arms deciding at different times, run that unit locally
with `options.waveforms` (requests in `$C/probe/`) and line the arms up:

```sh
(cd $C/probe && klt sim <unit>.request.json --backend local -o out)
python3 sim/kltsim/array_align.py $C/probe/out/<corner directory>
```

### Under the consumer's bench note (DR-0007)

`kltsim/array_note.py` is the bench for every campaign after the first.
[DR-0007](../spec/decision-records/0007-array-source-bench-note.md) holds its
definitions. It differs from the bench above in four ways:

- R6 runs both signs of the next trial, each after a history of the other
  sign. The R8 input is the ±0.1 mV reading of larger magnitude.
- Every R5 and R6 run exists twice: after full overdrive (graded) and after
  the first DAC step `a·VDD/2` (no verdict).
- R5 is read from each pin's own voltage at the start of the ramp.
- R9 has its own deck. Its readings start 6.15 ns after the last falling ramp
  ends, and the same-direction sweep turns at the common mode so that each
  half can be read by itself.

`array_kickback.py` still rebuilds and regrades the first campaign. Do not
build a new campaign with it.

A campaign is six requests: `array` (R5 and R6, 20 DUT instances) and
`array_r9`, each 270 units; the same two at half the maximum time step; and a
control for each deck, 18 units. One unit of `array` takes about two minutes
on a worker host, so the builder splits it into two jobs and its half-step
run into three.

```sh
source sim/env.sh
C=sim/array-source-kickback/campaigns/$(date -u +%Y%m%d-%H%M%S)-$(git rev-parse --short HEAD)
python3 sim/kltsim/array_note.py build "$C" &&
(cd "$C" && for n in array_control array_r9_control array array_r9 \
    array_halfstep array_r9_halfstep; do
  klt sim "$n.request.json" --backend batch --require-pdk-match \
    --wait-for-capacity 600 -o "artifacts/$n" --report-out "$n.envelope.json" || exit 1
done)
python3 sim/kltsim/array_note.py grade "$C" &&
  (cd "$C" && gzip -9n array*.envelope.json)
```

**Do not start the requests side by side on a dispatch host.** A fleet
launch is several minutes of client CPU, and a step there is held to one
core. In the first attempt of `20270102-013849-48dc779`, 15 launches started
together all ran past klt's 900 s limit and none reached the fleet. The
requests now set `batch.launch_timeout_s` to one hour. Start the next request
when the previous one's receipt or shard map shows its jobs launched; the
runs themselves may overlap. A launch that times out is not repeated: cancel
the job (`klt sim <request> --cancel <job id or shard map>`) and submit again.

A single-job request that the fleet refuses for lack of budget
(`batch_no_capacity`) ends with an error report and no receipt: keep the
report under `refused/` and submit the request again. A sharded request is
continued with `--resume`. If a run cannot be had at all, leave klt's error
report as its envelope: `grade` then lists the run as not run and every unit
of it as missing, and the record says the campaign is incomplete.

The rules for `--resume`, `notes.md`, compression and identity checks
are those of the first bench. `grade` writes `results.json`,
`r9_directions.csv` (every pin, span and direction of R9 at every point) and
`records/<id>.md`. The first campaign under DR-0007 is
[`20270102-013849-48dc779`](array-source-kickback/records/20270102-013849-48dc779.md).

The control stand-in keeps every card. Beside the known charge it has a
split load (40 fF on one side of the common mode, 140 fF on the other) that
must miss at 0.500 and 0.700 V although its whole sweep reads 90 fF, and a
slow load that must get no verdict.

To check one point before a campaign, copy a request, keep one corner and
run it with `--backend local` (`kltsim.build.local_probe` does the copy).
The campaign's `probe/` holds the nominal point of each deck.

## Topology comparison (issue #5)

`topology-comparison/` runs the same benches, and a transient-noise bench, on
the latch as it was before DR-0005 and on the two candidates of
`design/candidates/`. Its README has the method, the rule for the pick and the
commands.

## Finger and junction bench (`latchgeom/`)

See the [correction record](latchgeom/records/20270101-mirror.md) for the
MT controls, fixed-mirror plan choice and two-direction core comparison.
The original regeneration bench above times rising `dout` only. For rows
6–8 use `layout/core/bench.py`, which measures both directions on the
per-finger DUT, extracted devices and wired core. `record.py` checks the
states, pairs delays by direction and applies the bounds per point.

With the fleet settings described above, build fresh **batch** requests
from the root for the three named corners, the 39-point 1 fF sweep and the
45-point core comparison.

```sh
source sim/env.sh
python3 sim/latchgeom/separate.py sim/build/geometry
python3 layout/core/bench.py sim/build/geometry
(cd sim/build/geometry && klt sim --batch-set *.request.json -o artifacts --wait-for-capacity 600)
```

`separate.py --ratio <directory>` writes one more request, `ratio`. It
times the bound plan against copies with 6 or 8 fingers of 10 µm in MT and
8 in MSW, in both directions at the three named corners. Those copies
change total width, so they show what limits the delay and are not a
netlist of this repo. `separate.py --narrow <directory>` does the same with
two fingers in MSW, at four and at six fingers in MT.

Add `--dry-run` to the `klt sim` command to check the set offline. Each batch
request includes `options.require_pdk_match` and `models.pdk_expect.stamp_sha256`.
The expected worker stamp is the SHA-256 of the revision string in `pdk.json`,
so the submitting machine can use a source checkout without a store marker.
The dry run may warn that the 39- and 45-point requests exceed the fleet's
one-hour job ceiling if every point runs serially to its timeout. Review
the suggested shard sizes against the available capacity before submission.

`klt sim` stops a fleet launch that runs past `batch.launch_timeout_s`
(900 s by default) and reports `batch_launch_unknown`. On a busy host the
launch can take longer: on 2027-01-02 twelve of twelve launches ended that
way, and later launches took 18 to 26 minutes. Set a longer limit in the
request and submit it again into a new `-o` directory. klt leaves this
field out of the request identity.

```sh
jq '.batch.launch_timeout_s = 3000' core.request.json > t && mv t core.request.json
klt sim core.request.json --backend batch --wait-for-capacity 600 \
  -o artifacts/core-r2 --report-out core.envelope.json
```

`--resume` with the old directory does not launch again. It finds the
receipt of the stopped launch, waits for that launch to be confirmed and
fails after several minutes with "the recorded paid launch is still
unconfirmed".

**Cancel every job that was stopped or refused.** Its id stays `pending`
on the fleet and can hold a launch reservation against the shared vCPU
budget, which then refuses the next submission with `batch_no_capacity`.
Read the state and cancel:

```sh
klt sim --job-status <job id>     # pending, never_started: True
klt sim --cancel <job id>
```

On 2027-01-02 this was done late, after 26 such jobs had built up.
Submit one request at a time and do not wrap `klt sim` in a retry loop that
matches `batch_no_capacity` in the log: the text also appears while a
launch that later succeeds is waiting.

Keep grids on the fleet when capacity or credentials are unavailable.
For a single ss/−40 °C/1.32 V diagnostic, pass `--probe` to either builder
in a fresh directory. `python3 sim/latchgeom/probe.py <directory>` writes
the switch control at that point. For each probe, run
`klt sim NAME.request.json -o artifacts/NAME --report-out NAME.json --max-workers 1`
in its directory with NAME set to `comparison`, `core` or `switch`.

Rebuild the correction tables from the preserved envelopes with the
following command. Choose an unused output path for each run.

```sh
M=sim/latchgeom/campaigns/20270101-mirror
L=layout/core/campaigns
python3 sim/latchgeom/record.py "$M/comparison.json" sim/build/geometry-tables.md \
  --switch "$M/switch.json" --core "$L/20270101-matched/core.json" \
  --core "$L/20270101-balanced/core.json" \
  --rank sim/latchgeom/campaigns/20270101-separation/local/rank_nodes.json
```

The 45-point grade, the three-corner comparison, the node sweep on the
per-finger DUT and the finger-count probe are tabulated the same way:

```sh
G=sim/latchgeom/campaigns/20270102-grid
python3 sim/latchgeom/record.py "$G/comparison.envelope.json" sim/build/grid-tables.md \
  --grid "$G/core.envelope.json" --rank "$G/rank_nodes.envelope.json" \
  --ratio sim/latchgeom/campaigns/20270102-ratio/ratio.envelope.json
```

`--grid` counts, for each leg, the points that meet, miss and have no value
for rows 6 to 8, then lists every point and every flip without a value. It
refuses a repeated point or one that is not among the 45, and reports an
absent one as having no value.

The overdrives, clock, bias sources and netlists are in the deck, outside
the request identity. Every timing table therefore needs `<name>.body.spice`
beside the envelope, and rebuilds it with `timing.py`. Sizing and mirror
legs are rebuilt from the frozen DR-0005 export. Core copies are rebuilt
from the checked extraction in `layout/core`. The two DR-0005 core decks are
no longer in the tree and are accepted only by the hashes in `record.py`.
A change that replaces the bound core must add its recorded deck there. Keep the
request beside the envelope too, except for `--grid`, which uses the builder's.

The reports of `record.py`, `cost.py` and `stepcost.py` state one test
setting, 20 µA into `ibias` and 0.600 V common mode. klt applies a corner's
`params` after the deck, so neither the deck hash nor the supply probes show
them. These reports refuse any corner that overrides a parameter, apart from
the added capacitor of a ranking corner. `cost.py`, `stepcost.py` and
`--grid` also refuse a deck that sets another operating point. A bare MOS
corner must have no section bundle. klt can retain a process name and corner
ID while loading different model sections, even on a matching deck.

Measurement windows live in the request. The sizing comparisons check the
request identity against the generated timing, noise and corrected offset
probes. For power, keep the regeneration request beside the deck and envelope.
The three-point and 45-point tables check the request against the builder,
including the 30–60 ns supply integral, before using `p_avg_uw`.

The archived kickback requests measure the residue from 29 to 55 ns and the
current one from 29 to 60 ns, under one name. `cost.py` and `stepcost.py`
label the window and give no difference or half-step change between the two.

`cost.py` sets two latch campaigns of `kltsim/build.py` side by side:
decision time, τ, kickback diagnostics (charge, residue, peak excursion) and power at each
of the 45 points. It names each netlist from the campaign's own decks and
reports the second campaign's reversed-polarity control and half-timestep
repeats. With `--noise` it also
reduces a three-point noise run built by `kltsim/topology.py` and compares it
with the `baseline` circuit of a topology-comparison record.

```sh
V=sim/klt-corner-verification/campaigns
python3 sim/latchgeom/cost.py "$V/20261229-010234-6a87be4" "$V/<new id>" sim/build/cost.md \
  --noise sim/latchgeom/campaigns/20270102-noise \
  --noise-before sim/topology-comparison/records/20270101-three.json
```

Mismatch is off in all of the runs above. None of them is an offset result.

### Sizing steps ([DR-0009](../spec/decision-records/0009-tail-branch-resize.md))

`separate.py` and the campaigns above stay on the DR-0005 netlist, frozen in
`latchgeom/reference/comparator-dr0005.spice`, so their decks rebuild
byte for byte after a resize. `steps.py` builds each sizing step from that
file as a per-finger netlist and checks that the last step is
`design/comparator.fingers.spice`.

```sh
S=sim/build/steps
python3 sim/latchgeom/steps.py $S              # steps: timing of every leg, three corners, both directions
python3 sim/latchgeom/steps.py $S --more       # more: the legs added after the first run
python3 sim/latchgeom/steps.py $S --bindings   # kick_<leg>, regen_<leg> and netlists/step-<leg>.*
python3 sim/latchgeom/offset.py build $S       # offset_<leg>, offset_<leg>_off, offset_<leg>_ser
```

The noise bench of a step needs its own source allocation. Calibrate and
allocate on the step's binding, then build as for the bound design:

```sh
B=sim/latchgeom/campaigns/<id>/netlists/step-<leg>.dut.json
python3 sim/kltsim/topology.py calibrate --dut $B ...   # as in topology-comparison/README.md
```

`offset.py` clocks the whole latch at a 30 ns period with 100 ps edges
and 10 ns high. The staircase runs from −20 to +20 mV in 0.5 mV steps.
At each level it checks both outputs 100 ps before the falling ramp.
Only complementary levels at or beyond 10% and 90% count. The midpoint
requires exactly one low-to-high transition and no missing readings.
The batch requests use seed 20260916 and 200 draws per point. The
`_off` control repeats eight draws with mismatch disabled. The `_ser`
control at tt must shift each of 50 paired draws by −0.5 mV.

The short diagnostic in `20270102-resize/offset-30ns` uses four draws,
two mismatch-off repeats and four series pairs. To rebuild its requests,
use `offset.py build <fresh-directory> --pilot` and run each request with
`klt sim <name>.request.json --backend local --report-out <name>.envelope.json`
after sourcing `sim/env.sh`. Pass `--pilot` to `offset.py reduce` for
these results. Keep the 200-draw campaign on the fleet. The pilot cannot
produce row 4 bounds. The original 6 ns runs are retained for an audit of
late crossings only.

```sh
python3 sim/latchgeom/offset.py reduce sim/latchgeom/campaigns/<id> sim/build/offset.md
python3 sim/latchgeom/stepcost.py sim/latchgeom/campaigns/<id> \
  sim/klt-corner-verification/campaigns/<45-point id of the bound DUT> sim/build/steps.md \
  --noise-dr0005 sim/latchgeom/campaigns/20270102-noise
```

`stepcost.py` tabulates every step: timing, kickback, power, noise and
offset. Each statistical result must match its deck and the expected
sizing step, including the controls. The reducer rejects missing corner
probes, repeated indices and incomplete sample sets.

`offset.py reduce` needs the main run and both controls of every design it
finds. Each main run needs 200 distinct pairs of measured thresholds per
point. A repeated pair fails the control even if the seeds differ.
Only qualifying points receive the 95 % interval of σ, the bounds and the
checks against 15 and 8 mV.

For changes from DR-0005 and from the previous step, the reducer pairs
midpoints by `mismatch_seed`. Both points must qualify and have the same
set of seeds. Changes to the transistor cards can redistribute the random
draws across devices, but the results can still be correlated. The standard
error of the mean change is the sample standard deviation of the paired
differences divided by √200. For the change in σ, a paired jackknife omits
each seed from both designs in turn and recomputes the difference in σ.

`kick.py` measures rows 9 and 10 on the same four designs at the same three
points. The plain kickback bench starts from a DC solution. Its output can
already be high before the strobe, and leakage through 1 GΩ moves its
floating pins off the programmed input. `kick.py` changes only the setup
before 29 ns. An earlier strobe decides the reversed input, so the graded
strobe has to flip the output. A temporary 1 kΩ drive holds the floating pins
until 28 ns. Its control is recorded and must read 0 from 29 to 60 ns.

```sh
K=sim/build/kick
python3 sim/latchgeom/kick.py build $K      # fresh_<leg> and fresh_calibration
python3 sim/latchgeom/kick.py reduce sim/latchgeom/campaigns/<id> sim/build/kickback.md
```

The reducer expects `fresh_<name>.envelope.json` beside each deck. Each row
qualifies on its own evidence. Row 9 needs the calibration run of the same
bench to read 29.7 to 30.3 fC inclusive at pulse end and peak on both pins.
Row 10 needs finite signed displacements at both 1 and 100 mV.

**Do not submit more than two or three requests at once.** Every launch in
flight reserves 32 vCPU of the shared 1024 vCPU budget until its instance
is up. On 2027-01-02 some 25 requests submitted within three minutes
refused each other: eleven were accepted but not launched within the 600 s
wait and had to be cancelled and sent again. `--max-in-flight 2` on a
`--batch-set` avoids that.

## Refusals

A run stops before any simulation when the installed PDK is not the pinned
commit (`PDK_REVISION_MISMATCH`), `ihp-sg13g2` is not installed next to
`ihp-sg13cmos5l` (`SIBLING_MISSING`), `psp103.osdi` is absent (`OSDI_MISSING`),
or ngspice is older than the floor. The revision is read from
`$PDK_ROOT/.pdk-revision`, the checkout's git HEAD, or the fleet store marker.
`--allow-toolchain-drift` does not override the PDK refusals.

## Notes

- The harness loads `psp103.osdi` with `pre_osdi`; testbenches hold no paths.
- ngspice warns that `pspnqs103va` is unknown. That is the NQS model, which the
  devices used here do not need.
- The harness runs ngspice with one thread (`--num-threads 1`). With ngspice's
  default on a heavily loaded 8-core host, the smoke deck had not finished
  after several minutes; with one thread it takes under a second.
- Records name the PDK commit, ngspice version and SHA-256 of every model file
  reachable from the model library and of each OSDI object. A job sent to
  another machine should stage the models or record the same hashes there.
