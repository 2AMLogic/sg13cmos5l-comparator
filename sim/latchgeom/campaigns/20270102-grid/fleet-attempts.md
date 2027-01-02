# Fleet submissions of 2027-01-02

Every `klt sim --backend batch` submission of the session that ran the
[grid record](../../records/20270102-grid.md), in the order of each
campaign's client logs. The logs themselves stay local.

44 job ids: 15 ran, one per request, and 29 never started. All 29 were
cancelled with `klt sim --cancel`. 27 of them were first read back with
`klt sim --job-status`; the two resubmitted noise controls were cancelled
while their launch was in progress. The state column is that reading.
A job that ran ended `failed` on the fleet when a corner missed a bound,
which is the bench's verdict and not a run error.

| Campaign | Client log | Job | Outcome in the client log | State read back before cancelling | Cancel |
|---|---|---|---|---|---|
| `20270102-grid` | `batch.log` | `klt-sim-b5dab7f4aeb2e5e9be664af9cc00` | submitted as a set; launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:51:53Z |
| `20270102-grid` | `batch.log` | `klt-sim-4bd08c0e388bc894433ae08b76bc` | submitted as a set; launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:35:09Z |
| `20270102-grid` | `batch.log` | `klt-sim-6db83a3b6dd0da26f1f739909c3c` | submitted as a set; launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:42:15Z |
| `20270102-grid` | `rank_nodes.client.log` | `klt-sim-b5dab7f4aeb2e5e96e5b6156d670` | refused, `batch_no_capacity` (176 vCPU running + 800 in flight of 1024) | pending, never started | cancelled 02:50:48Z |
| `20270102-grid` | `comparison.client.log` | `klt-sim-4bd08c0e388bc8948d3c0e4b754c` | refused, `batch_no_capacity` (176 vCPU running + 832 in flight of 1024) | pending, never started | cancelled 02:36:53Z |
| `20270102-grid` | `core.client.log` | `klt-sim-6db83a3b6dd0da26e67f92b7c21e` | refused, `batch_no_capacity` (176 vCPU running + 864 in flight of 1024) | pending, never started | cancelled 02:40:57Z |
| `20270102-grid` | `comparison.client3.log` | `klt-sim-4bd08c0e388bc8942fe0c7435e2b` | refused, `batch_no_capacity` (192 vCPU running + 768 in flight of 1024) | pending, never started | cancelled 02:33:04Z |
| `20270102-grid` | `core.client3.log` | `klt-sim-6db83a3b6dd0da2634888ad1edb1` | refused, `batch_no_capacity` (192 vCPU running + 800 in flight of 1024) | pending, never started | cancelled 02:39:47Z |
| `20270102-grid` | `rank_nodes.client3.log` | `klt-sim-b5dab7f4aeb2e5e9795d9cc5f450` | ran |  |  |
| `20270102-grid` | `comparison.client6.log` | `klt-sim-4bd08c0e388bc894a8e003919084` | refused, `batch_no_capacity` (192 vCPU running + 736 in flight of 1024) | pending | cancelled 02:38:28Z |
| `20270102-grid` | `core.client4.log` | `klt-sim-6db83a3b6dd0da260860239b486e` | ran |  |  |
| `20270102-grid` | `comparison.client8.log` | `klt-sim-4bd08c0e388bc894c75f8295b90a` | ran |  |  |
| `20270102-010557-60d3e89` | `kickback.client.log` | `klt-sim-da596b810e6b1340e23be03acd07` | launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:53:09Z |
| `20270102-010557-60d3e89` | `regeneration.client.log` | `klt-sim-70dd75b6959a5bed6ebd87d7be3a` | launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:46:02Z |
| `20270102-010557-60d3e89` | `regeneration_reversed.client.log` | `klt-sim-6e4a1c8a7f340a7f5cd4ea2f8642` | launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:43:38Z |
| `20270102-010557-60d3e89` | `kickback_halfstep.client.log` | `klt-sim-11efb359622a1b89dbb196ffe654` | launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:30:50Z |
| `20270102-010557-60d3e89` | `regeneration_halfstep.client.log` | `klt-sim-ea9478a06313b9e9e6f24dd1d5a3` | launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:55:06Z |
| `20270102-010557-60d3e89` | `regeneration.client2.log` | `klt-sim-70dd75b6959a5bed6ebd87d7be3a` | `--resume` of the stopped launch; it does not launch again | pending, never started | cancelled 02:46:02Z |
| `20270102-010557-60d3e89` | `kickback.client2.log` | `klt-sim-da596b810e6b1340e23be03acd07` | `--resume` of the stopped launch; it does not launch again | pending, never started | cancelled 02:53:09Z |
| `20270102-010557-60d3e89` | `kickback_halfstep.client2.log` | `klt-sim-11efb359622a1b89dbb196ffe654` | `--resume` of the stopped launch; it does not launch again | pending, never started | cancelled 02:30:50Z |
| `20270102-010557-60d3e89` | `regeneration_halfstep.client2.log` | `klt-sim-ea9478a06313b9e9e6f24dd1d5a3` | `--resume` of the stopped launch; it does not launch again | pending, never started | cancelled 02:55:06Z |
| `20270102-010557-60d3e89` | `regeneration_reversed.client2.log` | `klt-sim-6e4a1c8a7f340a7f5cd4ea2f8642` | `--resume` of the stopped launch; it does not launch again | pending, never started | cancelled 02:43:38Z |
| `20270102-010557-60d3e89` | `kickback_halfstep.client3.log` | `klt-sim-11efb359622a1b89b6662c7f4fca` | launch stopped by this session (SIGTERM) | pending, never started | cancelled 02:29:00Z |
| `20270102-010557-60d3e89` | `regeneration_halfstep.client3.log` | `klt-sim-ea9478a06313b9e966bfccf0c40a` | launch stopped by this session (SIGTERM) | pending, never started | cancelled 02:54:15Z |
| `20270102-010557-60d3e89` | `regeneration_reversed.client3.log` | `klt-sim-6e4a1c8a7f340a7fe37261f3821b` | launch stopped by this session (SIGTERM) | pending, never started | cancelled 02:44:50Z |
| `20270102-010557-60d3e89` | `regeneration.client3.log` | `klt-sim-70dd75b6959a5bed82941285a0e2` | ran |  |  |
| `20270102-010557-60d3e89` | `kickback.client3.log` | `klt-sim-da596b810e6b13408b2db946a1fd` | ran |  |  |
| `20270102-010557-60d3e89` | `regeneration_reversed.client6.log` | `klt-sim-6e4a1c8a7f340a7fb4884031abb0` | refused, `batch_no_capacity` (192 vCPU running + 832 in flight of 1024) | pending | cancelled 02:58:38Z |
| `20270102-010557-60d3e89` | `regeneration_halfstep.client6.log` | `klt-sim-ea9478a06313b9e9b104dd0e1fed` | ran |  |  |
| `20270102-010557-60d3e89` | `kickback_halfstep.client6.log` | `klt-sim-11efb359622a1b89e717384e4aa2` | ran |  |  |
| `20270102-010557-60d3e89` | `regeneration_reversed.client8.log` | `klt-sim-6e4a1c8a7f340a7f89bbb3e1b684` | ran |  |  |
| `20270102-noise` | `noise_activity.client.log` | `klt-sim-f1413ed0eb9657024f6917064392` | launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:55:57Z |
| `20270102-noise` | `noise_zero.client.log` | `klt-sim-e2fc49756b40ba8dad77f03b3da2` | launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:53:23Z |
| `20270102-noise` | `noise.client.log` | `klt-sim-9758d25771dbdbfc961ddcfa8a74` | launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:49:37Z |
| `20270102-noise` | `noise.client2.log` | `klt-sim-9758d25771dbdbfc961ddcfa8a74` | `--resume` of the stopped launch; it does not launch again | pending, never started | cancelled 02:49:37Z |
| `20270102-noise` | `noise_zero.client2.log` | `klt-sim-e2fc49756b40ba8dad77f03b3da2` | `--resume` of the stopped launch; it does not launch again | pending, never started | cancelled 02:53:23Z |
| `20270102-noise` | `noise_activity.client2.log` | `klt-sim-f1413ed0eb9657024f6917064392` | `--resume` of the stopped launch; it does not launch again | pending, never started | cancelled 02:55:57Z |
| `20270102-noise` | `noise_zero.client3.log` | `klt-sim-e2fc49756b40ba8df47356cf59cd` | launch stopped by this session (SIGTERM) | pending, never started | cancelled 02:53:38Z |
| `20270102-noise` | `noise_activity.client3.log` | `klt-sim-f1413ed0eb965702bf71a2c7e04a` | launch stopped by this session (SIGTERM) | pending, never started | cancelled 02:56:47Z |
| `20270102-noise` | `noise.client3.log` | `klt-sim-9758d25771dbdbfca780ca40f3e7` | ran |  |  |
| `20270102-noise` | `noise_zero.client6.log` | `klt-sim-e2fc49756b40ba8d0a6fcee697d6` | ran |  |  |
| `20270102-noise` | `noise_activity.client6.log` | `klt-sim-f1413ed0eb965702eceef1832574` | ran |  |  |
| `20270102-noise` | `noise_zero.client7.log` | `klt-sim-e2fc49756b40ba8d93b8c3db9590` | sent again by a faulty retry loop after the run had succeeded; cancelled before launch | not read | cancelled 02:50:26Z |
| `20270102-noise` | `noise_activity.client7.log` | `klt-sim-f1413ed0eb965702fa9ed44fdf9d` | sent again by a faulty retry loop after the run had succeeded; cancelled before launch | not read | cancelled 02:51:39Z |
| `20270102-ratio` | `ratio.client.log` | `klt-sim-bf4b4153cd58b90e580987042217` | launch script stopped at the 900 s client limit (`batch_launch_unknown`) | pending, never started | cancelled 02:52:26Z |
| `20270102-ratio` | `ratio.client2.log` | `klt-sim-bf4b4153cd58b90e580987042217` | `--resume` of the stopped launch; it does not launch again | pending, never started | cancelled 02:52:26Z |
| `20270102-ratio` | `kick_mt6.client.log` | `klt-sim-7906b0dd36869951024dd6ade16b` | refused, `batch_no_capacity` (272 vCPU running + 800 in flight of 1024) | pending, never started | cancelled 02:47:14Z |
| `20270102-ratio` | `kick_mt8.client.log` | `klt-sim-8bc773ea7247695756e9d26ee108` | refused, `batch_no_capacity` (272 vCPU running + 800 in flight of 1024) | pending, never started | cancelled 02:48:22Z |
| `20270102-ratio` | `ratio.client3.log` | `klt-sim-bf4b4153cd58b90ecdfa2af96888` | launch stopped by this session (SIGTERM) | pending, never started | cancelled 02:52:52Z |
| `20270102-ratio` | `ratio.client6.log` | `klt-sim-bf4b4153cd58b90e878736e5579d` | ran |  |  |
| `20270102-ratio` | `kick_mt8.client6.log` | `klt-sim-f8b94a163718aafe66fa7d72b14f` | ran |  |  |
| `20270102-ratio` | `kick_mt6.client6.log` | `klt-sim-e17c39c8aa56ed1edf4ce684b77c` | ran |  |  |
| `20270102-narrow` | `narrow.client1.log` | `klt-sim-69c089cb11583bcf4980a4b805da` | ran |  |  |
