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
envelope's hash and requires all five to hold the same DUT and parameters.
Only tail readings that identify the campaign's kickback deck can bracket
a difference. A different or partly identified probe stops the report.
When an older probe has no deck hashes, the report excludes its readings
and returns nonzero for unresolved differences. The sibling reference has `ng=1` and
no junction geometry, so on the per-finger DUT the differences include the
cost of drawing the core.

The charge grade requires the 1 kΩ output to reach 0.9 VDD at 55 ns. The
residue grade requires both floating-input outputs to reach that level.
The comparison excludes invalid readings from the ranges and pass counts.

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
for rows 6 to 8, then lists every point and every flip without a value.

`cost.py` sets two latch campaigns of `kltsim/build.py` side by side:
decision time, τ, kickback charge, residue, peak excursion and power at each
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

Mismatch is off in all of these runs. None of them is an offset result.

## Reset memory bench (`reset-memory/`)

**All 270 units of the first campaign are withheld.** See the
[correction](reset-memory/records/20270101-214757-67a5bf3-correction.md)
and [corrected results](reset-memory/campaigns/20270101-214757-67a5bf3/results.json).
The original deck lacks a delayed reference and readings needed to verify
the preceding decision and the pin common mode at S1 and S2. Use a new
campaign ID for the revised bench. Sampling both pins at S1 and every active
S2 adds 84 readings per `memory` unit and 72 per `long` unit to the requests
at `9bbc885`, bringing the totals to 1,057 and 949 respectively.
The reset-only disturbance adds 36 more to `memory`, for 1,093.

The first campaign's `artifacts/<run>/batch-complete.json.gz` files
preserve the client's completion files byte for byte after decompression.
Use `gzip -dc` to inspect one. Keep the original JSON files in place while
an active campaign may need `klt sim --resume`.

Threshold change after a full-overdrive decision one period earlier, at the
SAR ADC profile's strobe, source and load (R7). The definitions are
[DR-0008](../spec/decision-records/0008-reset-memory-definitions.md), which is
proposed. `kltsim/reset_memory.py` generates the deck: every probe is its own
`comparator_dut` behind `C_s` and 200 Ω, and the probes of one history differ
in their level only. Two probes at ±20 µV place four more around the
threshold inside the same run. The bracket is read from the decisions, with
each probe's level taken at its pins. The disturbed history draws 150 µA
from `np` in the last 0.3 ns of reset, and its level is read before that
current starts.

```sh
source sim/env.sh
C=sim/reset-memory/campaigns/<id>
python3 sim/kltsim/reset_memory.py build $C
(cd $C && klt sim --batch-set memory.request.json long.request.json \
    -o artifacts --wait-for-capacity 600)
for r in memory long; do
  PYTHONPATH=sim python3 sim/kltsim/reset_memory.py reduce \
      $C/artifacts/$r/report.json $C/$r.envelope.json.gz
done
PYTHONPATH=sim python3 sim/kltsim/reset_memory.py grade $C
```

If submission stops for capacity, resume before reducing either report.
Run `sim/reset-memory/resume-until-done.sh "$C" "$CAP"` with `CAP` set to
the UTC deadline for starting another pass (`YYYY-MM-DDTHH:MM:SSZ`). Use a
`klt` client with `--retry-interrupted` and batch run summaries. The helper
retries only when it can account for both requests and every failure is
a capacity refusal. A launch refusal without a report must name
`batch_no_capacity` or `batch_concurrency_cap` in `error.code`.
For a collected request, `refused_codes` lists only capacity
codes and can omit other failures. The helper checks every errored corner
in `artifacts/<run>/report.json` for a capacity code, either directly or as
the `cause_code` of `lost_shard`. A timeout, an interruption, a different
failure or missing evidence stops the loop with the client exit code.
Check `$C/resume.log` for client exits and the batch summary.
Success requires both requests to pass in that invocation
and both reports to show the complete requested grids on verified workers.
This checks collection. The grader still qualifies each measurement.

`reduce` keeps what grading reads from the tool's report: the counts, the
environment and provenance blocks and, for each corner, its identity, status,
diagnostics, job and the name, status and value of every measurement. It drops the
coverage section and the per-measurement limit fields, which are most of a
report of about 100 MB, and stores the SHA-256 of the full report in
`reduced_from`. The grader also reads a full report saved as
`<run>.envelope.json`. Keep just one envelope per run. The recorded SHA-256
covers the exact bytes read for grading, including gzip compression.
Reduction stages a complete file before replacing an envelope. The builder,
reducer and grader lock the campaign directory to prevent changes during
grading and refuse changes once `results.json` exists.

`grade` writes `results.json` beside the requests and the record under
`reset-memory/records/`. It refuses to overwrite either output. Both runs are 270
units (45 points × two source sizes × three common modes) and belong on the
fleet. `build <dir> --pilot` writes six units per run for bring-up, and
`build <dir> --probe <corner> <VDD> <°C> <C_s pF> <V_CM>` writes one unit to
run locally. Neither is graded. The requests and bodies must match the production
builder and the DUT bound by `sim/dut.json`. The grader verifies each report's
request identity and batch backend, the exact corner axes and ID, and the
assigned worker's netlist and executed PDK stamp. Keep
`artifacts/<run>/batch-run-history.json` to verify earlier jobs on a resume.
The grader can use passing corners from a collected worker job even when
another corner caused the job to exit 3 (measurement failure) or 4 (corner
error). Each contributing corner still needs a successful engine exit and
verified worker evidence. An errored corner or a missing or non-finite
reading withholds the unit.
Only the two timing measurements marked `on_unreached: null` (`tres` and
`ttrk`) can have null values.

A unit has a value only if the reference, negative and positive brackets of
the nominal run are within 4 µV with every probe qualified, and the controls
of the same unit pass: a stated imbalance must move the threshold by more than
the search resolution, on an interval that may be wider than 4 µV (it bounds a
shift and does not enter R8), and the reference must repeat between the two
runs. The latch must show a fresh decision even when the output polarity
repeats. At S1 and each active S2 the grader checks the pin mean within
1 mV of the requested common mode, the signed differential within 2 % and
both printed pin voltages from −10 µV through `VDD` + 10 µV. The rail
allowance covers trim settling and the resolution of the upper-rail
reading. At every rise, including S3, the direct differential must
agree with the two pin readings to their printed precision. The search uses
the direct differential at S3 to retain sub-microvolt differences.

The long run carries both the nominal repeat (`ref`, also limited to 4 µV)
and a delayed reference (`lref`). The diagnostic compares `lneg` and `lpos`
with `lref`. A single valid transition in any delayed history can give a
wider interval. The `long_removed` field reports the nominal signed shift
minus the delayed signed shift. Its sign alone cannot tell whether the
magnitude decreased. A persistent shift still contributes in full to R7.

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
