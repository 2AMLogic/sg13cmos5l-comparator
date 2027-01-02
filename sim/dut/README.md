# `sim/dut/` — the device under test

Benches contain no comparator netlist. [`sim/dut.json`](../dut.json) binds
one, and `sim/harness/dut.py` loads and checks it.

The bound schematic is [`design/comparator.fingers.spice`](../../design/comparator.fingers.spice).
`design/netlist.py` generates it from the [ported schematic](../../spec/decision-records/0002-reuse-sg13g2-latch.md)
and the [drawn geometry](../../spec/decision-records/0005-finger-and-junction-netlist.md).
Each core gate uses one card, as in the extraction.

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

`sim/candidates/*.dut.json` bind the circuits of the topology comparison
(issue #5, DR-0004). A candidate declares `"contract": ["comparator_dut"]`: it
defines that subcircuit only. `sim/dut.json` cannot narrow the contract.
`baseline.dut.json` binds the latch as that study ran it, before DR-0005
(`sim/topology-comparison/netlists/`), with the full contract. None of the
three is the bound design.

## Which benches use it

`sim/kltsim/` (decision time, tau, power, kickback, kickback into the SAR ADC
array source, the transient-noise bench of `sim/topology-comparison/`, and the
offset Monte Carlo of `sim/comparator-offset-transient-mc/`).
`python3 -m harness.cli` (the smoke bench) does not include a DUT.
