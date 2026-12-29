# layout

Physical verification (DRC/LVS) and its tooling. Where the artifacts land is decided by the flow this repo adopts.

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
