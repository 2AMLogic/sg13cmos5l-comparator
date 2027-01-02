# Fleet submissions of the resize campaign

Every `klt sim --backend batch` submission of the session that ran the
[resize record](../../records/20270102-resize.md), in the order of its
client logs. The logs themselves stay local.

59 job ids: 45 ran, 13 never started and 1 was interrupted by a
Spot reclaim. Each of the 13 was read back as `pending` with
`klt sim --job-status` and then cancelled with `klt sim --cancel`. A job
that ran ended `fail` when a corner missed a bound or a control failed as
it must, which is the bench's verdict and not a run error.

| Submission | Request | Job | Outcome in the client log | Cancel |
|---|---|---|---|---|
| steps set | `steps` | `klt-sim-f34eb4a33d0e00b1076f642a3b05` | ran |  |
| steps set | `kick_mt6_sw2` | `klt-sim-22b3805d19d5114082b17ea17a6e` | ran |  |
| steps set | `kick_sw2` | `klt-sim-f9f34f9499aac29663b4c7b14062` | ran |  |
| steps set | `kick_dr0005` | `klt-sim-56d5f8cec4ee7da9b57e51ff5b90` | ran, bench verdict fail |  |
| more | `more` | `klt-sim-d872de9944edf0af96b38e55ca86` | ran |  |
| core grid | `core` | `klt-sim-56e8feb8e75608a5efae088c9171` | ran |  |
| step cost set | `regen_mt6_sw2` | `klt-sim-e7364d216559843134da9ce35b20` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:02:24Z |
| step cost set | `regen_dr0005` | `klt-sim-ea31fdf168dfd6390940438bd1c7` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:01:14Z |
| step cost set | `regen_sw2` | `klt-sim-b374da31759967f6c141606bb0ff` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:02:34Z |
| step cost set | `kick_mt8_sw2` | `klt-sim-afd2971c1d8013cac8e3ae2f5569` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:01:02Z |
| step cost set | `regen_mt8_sw2` | `klt-sim-505b240623ef33ef036501c1ebbd` | ran |  |
| 45-point set | `kickback_halfstep` | `klt-sim-4ddd2efedc62bfed98032993fd83` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:22:43Z |
| 45-point set | `regeneration` | `klt-sim-c8f775d1618725d3ca7e10b0559d` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:22:53Z |
| 45-point set | `kickback` | `klt-sim-a942b5e618567fcc7d64a50907ca` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:22:24Z |
| 45-point set | `regeneration_reversed` | `klt-sim-78c0af17b529ec7bf100b53e5d52` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:22:34Z |
| 45-point set | `regeneration_halfstep` | `klt-sim-a7a334b95ff4a6bfb6bd5dc8481d` | launched, then interrupted by a Spot reclaim after 155 s | nothing to cancel 04:23:01Z |
| offset set | `offset_dr0005_ser` | `klt-sim-02d71713f37fa08504711a675714` | ran; the set summary still lists it as `not_launched` |  |
| offset set | `offset_dr0005_off` | `klt-sim-f7c8ba8560226d48c2762e0f3c18` | ran; the set summary still lists it as `not_launched` |  |
| offset set | `offset_dr0005` | `klt-sim-2310ce12c4781fabf8e0aeff5cf6` | ran |  |
| offset set | `offset_dr0005` | `klt-sim-2310ce12c4781fab713eec38982b` | ran |  |
| offset set | `offset_dr0005` | `klt-sim-2310ce12c4781fabc96578678546` | capacity wait exhausted, left submitted; klt launched it after the other shards, ran |  |
| offset set | `offset_mt8_sw2_l2_off` | `klt-sim-98fb2f31b9b31741c665e2931a3e` | ran |  |
| offset set | `offset_mt8_sw2_l2` | `klt-sim-5105822ea0178e3900fd62d01877` | ran |  |
| offset set | `offset_mt8_sw2_l2` | `klt-sim-5105822ea0178e39f3f1e93e4974` | ran |  |
| offset set | `offset_mt8_sw2_l2` | `klt-sim-5105822ea0178e39ad4f0013fb44` | ran |  |
| offset set | `offset_mt8_sw2_l2_ser` | `klt-sim-2e3e07b9beb2c306dac88deebc3d` | ran |  |
| offset set | `offset_mt8_sw2_off` | `klt-sim-6db341122462831d5f0d3287b2c9` | ran |  |
| offset set | `offset_mt8_sw2` | `klt-sim-abfa5c044fb7e8bd1296c7165f47` | ran |  |
| offset set | `offset_mt8_sw2` | `klt-sim-abfa5c044fb7e8bd8204c513991b` | ran |  |
| offset set | `offset_mt8_sw2` | `klt-sim-abfa5c044fb7e8bda6306cef14e9` | ran |  |
| offset set | `offset_mt8_sw2_ser` | `klt-sim-fbb02769c9501e2932ca31fbc343` | ran |  |
| offset set | `offset_sw2_off` | `klt-sim-f20fe0ba1e59fa3ed6c556d5c659` | ran |  |
| offset set | `offset_sw2` | `klt-sim-e459645a481f7cf8bff8bce466ed` | ran |  |
| offset set | `offset_sw2` | `klt-sim-e459645a481f7cf84419aa3e1f06` | ran |  |
| offset set | `offset_sw2` | `klt-sim-e459645a481f7cf82fb98adcf4db` | ran |  |
| offset set | `offset_sw2_ser` | `klt-sim-448b4ce306c4872712301e61e768` | ran |  |
| noise set, `sw2` | `noise` | `klt-sim-8e7cd1eb4a39fa41a0bae0a6ecf2` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:03:15Z |
| noise set, `sw2` | `noise_activity` | `klt-sim-f7ea99fc2031e6817eaa10a88d75` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:03:03Z |
| noise set, `sw2` | `noise_zero` | `klt-sim-6b2e12da04ba8beb9f6a03ad3279` | ran |  |
| noise set, `mt8_sw2` | `noise_activity` | `klt-sim-be60b83e38bceb6a73b1d8536b7c` | ran |  |
| noise set, `mt8_sw2` | `noise_zero` | `klt-sim-cab93a6bfbe15332ffad4942aa56` | ran |  |
| noise set, `mt8_sw2` | `noise` | `klt-sim-a1fa37036c0c3201003e6501bc8a` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 04:03:29Z |
| noise set, bound netlist | `noise_zero` | `klt-sim-bb92a857e4571bb47724477b7826` | ran |  |
| noise set, bound netlist | `noise` | `klt-sim-cb8b3779661d62e079ebfda03dce` | ran |  |
| noise set, bound netlist | `noise_activity` | `klt-sim-d72edd3b672d1726c9d3dacda5ec` | ran |  |
| noise, `sw2`, second submission | `noise_activity` | `klt-sim-f7ea99fc2031e681aa9e99a91cc5` | ran |  |
| noise, `sw2`, second submission | `noise` | `klt-sim-8e7cd1eb4a39fa41fd3f1499e7f0` | ran, bench verdict fail |  |
| noise, `mt8_sw2`, second submission | `noise` | `klt-sim-a1fa37036c0c32016e6bf0c9bbe8` | ran |  |
| step cost set, second submission | `kick_mt8_sw2` | `klt-sim-afd2971c1d8013ca0304c0d3b8b4` | ran |  |
| step cost set, second submission | `regen_dr0005` | `klt-sim-ea31fdf168dfd639010c974f9213` | ran, bench verdict fail |  |
| step cost set, second submission | `regen_mt6_sw2` | `klt-sim-e7364d21655984314dffb1e8b4bc` | ran |  |
| step cost set, second submission | `regen_sw2` | `klt-sim-b374da31759967f6567e893fdfe6` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 05:06:22Z |
| 45-point set, second submission | `kickback` | `klt-sim-a942b5e618567fcc44b59a7703e9` | ran, bench verdict fail |  |
| 45-point set, second submission | `regeneration` | `klt-sim-c8f775d1618725d3c53f4db8225f` | ran |  |
| 45-point controls, second submission | `kickback_halfstep` | `klt-sim-4ddd2efedc62bfed71cd3b7c51b9` | ran, bench verdict fail |  |
| 45-point controls, second submission | `regeneration_halfstep` | `klt-sim-a7a334b95ff4a6bf963b0828320e` | ran |  |
| 45-point controls, second submission | `regeneration_reversed` | `klt-sim-78c0af17b529ec7b2c7fcc3861b1` | ran, bench verdict fail |  |
| step cost, third submission | `regen_sw2` | `klt-sim-b374da31759967f63acf17b60999` | accepted, not launched within the 600 s wait (`not_launched`) | cancelled 05:17:13Z |
| step cost, fourth submission | `regen_sw2` | `klt-sim-b374da31759967f67ebb59fe9105` | ran, bench verdict fail |  |
