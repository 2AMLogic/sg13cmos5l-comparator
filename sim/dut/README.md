# `sim/dut/` — the device under test

Benches contain no comparator netlist. [`sim/dut.json`](../dut.json) binds
one, and `sim/harness/dut.py` loads and checks it.

Bound today: [`design/comparator.spice`](../../design/comparator.spice),
generated from `design/comparator*.sch` by `design/netlist.py`,
`provenance: schematic` (ported from `sg13g2-comparator`, see
[DR-0002](../../spec/decision-records/0002-reuse-sg13g2-latch.md)).

## Interface contract

```
.subckt comparator_dut        vinp vinn clk ibias dout doutb vdd vss
.subckt comparator_dut_analog vinp vinn     ibias aop  aon   vdd vss
.subckt comparator_dut_latch  inp  inn  clk       dout doutb vdd vss
```

| pin | meaning |
|---|---|
| `vinp` / `vinn` | differential inputs. `v(vinp) > v(vinn)` ⇒ `dout` HIGH |
| `clk` | strobe. LOW = reset, HIGH = evaluate |
| `ibias` | bias-current input. The bench forces `dut_ib` into it |
| `dout` / `doutb` | complementary outputs, held between strobes |
| `aop` / `aon` | outputs of the loop-broken sub-model |

The netlist must not contain `.include`, `.lib`, `.temp`, `.control`, `.endc`
or `.end`; the bench that includes it owns those.

`comparator_dut_analog` is **not** this design's front end; see
[`design/README.md`](../../design/README.md).

## Candidate bindings

`sim/candidates/*.dut.json` bind the two circuits of the topology comparison
(issue #5). A candidate declares `"contract": ["comparator_dut"]`: it defines
that subcircuit only. `sim/dut.json` cannot narrow the contract.

## Which benches use it

`sim/kltsim/` (decision time, tau, power, kickback, and the transient-noise
bench of `sim/topology-comparison/`). `python3 -m harness.cli` (the smoke
bench) does not include a DUT. The sibling's mismatch runner is not ported
yet.
