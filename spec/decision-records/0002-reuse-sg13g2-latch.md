# DR-0002: start from the `sg13g2-comparator` latch

Status: proposed

Process record: it changes no spec row and no bound. (DR-0001, the target
specification, is under review in PR #7.)

## Decision

This repo starts from the latch of `2AMLogic/sg13g2-comparator` at
`d0e54c9e377a43d9b0e81b3ed17a20cd81bc405f`. The files are **migrated**
(copied into this tree and owned here), not referenced. `reuse.lock.json`
lists each one, its source path and blob, and what changed:

- schematics and symbols `design/comparator*.{sch,sym}`, with `sg13g2_pr/`
  changed to `sg13cmos5l_pr/`, and the netlister `design/netlist.py`;
- the source netlist, unedited, as the reference for the device-card test;
- the interface contract: `sim/dut/README.md`, `sim/dut.json`,
  `sim/harness/dut.py`;
- the `klt sim` regeneration and kickback benches and their measurements. The
  direct kickback-charge measurement exists only there.

Not migrated: the sibling's records, spec, decision records, mismatch and noise
benches, and the grading and campaign code in `sim/kltsim/`.

## Why

The two processes use the same low-voltage MOS models, and the latch has no
other device type. A separate copy lets this repo change the circuit without a
second repo's review, and keeps every record here pointing at files here.

## Where later changes to the shared circuit are made

- A change to this repo's circuit is made **here**, in `design/`, with its own
  evidence. The sibling does not receive it automatically.
- A finding about the shared circuit itself (a sizing result, a topology fault,
  a bench fault) is also filed as an issue on
  `2AMLogic/sg13g2-comparator`, as `CLAUDE.md` requires.
- A later sibling change is brought over only by a new decision record that
  names the old and new commit and updates `reuse.lock.json`.

`design/reference/` stays at the pinned commit. The first change to a device
card here has to update `sim/tests/test_latch_port.py` and say why.
