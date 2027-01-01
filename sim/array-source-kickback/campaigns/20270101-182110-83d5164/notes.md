- **Order.** DR-0004 and the bench were committed (`8523e3b`, `83d5164`)
  before any graded unit ran. The control was collected at 18:32 UTC and had
  passed before the first graded job launched at 18:34 UTC.
- **One grading rule changed after the run.** The ±2 % pin check no longer
  removes the R6 run with the preceding strobe, to follow the profile that
  merged at 18:35 UTC. DR-0004 says what changed and what it changed. The
  simulations were not rerun.
- **Fleet capacity.** Each 270-unit run was split into jobs. The fleet refused
  launches for lack of vCPU budget (`batch_no_capacity`) and the client waited
  and retried. The graded run's three jobs of 90 launched at 18:34, 18:45 and
  19:08 UTC, on `c7i.4xlarge` and `m6i.4xlarge`. All 270 units completed.
- **Half-step run.** Submitted at 18:22 UTC. One job of 90 units launched at
  18:38 UTC and finished. Its client was stopped by hand at about 18:42 UTC so
  that it would not compete with the graded run for the same budget, and was
  restarted with `--resume` at 19:09 UTC, after the last graded job had
  launched. The restart kept the 90 finished units and resubmitted the other
  180 as three jobs of 60, which launched at 19:23, 19:34 and 19:44 UTC. All
  270 units completed.
- **DC start.** 30 units of each DUT run needed gmin stepping to find the
  operating point (`dc_homotopy_recovery`, reported as information): all 18 at
  `ss`, −40 °C and 12 at `fs`. They returned values like the rest.
- **A comparison at the reported resolution.** Values arrive with six
  significant digits. In five runs (one of the graded run, four of the
  half-step run) a held source trim of 180 to 260 µV has a maximum and a
  minimum that differ by one in the last digit. That is exactly 1 nV and meets
  the "≤ 1 nV" limit. The grader first compared the binary floating-point
  difference, which lands a hair above 1e-9 for two of the five, both in the
  half-step run. One of them (`ss/27/1.08/10.15/0.600`, R5 at 100 mV) would
  have lost its qualification there, and the step check would then have
  withdrawn the graded run's miss at that point. The comparison now has 1 fV
  of slack, so the five are treated alike. For a trim above 100 µV the check
  cannot resolve less than 1 nV.
- **Two local probes, not part of the grid** (`probe/`). The two largest R6
  readings, `ss/-40/1.08/12.00/0.500` and `ss/-40/1.32/10.15/0.500`, were
  rerun on the worker host with waveforms kept, one unit each, from the same
  body and the same PDK revision with ngspice 47. Both reproduce the fleet
  reading to six digits (1838.54 µV and 91.10 µV).
  `sim/kltsim/array_align.py` then delays the "with" arm by the gap between
  the two arms' decisions (127.3 ps and 114.6 ps). The difference at the
  reading time becomes −2.94 µV and 3.96 µV (`probe/*.aligned.txt`). So at
  these two points the reading is almost entirely the two arms deciding at
  different times, each pin still ringing after its own latch regenerates. It
  is not charge that the earlier strobe left on the source: that is the `t0`
  column, 0.007 and 0.013 µV. The other 268 points were not probed. Whether a
  reading taken 2.0 ns after the rise should count this is a question for the
  consumer (sg13cmos5l-sar-adc#32).
