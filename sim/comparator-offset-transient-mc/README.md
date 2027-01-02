# `sim/comparator-offset-transient-mc/`

Input-referred offset of the whole latch (`comparator_dut`, real clock), by
Monte Carlo over transistor mismatch. It measures
[row 4](../../spec/target-spec.md#offset-row-4) of the target specification,
as that row reads at commit `0f03937` (proposed, not ratified).

Ported from `sg13g2-comparator` at `d0e54c9`: the staircase bench of its
`sim/comparator-offset-transient-mc/`, in the `klt sim` form of its
`sim/comparator-offset-cm-band/`. Builder and reducer:
[`sim/kltsim/offset.py`](../kltsim/offset.py). Circuit template:
[`sim/kltsim/benches/offset_mc.circuit.spice`](../kltsim/benches/offset_mc.circuit.spice).

Everything under "Rules fixed before the first run" was committed before any
campaign was submitted. A later change to one of them is a new section with a
date and a reason; the old text stays.

## Bench

- One `comparator_dut` from `design/comparator.spice`, 20 µA into `ibias`,
  10 fF on `dout` and on `doutb`. (That file was the bound netlist for the
  first campaign. The bench takes whatever `sim/dut.json` binds; see
  "Second campaign" below for the netlist from 2027-01-02.)
- Clock of row 2: 30 ns period, 10 ns high, 100 ps edges, swinging to the
  supply.
- Differential input `vinp − vinn`: a rising staircase, one level per clock
  period, so one decision per level. The input settles 10 ns before each
  strobe. The held output is read once per level, 7 ns after the clock falls.
- Span −30 mV to +30 mV. Step 0.5 mV. 121 levels, 3.63 µs per draw.
- Each draw is one `klt sim` Monte Carlo sample: one ngspice process, one set
  of mismatch values, one staircase.

What comes back for each draw: the number of levels that read high, the number
of transitions between neighbouring levels, a sum that is zero when every level
sits on a rail, the first and last level, the input actually applied at the
first and last level, supply, temperature, common mode, and the current
difference of two equal probe transistors (below).

## Rules fixed before the first run

### Statistic and verdict

Row 4 as written. A draw's offset lies between the last level that reads low
and the first that reads high; its midpoint is recorded and `h = step/2`. With
μ and σ_raw the mean and the sample standard deviation (N − 1) of the 200
midpoints and `e = h·√(200/199)`:

```
L = max(0, |μ| − h) + 3·max(0, σ_raw − e)
U = |μ| + h + 3·(σ_raw + e)
```

A point passes a limit if `U ≤ limit` and misses it if `L > limit`. Limits:
15 mV (target) and 8 mV (stretch). No step correction is subtracted. At a
0.5 mV step, U exceeds `|μ| + 3σ_raw` by 1.00 mV.

The 95 % interval on σ_raw is the two-sided chi-square interval with 199
degrees of freedom (0.911·σ_raw to 1.109·σ_raw). It assumes independent normal
draws and does not include the staircase resolution, which L and U carry.

### A draw that does not count

A draw has no interval, and is listed by sample index and seed, if any of
these holds:

| status | meaning |
|---|---|
| `failed` | ngspice returned no value for a measurement (abort, timeout, lost job) |
| `edge_all_low`, `edge_all_high` | no level, or every level, read high: the offset is outside the span |
| `multiple_transitions` | more than one change between neighbouring levels |
| `undecided_level` | a count is more than 0.02 from an integer, or the rail sum exceeds 0.05 |
| `inverted` | one transition, but from high to low |

Nothing replaces such a draw. A point with fewer than 200 usable draws has no
verdict. Its statistics are still printed, marked incomplete.

### Seed

`monte_carlo.seed = 20260916` at every point, `vary: mismatch`,
`seed_scope: shared`. Row 4 says `setseed 20260916` at every point, which is
one ngspice process drawing 200 times from one stream. `klt sim` runs each draw
in its own process and derives that process's `.options seed=` from the base
seed and the sample index. With `shared` scope the derived seed does not depend
on the grid point or on how the grid is split into requests, so draw *k* has
the same seed at every point, in every control and in every rerun. This is the
closest `klt sim` form of the row's rule; it is not the literal `setseed` loop,
and the record says so.

### Declared resolution

The bench's declared voltage resolution is **0.5 mV**, its starting step. The
known-offset control below is what shows that the staircase resolves one step:
it is run at 0.5 mV. No finer step has a control, so none is declared. Under
row 4's resolution rule the next step, 0.25 mV, is below that resolution. A
point that neither passes nor misses a limit at 0.5 mV is therefore recorded as
**resolution-limited**, with no verdict against that limit, and is not rerun.
A later record may declare a finer resolution with its own control.

### Controls

| control | run | passes when |
|---|---|---|
| Mismatch off | `ctl_mmoff`: the same body with every `mm_ok=1` replaced by `mm_ok=0`, same `mos_<corner>_mismatch` sections, same base seed, draws 0–19 at each of the 45 points | every draw is usable, σ_raw = 0, all 20 draws of a point return identical values, the probe difference is exactly 0, the 20 seeds differ from each other and equal the main run's seeds for draws 0–19 |
| Mismatch on | the main run | σ_raw > 0 at the point, and the probe difference is nonzero in every draw and differs between draws |
| Known offset | `ctl_series`: +0.5 mV in series with `vinp`, at `tt`, 27 °C, 1.20 V, the same 200 seeds as the main run there | all 200 draws pair with the main run, and the mean midpoint moves by −0.500 mV within ±0.010 mV |
| Transistor cards | every body before it is submitted and again when it is reduced | no transistor card lacks `mm_ok=1` (`mm_ok=0` for `ctl_mmoff`), and the sha256 of the checked body equals the netlist hash in the returned envelope |

The mismatch-off control uses 20 draws, not 200. With mismatch off the draws
differ only in seed, so 20 different seeds giving one result show what 200
would. The count is a cost choice and is stated in the record.

**Probe.** `XPA` and `XPB` are two `sg13_lv_nmos` of the input pair's size
outside the DUT, with the same gate, drain and source voltages and separate
ammeters. `pair_di_a` is the difference of their drain currents. They carry
`mm_ok` like every other card.

**Direction of the known offset.** The DUT sees `v(vd) + 0.5 mV`. A draw with
true offset Vos flips when `v(vd) = Vos − 0.5 mV`, so the measured offset must
fall by 0.5 mV. The tolerance allows four draws in 200 to move by 0 or 2
levels.

A point is graded only if the transistor-card check passes for its part and
its mismatch-off and mismatch-on controls pass. The known-offset control is
run at one point and stands for the bench.

### 0.550 V and 0.650 V

A separate sensitivity study. Row 3's range stays open and nothing here claims
a range.

- **Corners.** The three grid points with the largest U at 0.600 V in the main
  run, and `ff_125c_1.08v` if it is not among them (the sibling's binding
  corner at both 0.55 V and 0.65 V). A tie at third place takes both. Only
  complete points are ranked.
- **Run.** The same body with `vcm_delta = −50 mV` and `+50 mV`, 200 draws,
  the same seeds, 0.5 mV step.
- **Pass.** Each point at each common mode is graded by the rule above. The
  study passes the 15 mV target if every selected point has `U ≤ 15 mV` at
  both 0.550 V and 0.650 V with 200 usable draws. It misses if any has
  `L > 15 mV`. Otherwise it has no verdict. The 8 mV stretch is reported the
  same way.
- **Also reported.** The draw-by-draw change of the midpoint against 0.600 V.
  It is not graded.

### Reruns

A point left without a verdict by a failed or edge draw may be run again as a
whole: all 200 draws, the same seeds, one stated change (a wider span, or a
smaller maximum time step). The rerun is a separate part with its own table.
It is never merged into the first population, and the first result stays.

### Where the raw data goes

| what | where |
|---|---|
| bodies, requests, batch receipts (job ids) | git, `campaigns/<id>/` |
| one row per draw: point, sample index, seeds, status, midpoint, every returned value | git, `campaigns/<id>/samples.csv` |
| per-point statistics and control results | git, `campaigns/<id>/summary.json` |
| full `klt sim` envelopes, gzip'd | fleet artifact store; `campaigns/<id>/manifest.json` names each by sha256 |
| per-draw decks and ngspice logs (the 121 level reads of every draw), one `tar.gz` per part | fleet artifact store, same manifest |

The sibling's 200-draw campaign produced 61.7 MB of logs. None of that goes
into git here. `artifacts/` under a campaign is ignored.

## Changes made before any result (2027-01-01)

No simulation had run when these were written.

### First submission launched nothing

The first submission split every part into jobs of 300 draws: 34 jobs, whose
launches were started together from one shared host. Each launch is a script
on the submitting host. Run 24 at a time on a host that was already loaded,
none finished inside the 900 s limit, and no job started. The clients were
stopped after 21 minutes. Every draw of that attempt is reported `lost_shard`.
Its files are under `campaigns/<id>/attempt1/`, which git ignores.

What changed for the second submission, and nothing else:

- 12 jobs in place of 34: two per main part (900 draws each), one for each
  control.
- Parts are started two at a time, the next pair once the first has launched.
- `batch.launch_timeout_s = 2400` in every request. It is not part of the
  request digest. Bodies, measurements, seeds and corners are unchanged.

### The 0.550 V and 0.650 V parts are submitted with the main run

The corner rule above needs the main run's result, which would put this study
in a second round. To save that round, `cm_m050` and `cm_p050` are submitted
now for five candidate points: every process corner at 125 °C and 1.08 V.
They are the sibling's five worst points at 0.600 V (its `|mean| + 3σ` there
was 12.8 to 13.0 mV; the next point had 11.7 mV).

The corner rule and the pass rule are unchanged. The study is graded on the
corners the rule selects from this block's main run. A selected corner that is
not among the five needs its own submission, and until then the study has no
verdict. A candidate the rule does not select is reported and is not part of
the verdict.

## Changes made after the first part returned (2027-01-01)

Made after the first `ff` job of campaign `20270101-202238-4912022` had
finished (21:19 UTC) and its logs had been looked at. None changes a
statistic, a limit, the step, the span or the status of a draw that ran. The
record gives the commit and time of each.

- **The reducer applies the control rule.** "A point is graded only if … its
  mismatch-off and mismatch-on controls pass" was a rule above that the
  reducer did not apply: it printed the verdict from the draws alone. It now
  prints `not graded` with the reason and keeps the other verdict as
  `verdict_ungated` in `summary.json`.
- **`not_run`.** The table above counts a lost job under `failed`. A draw
  whose fleet job never ran (`lost_shard`) is now reported as `not_run`, in a
  column of its own, and is not listed draw by draw. It has no interval and
  its point has no verdict, as before. A part whose submission was refused is
  named with the refusal code. `failed` now means a draw that ngspice ran and
  that returned no value.
- **Draws without a probe value.** The mismatch-on control is evaluated over
  the draws that returned a value. Changed after the first reduction of the
  `ff` part had been printed; that reduction read 9 of 9 points either way.
- **A known-offset control with no baseline.** When the main run's draws at
  the control's point have not all returned, the tables say the control is not
  complete. They printed FAIL. It gets no pass either way.

## Second campaign: the per-finger netlist (2027-01-02)

Written before any simulation of the second campaign. One local draw was run
first to see that the deck still simulates (tt, 27 °C, 1.20 V, sample 0); it
is not part of the campaign.

### Why a second campaign

`main` rebound `sim/dut.json` from `design/comparator.spice` to
`design/comparator.fingers.spice`
([DR-0005](../../spec/decision-records/0005-finger-and-junction-netlist.md)):
one card per drawn finger with junction areas, and the tail device MT as four
10 µm fingers. Issue #6 asks for the offset run again when the circuit
changes. Campaign `20270101-202238-4912022` measured the earlier netlist,
returned 3,800 of 12,100 draws and graded nothing; it stays as it is. Draws
of the two netlists are never put in one population, one table or one
control pairing.

### What is the same

Every rule under "Rules fixed before the first run": the statistic and
verdict, the statuses of a draw that does not count, the seed, the 0.5 mV
step and declared resolution, the ±30 mV span, the four controls and their
pass conditions, the corner rule and pass rule of the 0.550 V and 0.650 V
study, the rerun rule, and where the raw data goes. The reducer's rules from
"Changes made after the first part returned" apply from the start. The
bench circuit template is unchanged, byte for byte.

These rules were written before any offset result existed. The second
campaign starts after the first one's partial numbers had been seen (14
complete points of the earlier netlist, all inside 15 mV and outside 8 mV if
graded). No rule was changed after seeing them.

### What is different

- **The netlist.** `design/comparator.fingers.spice`, binding id
  `comparator-sg13g2-d0e54c9-matched-mirror`. The body's first lines carry
  its sha256.
- **62 transistor cards, not 34.** 40 finger cards and 12 output-stage cards
  in `comparator`, 7 in `comparator_dut_analog` (in the file, not
  instantiated by this bench), the bias diode, and the two probes. Each
  finger is its own card with `mm_ok=1` and draws its own mismatch value, as
  separate fingers do. The card check covers all 62.
- **The probe is not resized.** `XPA` and `XPB` stay one 12 µm card each.
  Each side of the input pair is now two 6 µm fingers. The probe only shows
  that two equal cards draw different values; its size does not enter the
  offset.
- **The 0.550 V and 0.650 V candidates** are again every process corner at
  125 °C and 1.08 V, submitted with the main run for the reason given under
  "Changes made before any result". The first campaign's partial numbers had
  `ff_125c_1.08v` largest and the other four candidates not yet run. The
  corner rule, applied to this campaign's own main run, decides which of
  them count.
- **Order and split.** The mismatch-off control is submitted first, since no
  point is graded without it. Main parts are split into three jobs of 600
  draws (`--hosts 3`): more cards make a draw slower, and a fleet job is
  stopped at 3,600 s. The controls and the two common-mode parts use two jobs
  each, the known-offset control one.
- **Rerun setting, fixed now.** If a point is left without a verdict by a
  draw that ngspice aborted, its rerun under the rerun rule uses a maximum
  time step of 50 ps (`--tmax 50p`) and changes nothing else. Whether there is
  time to run it is decided when the main run has returned; the record says
  which points were rerun and which were not.

### Job split changed while the first jobs were launching (01:32 UTC)

No draw of the second campaign had returned. `ctl_mmoff` (two jobs),
`ctl_series` (one), `main.tt` and `main.ff` (three each) were submitted
between 01:09 and 01:11 as written above. The fleet's launch step then took
about 20 minutes for each job, and it refused the three `main.tt` launches
once for the shared vCPU budget (`batch_no_capacity`), with 112 of 1,024 vCPU
running. The number of launches the fleet admits at a time is what limits
this campaign, not the length of a job: a draw took about 11 s on a worker in
the first campaign, so 900 draws fit well inside one job.

So `main.fs`, `main.ss` and `main.sf` are submitted as two jobs of 900 draws
each (`--hosts 2`), and each common-mode part as one job of 1,000. The split
does not change a draw: with `seed_scope: shared` a draw's seed depends on
the base seed and the sample index only. Requests and bodies are the ones
committed in `6ca75d7`.

### Common-mode parts as two jobs each (01:51 UTC)

The known-offset control had returned and nothing else: 200 of 200 draws, at
25.5 s a draw on an eight-core worker, twice the first campaign's netlist.
One job of 1,000 draws would take about 3,200 s against the 3,600 s limit, so
`cm_p050` and `cm_m050` were submitted as two jobs of 500 (`--hosts 2`), not
one as written at 01:32. The 900-draw jobs of `main.fs`, `main.ss` and
`main.sf` were already queued and were left as they were: about 2,900 s each
at that rate. A draw cut off by the limit is reported as not run and its
point has no verdict.

### The reducer applies the seed clause of the mismatch-off rule (02:07 UTC)

The Controls table says the mismatch-off control passes when, among other
things, its seeds "equal the main run's seeds for draws 0–19". The reducer
reported that comparison and did not use it. A main point is now graded only
if it holds. Both controls had returned and no main draw had; the change can
only withhold a verdict.

### Common-mode parts withdrawn before they launched (02:25 UTC)

By 02:21 the fleet counted 240 vCPU running and 800 vCPU "in flight"
(launches admitted but not yet in its inventory), 112 vCPU over its budget of
1,024; the in-flight figure had been 800 at 01:41 as well. Nothing new is
admitted in that state. Twelve launches of this campaign were waiting, and
`main.sf` had ended with both launches unfinished after 2,400 s.

The 0.550 V and 0.650 V study is graded on the corners the rule picks from a
complete main run, which this session will not have. So the four jobs of
`cm_p050` and `cm_m050` were withdrawn with `klt sim --cancel`, none having
launched, to leave what room there is to the main parts. (The fleet recorded
all four as cancelled between 02:26 and 02:29. One client stamped its job
"launched" 36 s after the fleet had recorded that job's cancel; the fleet's
state for it is `cancelled` and no draw of either part ran.) Two `main.ff` jobs
had been collected by then; their draws had not been reduced or looked at.
The committed requests of both parts are unchanged and can be submitted
again.

### Split parts: every job's netlist is compared (02:27 UTC)

"Body is what ran" compares the sha256 of the checked body with the one the
worker reports for the netlist it simulated. A part run as one job reports
it once; a part split into several jobs reports it per job, and the reducer
read only the first place. For a split part it had therefore compared the
client's staged copy alone. It now requires every job's report to equal the
checked body, and `summary.json` says how many jobs reported. Found on
`ctl_mmoff` (two jobs, both equal). No main draw had been reduced.

### `main.fs`, `main.ss` and `main.sf` withdrawn (02:36 UTC)

At 02:36 none of their six jobs had launched: the two of `main.sf` after
2,400 s in the launch step (its client had ended at 02:16), the other four
after 41 to 63 minutes and one or two capacity refusals each. A 900-draw job
takes about 49 minutes, so none could still return before this session's
hard limit at 04:02 left time to reduce and record it. They were withdrawn
with `klt sim --cancel` to leave the room to `main.tt` and to the last job
of `main.ff`, whose 600-draw jobs still could.

The fleet admitted one `main.fs` job (its second, 900 draws) and the last
`main.ff` job at about 02:40, while the cancels were being recorded. The
`main.fs` job's cancel was already in flight. No draw of that job is used.

*Corrected at 02:44:* the first version of this note said the cancel ended
that job. It did not. The fleet recorded `klt-sim-6c88ae3b255cbbc581d3482dc80a`
as cancelled and then failed ten times to terminate its instance
(`i-05de352ced5a37a85`: "terminate them by hand"). The instance kept running
the job. This session cannot terminate instances; the job stops by itself
when it finishes or at the fleet's 3,600 s limit. It is reported to the
fleet's operator in issue #6. Its draws stay unused here: `main.fs` is to be
run again as a whole.

Nothing of these three parts had returned, and no main draw had been reduced
or looked at, when this was decided. Their committed requests are unchanged
and can be submitted again.

### First `main.tt` job withdrawn (02:45 UTC)

`main.tt` runs as three jobs, one per supply. The job at 1.20 V launched at
02:43:16 and the job at 1.32 V at 02:45:45. The job at 1.08 V
(`klt-sim-017bffb82336a5ff7ab0cc4a58c9`, 600 draws) was still queued after
three capacity refusals, behind the other two in its client's launch order.
It was withdrawn at 02:45:46; the fleet recorded the cancel at 02:46:03.

The reason was time. The two launches before it had spent 23 and 11 minutes
in the launch step, and a 600-draw job then runs for about half an hour, so
this one was not expected back before about 03:35.

By hindsight the withdrawal was early. The 1.32 V job's launch step took
two and a half minutes, which was read only after the cancel had been sent.
Had the 1.08 V job launched as fast it could have returned by about 03:20.
It was not submitted again: a withdrawn job keeps its name on the fleet, so
that needs a new request, and no time was left to add one with care.

So `tt_-40c_1.08v`, `tt_27c_1.08v` and `tt_125c_1.08v` have no draw in this
campaign. No main draw had been reduced or looked at when this was decided.

### `main.tt` collected by a second client (03:16 UTC)

The first `main.tt` client was stopped at 03:11 by the two-hour limit of the
session task that ran it. Its two jobs were still running on the fleet and
finished at 03:12 and 03:14. A second client collected both with
`klt sim --attach <shard map> --collect-partial`, which reads each job once
and launches nothing. The request, the jobs and the draws are the same.

### What the session ended with (03:18 UTC)

Both controls, all of `main.ff` and six points of `main.tt` returned: 4,100
of 12,100 draws. The record is
[`records/20270102-010839-00a281d-interim-1.md`](records/20270102-010839-00a281d-interim-1.md).
No rule above was changed.

### The `main.fs` job that was not stopped ended by itself (03:28 UTC)

Read after the record was committed: the fleet's status for
`klt-sim-6c88ae3b255cbbc581d3482dc80a` changed to `done` at 03:28:31, after
2,906 s on its worker. So the job ran its 900 draws to the end although its
cancel had been recorded. Whether instance `i-05de352ced5a37a85` is gone was
not checked from here; issue #6 asks the fleet's operator.

Nothing of that job was collected or read, and the record holds no draw of
it. Its results may still be on the fleet under that job name. A later
session may collect them with `klt sim --attach` instead of running those
draws again, and must then say so in its record: the request and the seeds
are the committed ones, and the job's netlist hash and decks can be checked
like any other job's. Until then `main.fs` counts as not run.

## Run

From the repo root, on a host with the pinned PDK, `klt` and fleet access. The
main run is 9,000 draws and the fleet's whole-job limit is 3,600 s, so each
main part is split into jobs (`--hosts 2` for the first campaign's netlist,
`--hosts 3` for the per-finger netlist; fewer for the controls). Start a few parts at a time: each job launch is a script on the
submitting host.

```sh
source sim/env.sh
C=sim/comparator-offset-transient-mc/campaigns/<id>
python3 sim/kltsim/offset.py build $C main controls
(cd $C && for r in *.request.json; do n=${r%.request.json}
  klt sim $r --backend batch --require-pdk-match --hosts 2 \
    --wait-for-capacity 600 -o artifacts/$n --report-out $n.envelope.json
done)
python3 sim/kltsim/offset.py reduce $C --tables $C/tables.md
python3 sim/kltsim/offset.py build $C cm --points <ids from the corner rule>
```

`klt sim` exits nonzero when a draw fails its transition or rail gate. That is
a listed draw, not a failed run. `build` refuses to overwrite a part.

```sh
python3 -m unittest discover -s sim/tests -p 'test_offset_mc.py'   # no PDK needed
```

## Records

See [`records/`](records/). An interim record covers a campaign that has not
fully returned; it grades nothing that the rules above do not allow.

| record | netlist | what it holds |
|---|---|---|
| [`20270101-202238-4912022-interim-1`](records/20270101-202238-4912022-interim-1.md) | `design/comparator.spice` | 3,800 of 12,100 draws; the mismatch-off control did not run, so nothing is graded |
| [`20270102-010839-00a281d-interim-1`](records/20270102-010839-00a281d-interim-1.md) | `design/comparator.fingers.spice` | 4,100 of 12,100 draws; both controls pass; 14 of the 45 points graded |
