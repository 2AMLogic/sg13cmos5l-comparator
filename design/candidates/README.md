# design/candidates

Two circuits compared against the latch in issue #5. Neither is the bound
design, which `sim/dut.json` names. The
comparison, its benches and the decision are in
[`sim/topology-comparison/`](../../sim/topology-comparison/README.md) and
[DR-0004](../../spec/decision-records/0004-topology-comparison.md).

Both keep the `comparator_dut` pins of `sim/dut/README.md`, so the benches run
on them unchanged. Both are drawn with `ng=1` and no junction geometry, as the
latch was before DR-0005: not evidence for a timing row of a laid-out circuit.
The preamplifier candidate has its own copy of the latch core,
`preamp/comparator.sch`, as it was at commit `0f03937`. It does not follow
`design/comparator.sch`, which DR-0005 and DR-0009 have since changed. So
the files here are the netlists that were simulated, and they match the
study's baseline (`sim/topology-comparison/netlists/`), not the bound design. Their header comments still give `design/comparator.sch` as the
source of the preamplifier's core and say that `sim/dut.json` names
`design/comparator.spice`. Both were true when they were generated, and the
lines are left alone so the files keep the sha256 that the runs recorded.

| File | What it is |
|---|---|
| `doubletail/comparator_dt.sch` | double-tail latch and NOR SR output latch |
| `doubletail/comparator_dut.sch` | bias reference + `comparator_dt` |
| `preamp/comparator_dut.sch` | bias reference + preamplifier + the `comparator` core |
| `preamp/comparator.sch`, `.sym` | the latch core of DR-0004, frozen |
| `*/netlist_top.sch` | netlisting cell only; never simulated |
| `doubletail.spice`, `preamp.spice` | **derived**; `python3 design/netlist.py --candidate <name>` (`--check` to verify) |

## Double-tail latch

The first stage is the baseline's input half with nothing resized: the bias
device `MT`, the clocked switch `MSW`, the input pair `M1`/`M2` and the drain
reset devices `M9`/`M10`. Its drains `din`/`dip` no longer feed the latch
sources. They drive the gates of `M11`/`M12`, which hold the latch outputs low
in reset and release them as the drains fall. The second stage is a
cross-coupled pair of inverters (`M3` to `M6`, the baseline's sizes) under its
own PMOS tail `MT2`, clocked by an internal inverter. The outputs rest low, so
they drive the NOR SR latch directly and the two isolation inverters are gone.

Sized once, by these rules:

| Device | W / L | Rule |
|---|---|---|
| `MT`, `MSW`, `M1`, `M2`, `M9`, `M10` | as the baseline | first stage unchanged, so kickback and offset differences come from the topology |
| `M3` to `M6` | 3 µm / 0.13 µm | the baseline's cross-coupled sizes |
| `M11`, `M12` | 6 µm / 0.13 µm | twice the NMOS latch width, so they hold both outputs low against the PMOS pair until the first stage has moved |
| `MT2` | 12 µm / 0.13 µm | four times the PMOS latch width, so the tail does not limit regeneration |
| `MCKP`, `MCKN` | 6 µm, 3 µm / 0.13 µm | inverter driving only `MT2` |
| NOR SR latch | as the baseline | unchanged |

## Preamplifier ahead of the latch

A differential pair with triode PMOS loads drives the unchanged `comparator`
core. The latch strobes as before; the preamplifier is always on.

Sized once, by these rules:

| Device | W / L | Rule |
|---|---|---|
| `MP1`, `MP2` | 12 µm / 0.34 µm | the baseline's input pair, so the pins see the same devices |
| `MPT` | 10 µm / 0.5 µm | 1:1 with the bias reference `MB`: the 20 µA test current, and no more steady current than that |
| `MPL1`, `MPL2` | 1.5 µm / 1 µm, gate at `vss` | about 0.1 V drop at tt/27 °C/1.20 V, so the load stays in triode at the weak-PMOS corner |

The tail was first drawn at 20 µm (40 µA). An exploratory run, not committed,
showed the load leaving triode at the weak-PMOS corner, and the tail was set
to the 1:1 value above before any recorded run. No other width was tried.

The load rule sets the gain: `gm·R = (gm/Id)·(I·R)`. A triode PMOS weakens
when it is slow, hot and at low supply, so the drop is largest there:
0.149 V at ss/125 °C/1.08 V, with the load still in triode
(`sim/topology-comparison/headroom/preamp_ss_125_1p08_op.envelope.json`). The
output common mode stays within about 0.15 V of the supply, so the latch input
pair sees roughly 0.93 to 1.25 V where the baseline sees 0.600 V.
