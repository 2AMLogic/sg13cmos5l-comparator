# layout

Physical verification (DRC/LVS) and its tooling.

## Comparator core (input pair, latch pair, switch)

`core/generate.py` draws the twelve core devices of `design/comparator.spice`
as one flat SG13CMOS5L cell `comparator_core`, ported from the sibling's
generator with the finger plan of `design/geometry.py` ([DR-0003](../spec/decision-records/0003-finger-and-junction-netlist.md)).
The output stage is not drawn; `ln lp np nn` leave as top pins. From the repo
root, with the pinned `klt` and its `klayout` package:

```sh
PY="$(head -1 "$(command -v klt)" | cut -c3-)"
"$PY" layout/core/generate.py                       # self-checks against design/, writes comparator_core.gds
cd layout/core
klt drc comparator_core.gds --deck sg13cmos5l -o comparator_core.drc.json
klt extract comparator_core.gds --deck sg13cmos5l --parasitics \
  --label-layer metal0=8/25 --label-layer metal1=10/25 --label-layer metal2=30/25 \
  -o comparator_core.pex.spice
python3 stitch.py                                   # core.pex.spice, core.devonly.spice, extracted_check.json
```

`klt drc --deck sg13cmos5l` checked 33 of the 45 curated rules and skipped
12 for unused upper layers. It names 14 unenforced foundry rules (Act.c/d,
Cnt.f/j, Gat.c/f, M1.c1/d, OffGrid.Metal1, Sal.b, pSD.i/i1/j/j1). The
[coverage report](core/comparator_core.drc.json) calls that list partial.
LVS and full PDK DRC remain outstanding. The
deck reads net names from the `.pin` layers by default; this layout labels
nets on `.text`, hence the three `--label-layer` options.

`stitch.py` checks each physical card against the timing DUT, including
terminal order, geometry and multiplicity. It also binds every extracted
finger to its strip by flavour, gate and drain/source pair to check counts
and summed `as/ad/ps/pd`. The [report](core/extracted_check.json) gives
40 fingers, 12 devices and zero mismatches. The p-tap bars tie the substrate
to `vss`, so the stitched network maps the extractor's `vsubs` to `vss`.

The R/C network must be a complete star. Each device terminal needs its own
resistor to its net, each net needs one substrate capacitor, and the overlap
couplings must be present between core nets. An extraction made without
`--parasitics` therefore fails. On any failure `stitch.py` exits 1 and writes
nothing. `bench.py` repeats the checks on the current extraction and DUT, and
refuses to write a request if a stitched file is missing or stale.

The first-order extraction used klt 0.10.19.dev113+g1c500df0554f and KLayout
0.30.14. The `sg13cmos5l` deck's `PARASITICS` coefficients for the metals
present in the core are below.

| Layer | Sheet resistance (Ω/sq) | Ground area (fF/µm²) | Perimeter (fF/µm) |
|---|---:|---:|---:|
| Metal1 | 0.110 | 0.035015 | 0.039488 |
| Metal2 | 0.088 | 0.018180 | 0.035540 |
| Metal3 | 0.088 | 0.011994 | 0.030657 |

Both adjacent metal pairs use 0.067225 fF/µm² of vertical overlap.
The extraction uses one ground capacitor per net, explicit overlap
couplings and a star resistance per terminal (161 R and 34 C total).
No critical nets or distributed RC were requested. Lateral coupling,
via resistance and diffusion/poly parasitics are omitted, so delay may
read low. The [timing study](../sim/latchgeom/records/20270101-mirror.md)
compares the two routing choices.

## Toolchain smoke check

`toolchain.json` pins `klt`. `smoke/` holds the run that verified the pin: one
clean cell and one negative control. From a clean checkout, with that `klt`
installed:

```sh
cd layout/smoke
klt drc trivial.gds --deck sg13cmos5l --portable-paths   # exit 0, clean
klt drc narrow.gds  --deck sg13cmos5l --portable-paths   # exit 3, metal1.width.1
```

`make_cells.py` regenerates both GDS files.
