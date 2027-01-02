### Parts

| part | role | mm_ok | transistor cards | step (µV) | levels | draws per point | body is what ran | jobs | body sha256 |
|---|---|---|---|---|---|---|---|---|---|
| `cm_m050` | cm | 1 | 62 | 500 | 121 | 200 | nothing ran | — | `c25a17f5434085b6…` |
| `cm_p050` | cm | 1 | 62 | 500 | 121 | 200 | nothing ran | — | `dc619d258e67e08c…` |
| `ctl_mmoff` | mismatch_off | 0 | 62 | 500 | 121 | 20 | yes | klt-sim-6b3e64fd8f48fabc1e7c91472324, klt-sim-6b3e64fd8f48fabce332eabce813 | `49dcc41bbfaf1057…` |
| `ctl_series` | series | 1 | 62 | 500 | 121 | 200 | yes | klt-sim-bb2060075dc72e1a75e3d27a19d2 | `2b17073d5dc94cf6…` |
| `main.ff` | main | 1 | 62 | 500 | 121 | 200 | yes | klt-sim-df15ebd281a08c40a64ae028f76e, klt-sim-df15ebd281a08c40d44551477aee, klt-sim-df15ebd281a08c40dcf82fc288ba | `26372fedc52bb59e…` |
| `main.fs` | main | 1 | 62 | 500 | 121 | 200 | nothing ran | — | `619dd3721fc04719…` |
| `main.sf` | main | 1 | 62 | 500 | 121 | 200 | nothing ran | — | `0f320960cb6932df…` |
| `main.ss` | main | 1 | 62 | 500 | 121 | 200 | nothing ran | — | `48a306e6df901377…` |
| `main.tt` | main | 1 | 62 | 500 | 121 | 200 | yes | klt-sim-017bffb82336a5ffb60bfd9349d7, klt-sim-017bffb82336a5ffe3e6ea833b5b | `aa3615d02e3c7e50…` |

### 0.600 V, 45 points

| point | requested | usable | failed | at an edge | other unusable | not run | step (mV) | μ (mV) | σ_raw (mV) | 95 % interval of σ_raw (mV) | L (mV) | U (mV) | 15 mV | 8 mV |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ff_-40c_1.08v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.265 | 2.839 | 2.585–3.148 | 7.78 | 9.78 | pass | resolution-limited |
| `ff_-40c_1.20v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.263 | 2.756 | 2.510–3.056 | 7.53 | 9.53 | pass | resolution-limited |
| `ff_-40c_1.32v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.242 | 2.671 | 2.433–2.962 | 7.26 | 9.26 | pass | resolution-limited |
| `ff_125c_1.08v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.278 | 3.201 | 2.915–3.550 | 8.88 | 10.88 | pass | miss |
| `ff_125c_1.20v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.282 | 2.955 | 2.691–3.277 | 8.15 | 10.15 | pass | miss |
| `ff_125c_1.32v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.260 | 2.820 | 2.568–3.128 | 7.72 | 9.72 | pass | resolution-limited |
| `ff_27c_1.08v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.265 | 2.942 | 2.680–3.263 | 8.09 | 10.09 | pass | miss |
| `ff_27c_1.20v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.275 | 2.805 | 2.555–3.111 | 7.69 | 9.69 | pass | resolution-limited |
| `ff_27c_1.32v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.260 | 2.714 | 2.471–3.009 | 7.40 | 9.40 | pass | resolution-limited |
| `tt_-40c_1.20v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.265 | 2.762 | 2.515–3.063 | 7.55 | 9.55 | pass | resolution-limited |
| `tt_-40c_1.32v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.265 | 2.688 | 2.448–2.980 | 7.33 | 9.33 | pass | resolution-limited |
| `tt_125c_1.20v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.282 | 2.932 | 2.670–3.251 | 8.08 | 10.08 | pass | miss |
| `tt_125c_1.32v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.258 | 2.791 | 2.542–3.095 | 7.63 | 9.63 | pass | resolution-limited |
| `tt_27c_1.20v` | 200 | 200 | 0 | 0 | 0 | 0 | 0.5 | 0.273 | 2.803 | 2.552–3.108 | 7.68 | 9.68 | pass | resolution-limited |
| `tt_27c_1.32v` | 200 | 199 | 1 | 0 | 0 | 0 | 0.5 | 0.260 | 2.736 | 2.491–3.035 | 7.47 | 9.47 | no verdict (incomplete) | no verdict (incomplete) |

### 0.550 V and 0.650 V

`cm_m050` (common mode 0.550 V):

| point | requested | usable | failed | at an edge | other unusable | not run | step (mV) | μ (mV) | σ_raw (mV) | 95 % interval of σ_raw (mV) | L (mV) | U (mV) | 15 mV | 8 mV |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

`cm_p050` (common mode 0.650 V):

| point | requested | usable | failed | at an edge | other unusable | not run | step (mV) | μ (mV) | σ_raw (mV) | 95 % interval of σ_raw (mV) | L (mV) | U (mV) | 15 mV | 8 mV |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

Corner rule, from the 14 complete points at 0.600 V: `ff_125c_1.08v`, `ff_125c_1.20v`, `ff_27c_1.08v`. Run but not selected: none. Selected but not run: `cm_m050` at `ff_125c_1.08v`, `cm_m050` at `ff_125c_1.20v`, `cm_m050` at `ff_27c_1.08v`, `cm_p050` at `ff_125c_1.08v`, `cm_p050` at `ff_125c_1.20v`, `cm_p050` at `ff_27c_1.08v`. Study verdict: 15 mV **no verdict**, 8 mV **no verdict**.


### Points not graded

- no draw returned: 40 point(s) — `cm_m050` `ff_125c_1.08v`, `cm_m050` `fs_125c_1.08v`, `cm_m050` `sf_125c_1.08v`, `cm_m050` `ss_125c_1.08v`, `cm_m050` `tt_125c_1.08v`, `cm_p050` `ff_125c_1.08v`, `cm_p050` `fs_125c_1.08v`, `cm_p050` `sf_125c_1.08v`, `cm_p050` `ss_125c_1.08v`, `cm_p050` `tt_125c_1.08v`, `main.fs` `fs_-40c_1.08v`, `main.fs` `fs_-40c_1.20v`, `main.fs` `fs_-40c_1.32v`, `main.fs` `fs_125c_1.08v`, `main.fs` `fs_125c_1.20v`, `main.fs` `fs_125c_1.32v`, `main.fs` `fs_27c_1.08v`, `main.fs` `fs_27c_1.20v`, `main.fs` `fs_27c_1.32v`, `main.sf` `sf_-40c_1.08v`, `main.sf` `sf_-40c_1.20v`, `main.sf` `sf_-40c_1.32v`, `main.sf` `sf_125c_1.08v`, `main.sf` `sf_125c_1.20v`, `main.sf` `sf_125c_1.32v`, `main.sf` `sf_27c_1.08v`, `main.sf` `sf_27c_1.20v`, `main.sf` `sf_27c_1.32v`, `main.ss` `ss_-40c_1.08v`, `main.ss` `ss_-40c_1.20v`, `main.ss` `ss_-40c_1.32v`, `main.ss` `ss_125c_1.08v`, `main.ss` `ss_125c_1.20v`, `main.ss` `ss_125c_1.32v`, `main.ss` `ss_27c_1.08v`, `main.ss` `ss_27c_1.20v`, `main.ss` `ss_27c_1.32v`, `main.tt` `tt_-40c_1.08v`, `main.tt` `tt_125c_1.08v`, `main.tt` `tt_27c_1.08v`.

Points whose job did not run (40; no draw returned, not in the tables): `cm_m050` `ff_125c_1.08v`, `cm_m050` `fs_125c_1.08v`, `cm_m050` `sf_125c_1.08v`, `cm_m050` `ss_125c_1.08v`, `cm_m050` `tt_125c_1.08v`, `cm_p050` `ff_125c_1.08v`, `cm_p050` `fs_125c_1.08v`, `cm_p050` `sf_125c_1.08v`, `cm_p050` `ss_125c_1.08v`, `cm_p050` `tt_125c_1.08v`, `main.fs` `fs_-40c_1.08v`, `main.fs` `fs_-40c_1.20v`, `main.fs` `fs_-40c_1.32v`, `main.fs` `fs_125c_1.08v`, `main.fs` `fs_125c_1.20v`, `main.fs` `fs_125c_1.32v`, `main.fs` `fs_27c_1.08v`, `main.fs` `fs_27c_1.20v`, `main.fs` `fs_27c_1.32v`, `main.sf` `sf_-40c_1.08v`, `main.sf` `sf_-40c_1.20v`, `main.sf` `sf_-40c_1.32v`, `main.sf` `sf_125c_1.08v`, `main.sf` `sf_125c_1.20v`, `main.sf` `sf_125c_1.32v`, `main.sf` `sf_27c_1.08v`, `main.sf` `sf_27c_1.20v`, `main.sf` `sf_27c_1.32v`, `main.ss` `ss_-40c_1.08v`, `main.ss` `ss_-40c_1.20v`, `main.ss` `ss_-40c_1.32v`, `main.ss` `ss_125c_1.08v`, `main.ss` `ss_125c_1.20v`, `main.ss` `ss_125c_1.32v`, `main.ss` `ss_27c_1.08v`, `main.ss` `ss_27c_1.20v`, `main.ss` `ss_27c_1.32v`, `main.tt` `tt_-40c_1.08v`, `main.tt` `tt_125c_1.08v`, `main.tt` `tt_27c_1.08v`.

### Draws without an interval

| part | point | sample | ngspice seed | status | diagnostics |
|---|---|---|---|---|---|
| `main.tt` | `tt_27c_1.32v` | 103 | 1426518109 | failed | analysis_aborted; measurement; timestep_too_small |

### Controls

- **Mismatch off** (`mm_ok=0`, same seeds): 45 of 45 points pass. σ_raw values seen: [0.0]; distinct results per point: [1]; seeds equal to the main run's at the same sample index: 45 of 45 points.
- **Mismatch on**: 15 of the 15 points with returned draws pass (σ_raw > 0, and the two equal probe transistors differ, by a different amount, in every draw that returned a value). σ_raw 2.671 to 3.201 mV.
- **Known offset** (`ctl_series`, `tt_27c_1.20v`, +0.5 mV in series with `vinp`): mean shift -0.5000 mV, expected -0.500 mV; per-draw shifts {'-0.500': 200}; 200 paired, 0 unpaired; pass.
- Paired with the 0.600 V run, `cm_m050` at `ff_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
- Paired with the 0.600 V run, `cm_m050` at `fs_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
- Paired with the 0.600 V run, `cm_m050` at `sf_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
- Paired with the 0.600 V run, `cm_m050` at `ss_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
- Paired with the 0.600 V run, `cm_m050` at `tt_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
- Paired with the 0.600 V run, `cm_p050` at `ff_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
- Paired with the 0.600 V run, `cm_p050` at `fs_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
- Paired with the 0.600 V run, `cm_p050` at `sf_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
- Paired with the 0.600 V run, `cm_p050` at `ss_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
- Paired with the 0.600 V run, `cm_p050` at `tt_125c_1.08v`: mean change — mV over 0 draws (200 unpaired); changes {}.
