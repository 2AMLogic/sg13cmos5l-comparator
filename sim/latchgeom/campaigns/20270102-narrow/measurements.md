# Geometry measurements

PDK pin `f7bca32694fe3d58be0cc7d9df4b9f5db7161a14`. MT current is the replica at 0.4 V drain bias with a 20 µA reference. The comparison and ranking use rising dout only. The core tables compare the slower of two valid flips at each point with the proposed limits in rows 6–8. A single point cannot establish a grid pass. A τ fit needs valid 1 and 0.1 mV flips in the same direction and a positive slope.

## Mirror and switch finger count, both directions

`narrow.envelope.json` SHA-256 `dc2bea89f5894beb5c4febd4dd8a4cabcd5681797abda19741e4f5c59acc86a0`

ngspice 47, batch, netlist SHA-256 `7cc85ab0e5d5784af857d497f7e4485a0c729a6b961dc83e1ea27f73f252b036`, job `klt-sim-69c089cb11583bcf4980a4b805da` on m6i.4xlarge, worker PDK stamp `store:f7bca32694fe3d58be0cc7d9df4b9f5db7161a14`

| Corner | Leg | Edge | MT (µA) | 50 mV (ns) | 1 mV (ns) | 0.1 mV (ns) | τ (ps) |
|---|---|---|---|---|---|---|---|
| ss/-40/1.32 | bound | rise | 80.63 | 1.5508 | 1.9993 | 2.1964 | 85.6 |
| ss/-40/1.32 | bound | fall | 80.63 | 1.5011 | 1.9507 | 2.1482 | 85.8 |
| ss/-40/1.32 | bound | slower | 80.63 | 1.5508 (miss) | — | 2.1964 (miss) | 85.8 (met) |
| ss/-40/1.32 | sw2 | rise | 80.63 | 1.1009 | 1.5067 | 1.6940 | 81.4 |
| ss/-40/1.32 | sw2 | fall | 80.63 | 1.0516 | 1.4583 | 1.6459 | 81.4 |
| ss/-40/1.32 | sw2 | slower | 80.63 | 1.1009 (met) | — | 1.6940 (met) | 81.4 (met) |
| ss/-40/1.32 | mt6_sw2 | rise | 120.94 | 0.7232 | 1.0038 | 1.1613 | 68.4 |
| ss/-40/1.32 | mt6_sw2 | fall | 120.94 | 0.6750 | 0.9558 | 1.1135 | 68.5 |
| ss/-40/1.32 | mt6_sw2 | slower | 120.94 | 0.7232 (met) | — | 1.1613 (met) | 68.5 (met) |
| ss/-40/1.08 | bound | rise | 80.63 | 1.4388 | 2.1797 | 2.7391 | 243.0 |
| ss/-40/1.08 | bound | fall | 80.63 | 1.3585 | 2.1002 | 2.6596 | 242.9 |
| ss/-40/1.08 | bound | slower | 80.63 | 1.4388 (met) | — | 2.7391 (miss) | 243.0 (met) |
| ss/-40/1.08 | sw2 | rise | 80.63 | 1.0877 | 1.7627 | 2.2998 | 233.2 |
| ss/-40/1.08 | sw2 | fall | 80.63 | 1.0076 | 1.6833 | 2.2201 | 233.1 |
| ss/-40/1.08 | sw2 | slower | 80.63 | 1.0877 (met) | — | 2.2998 (miss) | 233.2 (met) |
| ss/-40/1.08 | mt6_sw2 | rise | 120.94 | 0.7603 | 1.3164 | 1.8270 | 221.7 |
| ss/-40/1.08 | mt6_sw2 | fall | 120.94 | 0.6807 | 1.2371 | 1.7472 | 221.5 |
| ss/-40/1.08 | mt6_sw2 | slower | 120.94 | 0.7603 (met) | — | 1.8270 (met) | 221.7 (met) |
| tt/27/1.20 | bound | rise | 86.25 | 1.1360 | 1.5183 | 1.7159 | 85.8 |
| tt/27/1.20 | bound | fall | 86.25 | 1.0844 | 1.4674 | 1.6650 | 85.9 |
| tt/27/1.20 | bound | slower | 86.25 | 1.1360 (met) | — | 1.7159 (met) | 85.9 (met) |
| tt/27/1.20 | sw2 | rise | 86.25 | 0.8312 | 1.1706 | 1.3521 | 78.8 |
| tt/27/1.20 | sw2 | fall | 86.25 | 0.7800 | 1.1197 | 1.3014 | 78.9 |
| tt/27/1.20 | sw2 | slower | 86.25 | 0.8312 (met) | — | 1.3521 (met) | 78.9 (met) |
| tt/27/1.20 | mt6_sw2 | rise | 129.38 | 0.5750 | 0.8248 | 0.9693 | 62.7 |
| tt/27/1.20 | mt6_sw2 | fall | 129.38 | 0.5242 | 0.7742 | 0.9187 | 62.7 |
| tt/27/1.20 | mt6_sw2 | slower | 129.38 | 0.5750 (met) | — | 0.9693 (met) | 62.7 (met) |
