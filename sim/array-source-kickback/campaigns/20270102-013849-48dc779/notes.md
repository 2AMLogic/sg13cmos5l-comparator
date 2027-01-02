- **Order.** DR-0007 and the bench were committed (`52e5915`, `48dc779`)
  before any unit of the grid ran. The decks in this directory were built
  from `48dc779`.
- **R9 timing, shown at the nominal point before the grid** (`probe/`, one
  local unit each, tt, 27 °C, 1.20 V, 10.15 pF, 0.600 V, ngspice 47, the same
  PDK revision). `probe/idle_decay.*` holds the sources for `vinp` and `vinn`
  at 0.650 V and 0.550 V, respectively (50 mV above and below the common
  mode). It reads the current into each pin for 40 ns after the last fall.
  Its magnitude falls roughly as 1/t and does not stop: at `vinp` 118.7 nA
  at 2.15 ns, 45.6 nA at 5 ns, 21.7 nA at 10 ns, 10.5 nA at 20 ns and 5.1 nA
  at 40 ns.
  The internal `tail` node is still rising. So no dwell inside the run makes
  the current zero, and DR-0007 reads R9 from 6.15 ns after the fall with the
  finite settling checks and a drift margin. `probe/nominal.array_r9.*` is
  the R9 deck at that timing: 18.15 fF, largest endpoint figure 0.575 fF
  against the 1 fF tolerance, shorter-dwell change at most 0.168 fF, margin
  1.38 fF. `probe/nominal.array.*`, `probe/nominal.array_control.*` and
  `probe/nominal.array_r9_control.*` are the other three decks at the same
  point; every card returned a value and both controls matched.
- **First submission failed, and nothing ran in it** (`attempt1/`). At 01:39
  to 01:40 UTC all six requests were started side by side, as 5 + 6 + 4
  launches (the 270-unit R5/R6 runs were then split into 5 and 6 jobs). This
  worker step is held to one CPU core, and each launch is a long series of
  fleet and storage calls. None of the 15 finished inside the client's 900 s
  launch limit. The four single-job clients stopped with
  `batch_launch_unknown` (`attempt1/*.envelope.json`). The two sharded
  clients started their second launch attempts and were interrupted by hand
  at 02:01 UTC; their reports list all 270 units as `lost_shard`
  (`attempt1/array*.envelope.json.gz`). All 15 staged jobs were then
  cancelled with `klt sim --cancel` and each reported `cancelled`. No
  instance was started and no unit ran.
- **Second submission.** The requests were rebuilt at 02:06 UTC with
  `batch.launch_timeout_s` 3600 and with the R5/R6 runs split into 2 and 3
  jobs. The decks are byte-identical to attempt 1 and the requests differ
  only in `remote.hosts` and the added `batch` block
  (`attempt1/*.request.json`). Requests were then started a few at a time.
- **Fleet capacity.** The fleet's shared vCPU budget was full until about
  02:36 UTC. Both control requests ran out their 600 s capacity wait at 02:17
  UTC (`refused/`, `batch_no_capacity`: "224 vCPU already running + 736 vCPU
  in flight … exceeds BATCH_MAX_VCPU=1024") and were submitted again. They
  are the only refusals that ended a request; nothing of theirs had run.
- **Launch order, UTC.** `array` job 1 of 2 at 02:25; `array_r9` at 02:36;
  `array_control` at 02:37; `array_r9_control` at 02:46; the three jobs of
  `array_halfstep` at 02:52; `array_r9_halfstep` at 02:54; `array` job 2 of 2
  at 03:01. The second `array` job was refused for capacity at 02:28, and the
  client launched it only after the first had finished (35 minutes for 135
  units). So graded units ran before both controls had returned, which is
  not the order DR-0007 gives. The controls do not change what a graded unit
  simulates. Each envelope was read as it arrived, the R9 grid four minutes
  before its control. The decks, requests and rules for selecting readings
  and assigning verdicts stayed fixed after the first unit ran.
- **Grader.** The grading rules (`48dc779`, 01:38 UTC) and record writer
  (`9472071`, 01:50 UTC) were committed before any unit ran. The code for
  recording a run the fleet never accepted was written at 02:33 UTC, before
  the first fleet result. It was committed in `b4dd5d4` at 02:55:52 UTC,
  after `array_control`, `array_r9` and `array_r9_control` had returned.
  All six runs completed, so that code was unused here. After the graded
  results were in, `a658e4d` changed the summary to report a miss if any
  point misses, even when other points lack verdicts. No count or verdict
  changed.
- **Completion, UTC.** `array_control` 02:38, `array_r9` 02:41,
  `array_r9_control` 02:46, `array_r9_halfstep` 02:59, `array_halfstep` 03:27,
  `array` 03:34. Every unit of every run completed; none errored.
- **DC start.** 28 units of each R5/R6 run (all 18 at `ss`, −40 °C and 10 at
  `fs`, 125 °C) and 22 units of each R9 run needed gmin stepping to find the
  operating point (`dc_homotopy_recovery`, reported as information). They
  returned values like the rest.
- **Two points where an arm did not decide.** At `ss/-40/1.08/10.15/0.500`
  and `ss/-40/1.08/12.00/0.500`, at both time steps, the decision-time
  measurement of the ±0.1 mV arms without the earlier strobe was not reached
  after full overdrive (`nsp0_td`, `nsm0_td`): the output did not cross
  inside the run. The grader withholds what depends on them.
- **Review correction (2027-01-02).** The original grade at `a658e4d`
  compared signed R8 inputs between time steps. At `ff/-40/1.20/12.00/0.700`
  the selected reading went from −5.45197 to +5.45347 µV as the two trials
  tied at half step. The magnitude changed by 0.0015 µV. Regrading the same
  envelopes compares magnitudes and preserves every signed input and verdict.
