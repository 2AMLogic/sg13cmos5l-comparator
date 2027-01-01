# Geometry measurements

PDK pin `f7bca32694fe3d58be0cc7d9df4b9f5db7161a14`. MT current is the replica at 0.4 V drain bias with a 20 µA reference. The comparison and ranking use rising dout only. The core tables compare the slower of two valid flips at each point with the proposed limits in rows 6–8. A single point cannot establish a grid pass. A τ fit needs valid 1 and 0.1 mV flips in the same direction and a positive slope.

## Mirror and finger comparison

`comparison.json` SHA-256 `a00edcc6f9c854bd0c987362491d1534ea2901e91edafd3ff822456481a5c5c0`

ngspice 47, local, netlist SHA-256 `3af45518d4f8670be639f027c4dec4c42170631203d182622b517069c1068f37`

| Corner | Leg | Edge | MT (µA) | 50 mV (ns) | 1 mV (ns) | 0.1 mV (ns) | τ (ps) |
|---|---|---|---|---|---|---|---|
| ss/-40/1.32 | baseline | rise | 160.21 | 0.8171 | 1.0701 | 1.2101 | 60.8 |
| ss/-40/1.32 | mt | rise | 55.15 | 2.2975 | 2.9187 | 3.1358 | 94.3 |
| ss/-40/1.32 | others | rise | 160.21 | 0.7316 | 0.9716 | 1.1084 | 59.4 |
| ss/-40/1.32 | fingers | rise | 55.15 | 1.9860 | 2.5789 | 2.7818 | 88.1 |
| ss/-40/1.32 | junctions | rise | 160.21 | 0.8010 | 1.0449 | 1.1801 | 58.8 |
| ss/-40/1.32 | both | rise | 55.15 | 1.9460 | 2.5163 | 2.7110 | 84.6 |
| ss/-40/1.32 | old_group | rise | 80.63 | 1.4906 | 1.9581 | 2.1428 | 80.2 |
| ss/-40/1.32 | old_split | rise | 80.63 | 1.6454 | 2.1419 | 2.3310 | 82.1 |
| ss/-40/1.32 | minimum | rise | 80.63 | 1.6054 | 2.0743 | 2.2624 | 81.7 |
| ss/-40/1.32 | matched | rise | 80.63 | 1.5928 | 2.0418 | 2.2330 | 83.1 |
| ss/-40/1.32 | mixed | rise | 80.63 | 1.5508 | 1.9993 | 2.1964 | 85.6 |

## Switch control

`switch.json` SHA-256 `6f538f4fbc752dca60b8359470463cea7e2dba9cd35845be25cb3aaeea6822cd`

ngspice 47, local, netlist SHA-256 `0d8aaa5260f8bdb3368b10b60f32c70cc6e66255be1c73dcc1ad0a503be052ba`

| Corner | MSW | Off (fF) | On (mA) |
|---|---|---|---|
| ss/-40/1.32 | strip | 33.115 | 17.2757 |
| ss/-40/1.32 | group | 27.121 | 17.2757 |
| ss/-40/1.32 | equal | 33.115 | 17.2757 |
| ss/-40/1.32 | group_small | 18.212 | 17.2757 |
| ss/-40/1.32 | equal_small | 24.206 | 17.2757 |

## Core comparison, 20270101-matched

`core.json` SHA-256 `7e3ea30694f7aeb4fac4b75f29f3cea95ffab3b968e6168383f35b6a6a9d4a0b`

ngspice 47, local, netlist SHA-256 `b18e23625d7e49ad29d7640e015ad827739a35bbf78134c07d19eb655bbc6f25`

| Corner | Leg | Edge | 50 mV (ns) | 1 mV (ns) | 0.1 mV (ns) | τ (ps) |
|---|---|---|---|---|---|---|
| ss/-40/1.32 | graded | rise | 1.5508 | 1.9993 | 2.1964 | 85.6 |
| ss/-40/1.32 | graded | fall | 1.5011 | 1.9507 | 2.1482 | 85.8 |
| ss/-40/1.32 | graded | slower | 1.5508 (miss) | — | 2.1964 (miss) | 85.8 (met) |
| ss/-40/1.32 | devonly | rise | 1.5508 | 1.9993 | 2.1964 | 85.6 |
| ss/-40/1.32 | devonly | fall | 1.5011 | 1.9507 | 2.1482 | 85.8 |
| ss/-40/1.32 | devonly | slower | 1.5508 (miss) | — | 2.1964 (miss) | 85.8 (met) |
| ss/-40/1.32 | pex | rise | 1.9712 | 2.6378 | wrong first, no delay | invalid |
| ss/-40/1.32 | pex | fall | 1.9213 | 2.6469 | wrong end, no delay | invalid |
| ss/-40/1.32 | pex | slower | 1.9712 (miss) | — | invalid | invalid |

## Core comparison, 20270101-balanced

`core.json` SHA-256 `09049ec616a6fe255cda4c7fe687f9d97f983e9db13e96a9f0d92b33d3df1091`

ngspice 47, local, netlist SHA-256 `dc23d0bc6a4994a94177218e4942db8330f6ac80fffa750e9e32c8413f3a937c`

| Corner | Leg | Edge | 50 mV (ns) | 1 mV (ns) | 0.1 mV (ns) | τ (ps) |
|---|---|---|---|---|---|---|
| ss/-40/1.32 | graded | rise | 1.5508 | 1.9993 | 2.1964 | 85.6 |
| ss/-40/1.32 | graded | fall | 1.5011 | 1.9507 | 2.1482 | 85.8 |
| ss/-40/1.32 | graded | slower | 1.5508 (miss) | — | 2.1964 (miss) | 85.8 (met) |
| ss/-40/1.32 | devonly | rise | 1.5508 | 1.9993 | 2.1964 | 85.6 |
| ss/-40/1.32 | devonly | fall | 1.5011 | 1.9507 | 2.1482 | 85.8 |
| ss/-40/1.32 | devonly | slower | 1.5508 (miss) | — | 2.1964 (miss) | 85.8 (met) |
| ss/-40/1.32 | pex | rise | 1.7977 | 2.3886 | 2.6315 | 105.5 |
| ss/-40/1.32 | pex | fall | 1.7474 | 2.3397 | 2.5830 | 105.6 |
| ss/-40/1.32 | pex | slower | 1.7977 (miss) | — | 2.6315 (miss) | 105.6 (met) |

## 1 fF sensitivity of the 50 mV rising delay in ps

`rank_nodes.json` SHA-256 `bbab4e3921c6e489334880c464226fa1fc77bb53c65e8597559cca7c9e08ad4b`

ngspice 47, local, netlist SHA-256 `8bf193254c813dd12e55a3fa82f21adf711a46c000fa7b4ac3c0f764202a1d42`

| Node | ss/-40/1.32 | ss/-40/1.08 | tt/27/1.20 | Sum (ps) |
|---|---|---|---|---|
| ln | +25.2 | +24.6 | +18.2 | +68.0 |
| np | +24.8 | +23.9 | +17.6 | +66.3 |
| lnb | +6.8 | +8.4 | +5.7 | +20.9 |
| nn | +4.1 | +4.6 | +4.1 | +12.8 |
| tail | +3.7 | +3.5 | +3.2 | +10.4 |
| dout | +1.9 | +3.2 | +2.0 | +7.1 |
| doutb | +2.0 | +2.9 | +1.9 | +6.8 |
| na | +1.2 | +1.8 | +1.2 | +4.1 |
| lpb | +0.0 | +0.0 | +0.0 | +0.0 |
| nb | -0.1 | -0.2 | -0.1 | -0.5 |
| lp | -1.0 | -1.2 | -0.6 | -2.8 |
| tmid | -1.5 | -1.9 | -2.2 | -5.5 |

Invalid flips or errors at 12 of 39 points.

| Corner | Node | Status | Invalid flips |
|---|---|---|---|
| ss/-40/1.32 | np | error | 1 mV (wrong end, no delay) / 0.1 mV (wrong end, no delay) |
| ss/-40/1.08 | np | error | 1 mV (wrong end, no delay) / 0.1 mV (wrong end, no delay) |
| tt/27/1.20 | np | error | 1 mV (wrong end, no delay) / 0.1 mV (wrong end, no delay) |
| ss/-40/1.32 | nn | error | 1 mV (wrong first, no delay) / 0.1 mV (wrong first, no delay) |
| ss/-40/1.08 | nn | error | 1 mV (wrong first, no delay) / 0.1 mV (wrong first, no delay) |
| tt/27/1.20 | nn | error | 1 mV (wrong first, no delay) / 0.1 mV (wrong first, no delay) |
| ss/-40/1.32 | ln | error | 0.1 mV (wrong end, no delay) |
| ss/-40/1.08 | ln | error | 0.1 mV (wrong end, no delay) |
| tt/27/1.20 | ln | error | 1 mV (wrong end, no delay) / 0.1 mV (wrong end, no delay) |
| ss/-40/1.32 | lp | error | 0.1 mV (wrong first, no delay) |
| ss/-40/1.08 | lp | error | 0.1 mV (wrong first, no delay) |
| tt/27/1.20 | lp | error | 1 mV (wrong first, no delay) / 0.1 mV (wrong first, no delay) |
