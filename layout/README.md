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

`klt drc --deck sg13cmos5l` is a curated subset (45 rules); it reports 14
foundry rules it does not enforce (Act.c/d, Cnt.f/j, Gat.c/f, M1.c1/d,
OffGrid.Metal1, Sal.b, pSD.i/j), so a clean run is not full PDK DRC. The
deck reads net names from the `.pin` layers by default; this layout labels
nets on `.text`, hence the three `--label-layer` options.

`stitch.py` binds every extracted finger to its schematic device by flavour,
gate net and drain/source pair, and checks the summed `as/ad/ps/pd` and the
finger count of each device against `design/geometry.py`
(`extracted_check.json`, 0 mismatches at this writing). `vsubs` is mapped to
`vss`: the p-tap bars tie `vss` to the substrate and the extractor keeps
that tie as a separate global.

Extraction model (first order, the deck's own coefficients): one ground
capacitor per net, net-to-net capacitors for vertical overlaps, one star
resistance per terminal. Lateral coupling, via resistance and diffusion/poly
parasitics are not modelled, so post-layout delay may read low.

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
