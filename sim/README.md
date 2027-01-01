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

```sh
source sim/env.sh
C=sim/klt-corner-verification/campaigns/<id>
python3 sim/kltsim/build.py $C
(cd $C && for r in *.request.json; do n=${r%.request.json}
  klt sim $r --backend batch --require-pdk-match --timeout-s 75 \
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
[DR-0004](../spec/decision-records/0004-array-source-kickback-definitions.md).
Rows 9 and 10 keep their own bench above; this one does not grade them.

A campaign is 270 units (45 points, two source sizes, three common modes),
the same again at half the maximum time step, and an 18-unit control in which
a stand-in with a known charge and a known capacitance replaces the DUT.

```sh
source sim/env.sh
C=sim/array-source-kickback/campaigns/<id>
python3 sim/kltsim/array_kickback.py build $C
(cd $C && for n in array_control array array_halfstep; do
  klt sim $n.request.json --backend batch --require-pdk-match \
    --wait-for-capacity 600 -o artifacts/$n --report-out $n.envelope.json
done; gzip -9n *.envelope.json)   # a 270-unit envelope is about 28 MB of JSON
python3 sim/kltsim/array_kickback.py grade $C   # results.json, records/<id>.md
```

`grade` checks the control first. A failed control invalidates the row it
vouches for, at every point of that source size and common mode. A run whose
pins, output or sources fail a qualification check gets no verdict, whatever
it measured. `results.json` holds every per-point value, including the signed
R6 values that the R8 sum (#26) needs.

Before grading, the requests and bodies must match the builder and the
identities in the simulation envelopes. Every contributing corner must belong
to a worker job with the matching body and pinned PDK stamp, including jobs
kept by `--resume`. A shard that never launched contributes no values.

For R9 the grader checks endpoint current and compares each direction at
0.4 and 0.8 ns after the ramp. **The original campaign lacks these checks.
All 270 R9 verdicts are withdrawn**, including the 90 at 0.600 V. See the
[clarification](array-source-kickback/records/20270101-182110-83d5164-clarification.md)
for the read-only replay and corrections to the two original records.
Use a new campaign ID when building requests.

The requests set no limits, so `klt sim` reports every unit as passed and
exits zero. The verdicts are in the record.

If the fleet has no capacity, rerun the same `klt sim` command with `--resume`;
finished units are kept. Half-step units that never ran are listed in the
record and their verdicts stand unchecked. Write what happened in
`$C/notes.md` before grading; the record quotes it.

`kltsim/array_against_note.py $C` writes a second record: how the campaign
stands against the consumer's bench note, from the same values.

The R6 reading is taken at a fixed 2.0 ns after the rise. To see how much of
one reading is the two arms deciding at different times, run that unit locally
with `options.waveforms` (requests in `$C/probe/`) and line the arms up:

```sh
(cd $C/probe && klt sim <unit>.request.json --backend local -o out)
python3 sim/kltsim/array_align.py $C/probe/out/<corner directory>
```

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
