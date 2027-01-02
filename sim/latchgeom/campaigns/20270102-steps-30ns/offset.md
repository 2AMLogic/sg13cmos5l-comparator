# Whole-latch offset of the sizing steps

Three points only. Row 4 requires the full grid.

Seed 20260916, shared between points. Step 0.5 mV, span ±20 mV, one decision per level, 30 ns per level, 10 ns high. σ is the raw sample standard deviation of the interval midpoints. ± is one standard error, σ/√(2(N−1)). L and U bound |mean| + 3σ as spec row 4 defines them.

| Leg | Point | Draws | No interval | Mean (mV) | σ (mV) | L (mV) | U (mV) | Equal threshold pairs | Controls OK |
|---|---|---|---|---|---|---|---|---|---|
| dr0005 | tt/27/1.20 | 200 | 0 | +0.275 | 2.797 ± 0.140 | 7.66 | 9.67 | 0 | True |
| dr0005 | ss/-40/1.08 | 200 | 0 | +0.268 | 2.813 ± 0.141 | 7.70 | 9.71 | 0 | True |
| dr0005 | ff/125/1.32 | 200 | 0 | +0.255 | 2.813 ± 0.141 | 7.69 | 9.70 | 0 | True |
| sw2 | tt/27/1.20 | 200 | 0 | -0.287 | 2.912 ± 0.146 | 8.02 | 10.02 | 0 | True |
| sw2 | ss/-40/1.08 | 200 | 0 | -0.305 | 2.884 ± 0.145 | 7.95 | 9.96 | 0 | True |
| sw2 | ff/125/1.32 | 200 | 0 | -0.278 | 2.991 ± 0.150 | 8.25 | 10.25 | 0 | True |
| mt8_sw2 | tt/27/1.20 | 200 | 0 | -0.265 | 2.923 ± 0.147 | 8.03 | 10.04 | 0 | True |
| mt8_sw2 | ss/-40/1.08 | 200 | 0 | -0.233 | 2.870 ± 0.144 | 7.86 | 9.84 | 0 | True |
| mt8_sw2 | ff/125/1.32 | 200 | 0 | -0.268 | 2.965 ± 0.149 | 8.16 | 10.16 | 0 | True |
| mt8_sw2_l2 | tt/27/1.20 | 200 | 0 | +0.043 | 2.858 ± 0.143 | 7.82 | 9.62 | 0 | True |
| mt8_sw2_l2 | ss/-40/1.08 | 200 | 0 | +0.040 | 2.855 ± 0.143 | 7.81 | 9.61 | 0 | True |
| mt8_sw2_l2 | ff/125/1.32 | 200 | 0 | +0.025 | 2.919 ± 0.146 | 8.01 | 9.78 | 0 | True |

Controls.

| Leg | Point | Control | Draws | Result |
|---|---|---|---|---|
| dr0005 | tt/27/1.20 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| dr0005 | ss/-40/1.08 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| dr0005 | ff/125/1.32 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| dr0005 | tt/27/1.20 | 0.5 mV in series, same draws | 50 | mean shift -0.500 mV over 50 pairs, shifts seen (µV): -500 |
| sw2 | tt/27/1.20 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| sw2 | ss/-40/1.08 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| sw2 | ff/125/1.32 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| sw2 | tt/27/1.20 | 0.5 mV in series, same draws | 50 | mean shift -0.500 mV over 50 pairs, shifts seen (µV): -500 |
| mt8_sw2 | tt/27/1.20 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| mt8_sw2 | ss/-40/1.08 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| mt8_sw2 | ff/125/1.32 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| mt8_sw2 | tt/27/1.20 | 0.5 mV in series, same draws | 50 | mean shift -0.500 mV over 50 pairs, shifts seen (µV): -500 |
| mt8_sw2_l2 | tt/27/1.20 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| mt8_sw2_l2 | ss/-40/1.08 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| mt8_sw2_l2 | ff/125/1.32 | `mm_ok=0`, same seeds | 8 | 1 distinct value (+0.250 mV), 0 without an interval |
| mt8_sw2_l2 | tt/27/1.20 | 0.5 mV in series, same draws | 50 | mean shift -0.500 mV over 50 pairs, shifts seen (µV): -500 |

Draws without an interval, including controls: 0.

Jobs and SHA-256 of the deck and uncompressed result.

| Leg | Run | Job | Deck | Result |
|---|---|---|---|---|
| dr0005 | main | `klt-sim-743dc10cb064b38cf6b1a332a3ed`, `klt-sim-743dc10cb064b38cef14a283ee01`, `klt-sim-743dc10cb064b38cba2895013d76` | `1004580e478bbc7637e25a88283b22ee3914bb6b2d712196524dd7f072d04fb9` | `23b79d83de8a7d5ff529df308be0285874605c64c4b44a975aeb71ab3ed7c92e` |
| dr0005 | off | `klt-sim-fc6cabcc7e68fd5886788cf80886` | `538505b4826e039a31499b6495d3afa5a2e3f700cb75a07f3485df82060b1249` | `31b9bc223b708d350a61396b425070a4b1e413f2e84923782248f25595ed8331` |
| dr0005 | series | `klt-sim-0b60aef8e26c38d958fe7f4762d7` | `7b4bd578e3be66c6c1c8dd9066a1afa9f66135e20279a84af7747e563dffa209` | `ba26ef1c1a1c05202b7d8f67cdd45a24471a2cec46f3352feab2f5000355c638` |
| sw2 | main | `klt-sim-1beca05a91f8296bd63eb24025a8`, `klt-sim-1beca05a91f8296bab30ccda3405`, `klt-sim-1beca05a91f8296b7234acafa9be` | `323eaf0f681a14906e0509d9ede1303d6055c68bad9f04faa2bc4fb42b0b122f` | `00af921cb2130ef420650fa47f80d18f172f60961543ac2146cd40a95eb67581` |
| sw2 | off | `klt-sim-6288583926c57bd4de00ddadce11` | `5f817ab9e5d2cc5375bd352c054f5b07c08b92bd66db5ae0599608d6ab281808` | `77459ac3a2bad9a8fde357b511af0599a33b611c5d91a7bbc6091b0cdd019061` |
| sw2 | series | `klt-sim-a0ca33ae8b2b82a563268eac0c92` | `8fdd6a1bd112487d7d11a9b758d79e32f940093b06ab7b0493526175cec395e7` | `4f34428fadfd665b0d36c279f2ac974ee4f6f7ed3e39a76fc92f73748400c60d` |
| mt8_sw2 | main | `klt-sim-02b125799af1ab37a36574776ebc`, `klt-sim-02b125799af1ab3700d2d13b79ba`, `klt-sim-02b125799af1ab37aae85f4af340` | `564094cfad5e3d3e5ddf207d70eb07f9e76981a863f24bf3fc2db47c628ed9bf` | `498f0296038a531c9514030263cef5d55dc815f02e13dabd6b35216c04427ab0` |
| mt8_sw2 | off | `klt-sim-fe1ed35be81e58a8b3362272f58a` | `9b8555501629cd9debc3719f3528ec21d0c6990b4a8ba81d5b7b7cc38ae55188` | `0044dce98f8dd778808bfdc409a7fe2f67ea7d421797b8f1b54a127d6830fb0f` |
| mt8_sw2 | series | `klt-sim-5dc6d7fb42f4594a9d9adf31cc37` | `458f63c5af7ba7464ea4ff093fecb9c3b7a68daa770d080bc686b29537e91f7b` | `f691389461df227e242fdff1edd9fc5226a43348001e62db1d64d9cfe27f6838` |
| mt8_sw2_l2 | main | `klt-sim-8a132f91a13e9967011e36e18951`, `klt-sim-8a132f91a13e9967e3694963fe44`, `klt-sim-8a132f91a13e99672158e1ca6c02` | `636304a058f1df475e9e1e35d9317fbb17892955b774412d3de04438fcd63296` | `f4a71c5ed78dd80e775c30d2e671c12c97c7715fc33131a39d70d924fb1cf0a3` |
| mt8_sw2_l2 | off | `klt-sim-05f079ef34753547bf72faf9d701` | `2d8160685c01a72cd6654afe9281f62b6de850192fabe92bde60a8ed072cd988` | `9d8fa62369a00e9d33a95a78feaf4a0e46e087fb6b04a8dbfe5f6c2f79795893` |
| mt8_sw2_l2 | series | `klt-sim-d62da3c1ab4d629a8569c328fa4d` | `24277897156aeafb04d7877aab1f519c6d158682aaaec12a06deb782946203b8` | `2c5d51211fa5237031ff6e62dc3668947958d5b93d51c79b7d9ee1de5e32daac` |

## Interval of σ, resolution checks and change per step

The 95 % interval assumes normal offsets. Limits are 15 mV and 8 mV (stretch) on |mean| + 3σ. Three points do not grade row 4. Changes require both designs to pass their controls and share the same mismatch seeds. ± is one standard error. For the mean, use the sample standard deviation of paired differences divided by √N. For σ, omit each seed from both samples in turn (paired jackknife).

| Leg | Point | σ, 95 % interval (mV) | 15 mV | 8 mV | Distinct threshold pairs | Mean / σ from `dr0005` (mV) | Mean / σ from the step before (mV) |
|---|---|---|---|---|---|---|---|
| dr0005 | tt/27/1.20 | 2.797, 2.547 to 3.102 | within | not resolved | 200 of 200 | — | — |
| dr0005 | ss/-40/1.08 | 2.813, 2.562 to 3.119 | within | not resolved | 200 of 200 | — | — |
| dr0005 | ff/125/1.32 | 2.813, 2.562 to 3.119 | within | not resolved | 200 of 200 | — | — |
| sw2 | tt/27/1.20 | 2.912, 2.651 to 3.229 | within | misses | 200 of 200 | -0.5625 ± 0.3471 / +0.115 ± 0.183 | -0.5625 ± 0.3471 / +0.115 ± 0.183 |
| sw2 | ss/-40/1.08 | 2.884, 2.626 to 3.198 | within | not resolved | 200 of 200 | -0.5725 ± 0.3486 / +0.071 ± 0.179 | -0.5725 ± 0.3486 / +0.071 ± 0.179 |
| sw2 | ff/125/1.32 | 2.991, 2.724 to 3.317 | within | misses | 200 of 200 | -0.5325 ± 0.3486 / +0.178 ± 0.193 | -0.5325 ± 0.3486 / +0.178 ± 0.193 |
| mt8_sw2 | tt/27/1.20 | 2.923, 2.662 to 3.242 | within | misses | 200 of 200 | -0.5400 ± 0.3390 / +0.126 ± 0.181 | +0.0225 ± 0.3170 / +0.012 ± 0.203 |
| mt8_sw2 | ss/-40/1.08 | 2.870, 2.614 to 3.183 | within | not resolved | 200 of 200 | -0.5000 ± 0.3392 / +0.057 ± 0.176 | +0.0725 ± 0.3107 / -0.014 ± 0.195 |
| mt8_sw2 | ff/125/1.32 | 2.965, 2.700 to 3.288 | within | misses | 200 of 200 | -0.5225 ± 0.3358 / +0.152 ± 0.191 | +0.0100 ± 0.3232 / -0.026 ± 0.215 |
| mt8_sw2_l2 | tt/27/1.20 | 2.858, 2.602 to 3.169 | within | not resolved | 200 of 200 | -0.2325 ± 0.3269 / +0.061 ± 0.191 | +0.3075 ± 0.1514 / -0.065 ± 0.154 |
| mt8_sw2_l2 | ss/-40/1.08 | 2.855, 2.600 to 3.166 | within | not resolved | 200 of 200 | -0.2275 ± 0.3294 / +0.042 ± 0.186 | +0.2725 ± 0.1403 / -0.015 ± 0.145 |
| mt8_sw2_l2 | ff/125/1.32 | 2.919, 2.658 to 3.237 | within | misses | 200 of 200 | -0.2300 ± 0.3301 / +0.106 ± 0.199 | +0.2925 ± 0.1630 / -0.046 ± 0.159 |
