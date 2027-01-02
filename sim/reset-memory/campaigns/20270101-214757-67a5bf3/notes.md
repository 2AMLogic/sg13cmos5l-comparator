# Campaign 20270101-214757-67a5bf3: state when the session stopped

> **Correction on 2027-01-02.** All 270 R7 values are withheld.
> [The correction](../../records/20270101-214757-67a5bf3-correction.md)
> supersedes the readings below. `results.json` now records the withdrawal.
> The initial JSON is preserved unchanged as `results.withdrawn.json`.

> **Finished on 2027-01-02.** Both reports were collected at 03:05 UTC and the
> campaign is graded: [the record](../../records/20270101-214757-67a5bf3.md)
> and `results.json`. The sections below are kept as written at each stop; the
> last one, "Resumed on 2027-01-02", says how it ended.

This is not a record. The campaign is incomplete and nothing here grades R7.
The record is written by `reset_memory.py grade` once both runs cover the 270
units.

## What ran

The decks and requests in this directory were built from commit `67a5bf3` and
submitted to the batch fleet at 2027-01-01 21:48:02 UTC as one batch set: five
`memory` jobs of 54 units and six `long` jobs of 45. The fleet's shared vCPU
budget was full for the whole session. `batch.log` holds 18 launch
refusals (`batch_no_capacity`, limit `shared_vcpu_budget`). 6 of the 11
jobs launched, ran and were collected before the client was stopped at
2027-01-01 23:16:40 UTC. A job took 14 to 19 minutes once it launched.

<!-- refusals in batch.log: 18 -->
| run | shard | job | units | corners covered | launched (UTC) | collected (UTC) | state |
|---|---|---|---|---|---|---|---|
| `memory` | 0 | `klt-sim-1a698fe0fb0b7787712a21a80986` | 54 | 9 points: tt ×9 | 22:30:02 | 22:44:37 | collected |
| `memory` | 1 | `klt-sim-1a698fe0fb0b77873fa3630f2bcc` | 54 | 9 points: ff ×9 | — | — | submitted |
| `memory` | 2 | `klt-sim-1a698fe0fb0b778712b47b0751e9` | 54 | 9 points: ss ×9 | — | — | submitted |
| `memory` | 3 | `klt-sim-1a698fe0fb0b778717cd0cbf19db` | 54 | 9 points: sf ×9 | 23:00:25 | 23:15:14 | collected |
| `memory` | 4 | `klt-sim-1a698fe0fb0b778730ef26022319` | 54 | 9 points: fs ×9 | 22:54:17 | 23:08:07 | collected |
| `long` | 0 | `klt-sim-ed9681c28d4c930bd401f27f6fa9` | 45 | 8 points: tt ×8 | 22:19:29 | 22:33:22 | collected |
| `long` | 1 | `klt-sim-ed9681c28d4c930b4e6301fe7990` | 45 | 8 points: ff ×6, tt ×2 | — | — | submitted |
| `long` | 2 | `klt-sim-ed9681c28d4c930b814d09909053` | 45 | 8 points: ff ×3, ss ×5 | — | — | launching |
| `long` | 3 | `klt-sim-ed9681c28d4c930bd3fd9de30597` | 45 | 8 points: sf ×3, ss ×5 | 22:47:51 | 23:06:47 | collected |
| `long` | 4 | `klt-sim-ed9681c28d4c930bc558ba2d397f` | 45 | 8 points: fs ×2, sf ×6 | 22:10:01 | 22:24:15 | collected |
| `long` | 5 | `klt-sim-ed9681c28d4c930bb0fad09a69cb` | 45 | 8 points: fs ×8 | — | — | submitted |
<!-- unit-runs collected 297, not collected 243 -->

The client was interrupted so that nothing of this campaign is left running.
Shard 2 of `long` was waiting on a launch at that moment; the fleet reported
it pending afterwards. The five jobs that never launched stay submitted.

A 12-unit pilot submitted before this campaign waited 600 s and never
launched, and was cancelled.

## What is stored

| file | content |
|---|---|
| `memory.request.json`, `long.request.json` | the two `klt sim` requests, unchanged since submission |
| `memory.body.spice`, `long.body.spice` | the decks the requests name |
| `artifacts/<run>/batch-shards.json`, `batch-run-history.json` | the tool's shard maps: every job id and its state |
| `batch.log`, `submit.time` | the client's log and the submission time |
| `partial/<run>.envelope.json.gz` | the collected units at the stop, reduced with `reset_memory.py reduce` from a `--collect-partial` report. Units of jobs that did not finish are in it with the diagnostic `lost_shard` |

The per-unit decks and simulator logs stayed on the submitting host. They can
be fetched again from the fleet with the shard maps while the fleet keeps them.

## To finish it

The unlaunched jobs are still submitted. `--resume` collects the finished ones
from the shard maps and launches only the rest.

```sh
source sim/env.sh
C=sim/reset-memory/campaigns/20270101-214757-67a5bf3
(cd $C && klt sim --batch-set memory.request.json long.request.json \
    -o artifacts --resume --wait-for-capacity 600 --capacity-retries 3 \
    --retry-interrupted 1 --max-in-flight 2)
for r in memory long; do
  PYTHONPATH=sim python3 sim/kltsim/reset_memory.py reduce \
      $C/artifacts/$r/report.json $C/$r.envelope.json.gz
done
PYTHONPATH=sim python3 sim/kltsim/reset_memory.py grade $C
```

The resume was not tried in this session, because the first client was still
holding the shard maps. If the fleet no longer has the finished jobs, build a
new campaign directory and submit all of it; `partial/` then stays as the
only copy of this attempt's results.

## What the collected units show

These counts come from `reset_memory.py grade` run on a scratch copy of this
directory holding the two `partial/` envelopes, with the grader at commit
`a17b00a`. They are a reading of an incomplete campaign. They are not
R7's value, and no unit outside the collected jobs is covered by them.

- units with a `memory` result: 162 of 270
- units with a `long` result: 135 of 270
- units with both: 108
- of those, every history bracketed and every control passed: 91
- over those 91 units only: largest lower bound 0.000 µV, largest upper bound 2.520 µV (at sf/-40/1.20/12.00/0.500)
- upper bound above 2 µV at 8 of them, at or below 1.2 µV at 83
- with both runs and withheld: 17
  - `tt/-40/1.08/10.15/0.500`: long run, lneg: bracket 22 uV wider than 4 uV; long run, lpos: bracket 22 uV wider than 4 uV
  - `tt/-40/1.08/12.00/0.500`: long run, lneg: bracket 22 uV wider than 4 uV; long run, lpos: bracket 22 uV wider than 4 uV
  - `tt/125/1.20/10.15/0.500`: dis: bracket 14.8 uV wider than 4 uV
  - `tt/125/1.20/12.00/0.500`: dis: bracket 14.8 uV wider than 4 uV
  - `tt/-40/1.32/10.15/0.500`: dis: bracket 9.4 uV wider than 4 uV
  - `tt/-40/1.32/12.00/0.500`: dis: bracket 9.38 uV wider than 4 uV
  - `tt/27/1.32/10.15/0.500`: dis: bracket 11.5 uV wider than 4 uV
  - `sf/-40/1.08/10.15/0.500`: ref: bracket 22 uV wider than 4 uV; long run, ref: bracket 22 uV wider than 4 uV; long run, lneg: bracket 40 uV wider than 4 uV; long run, lpos: bracket 40 uV wider than 4 uV
  - `sf/-40/1.08/12.00/0.500`: ref: bracket 22 uV wider than 4 uV; long run, ref: bracket 22 uV wider than 4 uV; long run, lneg: bracket 40 uV wider than 4 uV; long run, lpos: bracket 40 uV wider than 4 uV
  - `sf/125/1.20/10.15/0.500`: dis: bracket 15.9 uV wider than 4 uV
  - `sf/125/1.20/12.00/0.500`: dis: bracket 15.9 uV wider than 4 uV
  - `sf/-40/1.32/10.15/0.500`: ref: no probe decided low; dis: bracket 12.5 uV wider than 4 uV; long run, ref: no probe decided low; long run, lneg: no probe decided low; long run, lpos: no probe decided low
  - `sf/-40/1.32/12.00/0.500`: ref: no probe decided low; dis: bracket 12.5 uV wider than 4 uV; long run, ref: no probe decided low; long run, lneg: no probe decided low; long run, lpos: no probe decided low
  - `sf/27/1.32/10.15/0.500`: dis: bracket 13 uV wider than 4 uV
  - `sf/27/1.32/12.00/0.500`: dis: bracket 13 uV wider than 4 uV
  - `sf/125/1.32/10.15/0.500`: dis: bracket 17.1 uV wider than 4 uV
  - `sf/125/1.32/12.00/0.500`: dis: bracket 17 uV wider than 4 uV
- reason count: 13 × disturbed history bracket wider than 4 µV
- reason count: 4 × a graded or long-reset history bracket wider than 4 µV
- reason count: 2 × no probe resolved on one side
- single-run units: 3 × long run, ref: bracket 40 uV wider than 4 uV
- single-run units: 3 × long run, lneg: bracket 40 uV wider than 4 uV
- single-run units: 3 × long run, lpos: bracket 40 uV wider than 4 uV
- single-run units: 2 × dis: bracket 15.9 uV wider than 4 uV
- single-run units: 2 × long run, ref: no probe decided low
- single-run units: 2 × long run, lneg: no probe decided low
- single-run units: 2 × long run, lpos: no probe decided low
- single-run units: 2 × dis: bracket 13.8 uV wider than 4 uV
- single-run units: 2 × dis: bracket 10.1 uV wider than 4 uV
- single-run units: 2 × dis: bracket 14.8 uV wider than 4 uV
- single-run units: 1 × dis: bracket 11.5 uV wider than 4 uV
- single-run units: 1 × dis: bracket 7.81 uV wider than 4 uV

At each of the 158 collected `memory` units where the reference and both
conditioned histories bracketed, each conditioned bracket overlapped the
reference bracket. No threshold change was detected there. What the bracket
widths leave open is at most 3.97 µV across those 158, before any control is
applied.

## Two things the bench cannot do yet

Both were found in the collected units. Neither was fixed, because a deck
change needs a new run and a rule change after results needs review.

**The disturbed history misses its 4 µV bracket at `V_CM` = 0.500 V and the
higher supplies.** At 136 of the 162 collected `memory` units the disturbed
history and the reference both bracketed, and the 10 nA current moved the
threshold down by at least 18.6 to 34.3 µV. At 24 units the disturbed
history did not bracket. There the estimate was between −29.8 and
−39.1 µV, all four bracket probes around it decided low or did not resolve,
and the −20 µV finder decided high. The threshold is therefore more than
2 µV above the estimate, and the bracket runs from the highest low probe to
the finder: 8 to 17 µV wide. All 24 are at `V_CM` = 0.500 V, at 1.32 V or at
1.20 V and 125 °C. The finders sit at ±20 µV, so this estimate is an
extrapolation; why it is worse at these units than at others with a shift as
large was not examined. The rule in DR-0007 withholds the unit, although the
decisions do show a shift of at least 18 µV. Two ways out: finders for the
disturbed history that straddle its threshold, or a smaller current (both
need a new `memory` run); or a stated wider bracket for the disturbed history
alone, whose only use is a one-sided bound that a wider bracket makes smaller
(a change to DR-0007 made after results were seen).

**At six slow points, all at `V_CM` = 0.500 V, probes near the threshold
have not met the decision levels at capture.** The points are tt and sf at
−40 °C and 1.08 V, sf and ss at −40 °C and 1.32 V, and ss at 27 °C at 1.20
and 1.32 V. At tt, −40 °C, 1.08 V the ±20 µV finders decide, but some probes
within 2 µV of the threshold are still between the levels 3.12 ns after the
rise, so brackets are 22 µV wide. At sf, −40 °C, 1.32 V the ±20 µV finders
miss narrowly: both outputs are at the rails at capture, and the losing latch
node is at 0.137 V where DR-0007 requires 0.132 V (10 % of supply). Probes
nearer the threshold are further off (0.43 V at +0.5 µV) and reach the rails
by the later reading. This is the latch's decision time, which R3 grades.
This bench reports such a unit as withheld.

Every withheld unit in the collected data is at `V_CM` = 0.500 V. The 72
collected units at 0.600 and 0.700 V with both runs all have a value.

## Changed after units were read

The grader's source-stillness comparison was changed at commit `a17b00a`,
after the first 90 `long` units had been read. DR-0007 describes the change
and its effect (one history of one unit moved from withheld to valid).

## Resumed on 2027-01-02

The resume began at 01:10:24 UTC (`resume.time`, `resume.log`), from the
same directory, requests and decks.

- `--resume` harvested the 162 `memory` and 135 `long` units of the six
  collected jobs and re-split the rest: five `memory` jobs of 21 to 22 units
  and five `long` jobs of 18 units. The `long` shard that had been launching at
  the interruption (`klt-sim-ed9681c28d4c930b814d09909053`, 45 units) is kept
  as it was; its status was unreadable.
- Three of the four never-launched jobs had been replaced by the new split and
  were cancelled at 01:13 UTC so that they would not run the same units twice:
  `klt-sim-1a698fe0fb0b778712b47b0751e9` (`memory`, ss),
  `klt-sim-ed9681c28d4c930b4e6301fe7990` and
  `klt-sim-ed9681c28d4c930bb0fad09a69cb` (`long`). The fourth had already
  gone from the fleet's job store.
- The fleet still answered `batch_no_capacity` (limit `shared_vcpu_budget`)
  to most launches while reporting 64 to 192 of 1024 vCPU in use and
  `reservation_status: timeout`. Jobs went through one at a time, about nine
  minutes apart. The client was run under `sim/reset-memory/resume-until-done.sh`,
  which repeats the resume until both reports exist.

The consumer's answer ([sg13cmos5l-sar-adc#34](https://github.com/2AMLogic/sg13cmos5l-sar-adc/issues/34), its PR #35) had merged at
22:36 UTC the day before, after the submission and before any result was
posted. It was taken into DR-0007 and the grader before this campaign was
graded; the decks did not change. What that moved on the units collected the
day before is counted in DR-0007 under "The consumer's answer".

### How it ended

The first client ran until 02:52 UTC: the `long` request completed there (six
collected jobs of the first split, then the 45-unit shard and three of the
18-unit jobs), and the `memory` request used its three capacity retries and
ended refused. The resume pass of 02:52:23 UTC harvested the 206 `memory`
units done by then, re-split the remaining 64 into five jobs of 12 to 13
units, and the fleet launched all five within eight minutes. The client
exited 0 at 03:05:01 UTC with both reports: 270 corners each, every one
`pass`, none errored. Nothing ran on the worker host.

| run | report | corners | envelope kept |
|---|---|---|---|
| `memory` | `artifacts/memory/report.json` (101.5 MB, local) | 270 pass | `memory.envelope.json.gz` |
| `long` | `artifacts/long/report.json` (73.9 MB, local) | 270 pass | `long.envelope.json.gz` |

The three jobs of the first split that had been superseded were cancelled at
01:13 UTC and never ran. `artifacts/<run>/batch-run-history.json` holds every
job id and state of both passes (15 `memory` jobs, 11 `long`, with the
cancelled and superseded ones unlaunched); the final pass consumed the shard
maps and wrote `batch-complete.json`, and the maps of the first pass are in
git history at `b44eb1d`. `partial/` stays as the reading of the day before.
The record's job counts (5 and 9) are those the final reports carry; the
first three `memory` jobs of the campaign are in the run history only.
