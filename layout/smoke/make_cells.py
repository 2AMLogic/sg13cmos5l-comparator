"""Write the two cells used to bring up `klt drc --deck sg13cmos5l`.

    "$(head -1 "$(command -v klt)" | cut -c3-)" layout/smoke/make_cells.py

(any Python with the `klayout` package works). `trivial.gds` is one legal
Metal1 square and must be clean. `narrow.gds` is the negative control: one
Metal1 wire narrower than the minimum width, which the deck must flag.
"""

from pathlib import Path

import klayout.db as db

METAL1 = (8, 0)
HERE = Path(__file__).resolve().parent

for name, width_um in (("trivial", 1.0), ("narrow", 0.05)):
    layout = db.Layout()
    layout.dbu = 0.001
    cell = layout.create_cell(name)
    cell.shapes(layout.layer(*METAL1)).insert(db.DBox(0, 0, width_um, 1.0))
    options = db.SaveLayoutOptions()
    options.gds2_write_timestamps = False  # byte-identical on every run
    layout.write(str(HERE / f"{name}.gds"), options)
