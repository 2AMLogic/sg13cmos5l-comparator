"""The offset Monte Carlo bench: staircase, card check, statistic, reducer. No PDK needed."""

import hashlib
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sim"))

from harness import dut  # noqa: E402
from kltsim import offset  # noqa: E402


def fake_envelope(campaign: Path, name: str, vos_mv, *, drop=(), pair=True, lost=(),
                  seed0=1000) -> None:
    """An envelope for a built part, with each draw's true offset from ``vos_mv``."""
    req = json.loads((campaign / f"{name}.request.json").read_text())
    bench = req["_bench"]
    body = (campaign / f"{name}.body.spice").read_bytes()
    corners = req["corners"]
    if "units" in corners:
        grid = [(u["process"], u["supply_v"]["vsup"], u["temperature_c"]) for u in corners["units"]]
    else:
        grid = [(p, v, t) for p in corners["process"] for v in corners["supply_v"]["vsup"]
                for t in corners["temperature_c"]]
    out = []
    for proc, supply, temp in grid:
        for k in range(req["monte_carlo"]["n"]):
            true_uv = vos_mv(proc, supply, temp, k) * 1000 - bench["series_uv"]
            levels = offset.levels_uv(bench["span_uv"], bench["step_uv"])
            high = sum(1 for lv in levels if lv > true_uv)
            values = {"highcount": float(high), "ntrans": 1.0 if 0 < high < len(levels) else 0.0,
                      "rail_err": 1e-6, "d_first": 0.0, "d_last": 1.0, "vos_mv": 0.0,
                      "pair_di_a": (1e-7 * (k + 1) if pair else 0.0), "vdiff_first_v": -0.03,
                      "vdiff_last_v": 0.03, "vdd_meas": supply, "temp_meas": temp,
                      "vcm_meas": 0.6, "vbias_v": 0.31}
            gone = (proc, supply, temp) in lost   # a shard that never ran
            failed = gone or (proc, supply, temp, k) in drop
            code = "lost_shard" if gone else "timestep_too_small"
            out.append({
                "process": proc, "supply_v": {"vsup": supply}, "temperature_c": temp,
                "status": "error" if failed else "pass", "runtime_s": 1.0,
                "monte_carlo": {"sample_index": k, "seed": seed0 + k, "mismatch_seed": 5000 + k},
                "diagnostics": [{"code": code}] if failed else [],
                "measurements": [{"name": n, "value": None if failed else v}
                                 for n, v in values.items()],
            })
    env = {"status": "pass", "corners": out, "environment": {
        "netlist_sha256": hashlib.sha256(body).hexdigest(), "engine_version": "47",
        "monte_carlo": {"seed_scope": "shared"}, "remote": {"job_id": f"klt-sim-{name}"}}}
    (campaign / f"{name}.envelope.json").write_text(json.dumps(env))


class StaircaseTest(unittest.TestCase):
    def test_levels(self):
        lv = offset.levels_uv(30_000, 500)
        self.assertEqual((len(lv), lv[0], lv[60], lv[-1]), (121, -30_000, 0, 30_000))
        self.assertEqual({b - a for a, b in zip(lv, lv[1:])}, {500})
        with self.assertRaises(ValueError):
            offset.levels_uv(30_000, 700)

    def test_circuit_has_one_read_per_level(self):
        text, info = offset.circuit(30_000, 500)
        self.assertNotIn("@", text.split("vsup vdd", 1)[1])
        self.assertEqual(text.count("@"), 0)
        self.assertEqual(info["levels"], 121)
        self.assertEqual(sum(line.startswith(".meas tran d") for line in text.splitlines()), 121)
        self.assertIn("+ 1800.0000n 0u 1829.8000n 0u", text)
        self.assertIn(".meas tran d60 find v(doutn) at=1827.0000n", text)
        self.assertIn("Cldb doutb 0 {c_load}", text)
        # every level and every neighbouring pair is summed exactly once
        sums = "\n".join(line for line in text.splitlines() if line.startswith(".meas tran hs"))
        self.assertEqual(sorted(int(t[1:]) for t in sums.replace("'", "+").split("+")
                                if t[:1] == "d" and t[1:].isdigit()), list(range(121)))
        self.assertEqual(text.count("abs(d"), 120)

    def test_series_and_common_mode_fields(self):
        text, _ = offset.circuit(30_000, 500, vcm_delta_uv=-50_000, series_uv=500)
        self.assertIn(".param vcm_delta=-50000u", text)
        self.assertIn(".param v_series=500u", text)


class CardCheckTest(unittest.TestCase):
    def setUp(self):
        self.dut = dut.load()

    def test_every_card_carries_the_switch(self):
        for mm_ok in (1, 0):
            text, info = offset.body("t", self.dut, mm_ok=mm_ok, span_uv=30_000, step_uv=500)
            cards = offset.mos_cards(text)
            self.assertEqual(info["mos_cards"], len(cards))
            # counted here without offset.mos_cards: every card of the bound
            # netlist that names a transistor model, and the two probes
            in_dut = sum(1 for line in self.dut.netlist_bytes.decode().splitlines()
                         if line[:1] in "xX" and " sg13_lv_" in line)
            self.assertEqual(len(cards), in_dut + 2)
            # design/comparator.fingers.spice (DR-0005): 40 finger cards and 12
            # output-stage cards in `comparator`, 7 in the unused analog
            # sub-model, the bias diode, and the 2 probes
            self.assertEqual(len(cards), 62)
            self.assertEqual({value for _, _, value in cards}, {str(mm_ok)})

    def test_refuses_a_card_without_it(self):
        text, _ = offset.body("t", self.dut, mm_ok=1, span_uv=30_000, step_uv=500)
        card = ("XM1_F1 np vinp tail vss sg13_lv_nmos w=6u l=0.34u ng=1 m=1 "
                "as=3p ad=1.5p ps=13u pd=6.5u mm_ok=1")
        self.assertEqual(text.count(card), 1)
        for bad in (text.replace(card, card[:-len(" mm_ok=1")]),
                    text.replace(card, card[:-1] + "0"),
                    text + "\nM9 a b c d sg13g2_lv_nmos_psp w=1u l=1u\n",
                    "* nothing here\n"):
            with self.assertRaises(SystemExit):
                offset.check_mm_ok(bad, 1)


class StatisticTest(unittest.TestCase):
    def test_spec_example(self):
        b = offset.bounds_mv([-1.5] * 100 + [1.5] * 100, 3)
        self.assertEqual([round(b["L_mv"], 2), round(b["U_mv"], 2)], [0.0, 10.52])

    def test_chi_square_interval(self):
        self.assertAlmostEqual(offset.chi2_ppf(0.025, 199), 161.826, places=2)
        self.assertAlmostEqual(offset.chi2_ppf(0.975, 199), 239.960, places=2)
        self.assertAlmostEqual(offset.chi2_ppf(0.95, 10), 18.307, places=3)
        lo, hi = offset.sigma_ci95(1.0, 200)
        self.assertAlmostEqual(lo, 0.9107, places=4)
        self.assertAlmostEqual(hi, 1.1089, places=4)

    def test_verdict(self):
        s = {"L_mv": 6.0, "U_mv": 9.0, "sigma_raw_mv": 2.0}
        self.assertEqual(offset.verdict(s, 15.0, 500), "pass")
        self.assertEqual(offset.verdict(s, 5.0, 500), "miss")
        self.assertEqual(offset.verdict(s, 8.0, 500), "resolution-limited")
        self.assertEqual(offset.verdict(s, 8.0, 1000), "unresolved (halve step)")
        self.assertEqual(offset.verdict(None, 15.0, 500), "no verdict (incomplete)")
        zero = {"L_mv": 0.0, "U_mv": 1.0, "sigma_raw_mv": 0.0}
        self.assertEqual(offset.verdict(zero, 15.0, 500), "resolution-limited")
        self.assertEqual(offset.verdict(zero, 15.0, 500, mismatch_on=False), "pass")

    def test_classify(self):
        ok = {"highcount": 54.0, "ntrans": 1.00005, "rail_err": -7.7e-6, "d_first": 3e-7, "d_last": 1.0}
        self.assertEqual(offset.classify(ok, 121, 30_000, 500), ("ok", 3.25))
        cases = {
            "failed": {**ok, "ntrans": None},
            "edge_all_low": {**ok, "highcount": 0.0, "ntrans": 0.0},
            "edge_all_high": {**ok, "highcount": 121.0, "ntrans": 0.0},
            "multiple_transitions": {**ok, "ntrans": 3.0},
            "undecided_level": {**ok, "highcount": 53.6},
            "inverted": {**ok, "d_first": 1.0, "d_last": 0.0},
        }
        for want, meas in cases.items():
            self.assertEqual(offset.classify(meas, 121, 30_000, 500), (want, None))
        self.assertEqual(offset.classify({**ok, "rail_err": 0.2}, 121, 30_000, 500)[0],
                         "undecided_level")


class RequestTest(unittest.TestCase):
    def test_parts(self):
        parts = {p["name"]: p for p in offset.plan(["main", "controls"], [], 500, 30_000, "")}
        self.assertEqual(sorted(parts), ["ctl_mmoff", "ctl_series", "main.ff", "main.fs",
                                         "main.sf", "main.ss", "main.tt"])
        self.assertEqual(parts["main.tt"]["corners"]["process"], ["mos_tt_mismatch"])
        self.assertEqual(len(parts["ctl_mmoff"]["corners"]["process"]), 5)
        self.assertEqual((parts["ctl_mmoff"]["mm_ok"], parts["ctl_mmoff"]["n"]), (0, 20))
        cm = offset.plan(["cm"], ["ff_125c_1.08v"], 500, 30_000, "")
        self.assertEqual([p["vcm_delta_uv"] for p in cm], [-50_000, 50_000])
        self.assertEqual(cm[0]["corners"]["units"][0],
                         {"process": "mos_ff_mismatch", "temperature_c": 125, "supply_v": {"vsup": 1.08}})
        with self.assertRaises(SystemExit):
            offset.parse_point("tt_27c_1.10v")

    def test_request(self):
        _, info = offset.circuit(30_000, 500)
        req = offset.request("b.spice", info, offset.grid(["tt"]), n=200, span_uv=30_000,
                             step_uv=500, series_uv=0, meta={"role": "main", "mm_ok": 1})
        self.assertEqual(req["monte_carlo"], {"n": 200, "seed": 20260916, "vary": "mismatch",
                                              "seed_scope": "shared"})
        self.assertEqual(req["analysis"]["args"], "100p 3630n")
        vos = next(m for m in req["measurements"] if m["name"] == "vos_mv")["spice"]
        self.assertIn("(-30000+(121-highcount-0.5)*500)*1e-3", vos)
        self.assertEqual(req["options"]["save_mode"], "netlist")
        self.assertEqual(req["batch"], {"launch_timeout_s": 2400})


class ReduceTest(unittest.TestCase):
    def build(self, tmp):
        campaign = Path(tmp) / "c"
        offset.build(campaign, ["main", "controls"], [], 500, 30_000, "", "")
        rng = random.Random(1)
        draws = [rng.gauss(0.1, 3.0) for _ in range(200)]
        return campaign, lambda proc, supply, temp, k: draws[k]

    def test_controls_and_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign, vos = self.build(tmp)
            drop = {("mos_tt_mismatch", 1.08, -40, 7)}
            fake_envelope(campaign, "main.tt", vos, drop=drop)
            fake_envelope(campaign, "ctl_series", vos)
            fake_envelope(campaign, "ctl_mmoff", lambda *a: 0.0, pair=False)
            s = offset.reduce(campaign)
            self.assertEqual(sorted(s["parts_without_envelope"]),
                             ["main.ff", "main.fs", "main.sf", "main.ss"])
            pts = s["points"]["main.tt"]
            self.assertEqual(len(pts), 9)
            short = pts["tt_-40c_1.08v"]
            self.assertEqual((short["usable"], short["failed"], short["complete"]), (199, 1, False))
            self.assertEqual(short["verdict"]["target"], "no verdict (incomplete)")
            self.assertEqual(short["unusable_draws"][0]["sample_index"], 7)
            full = pts["tt_27c_1.20v"]
            self.assertTrue(full["complete"])
            self.assertEqual(full["verdict"]["target"], "pass")
            self.assertAlmostEqual(full["stats"]["U_mv"] - full["stats"]["L_mv"],
                                   2 * 0.25 * (1 + 3 * (200 / 199) ** 0.5), places=9)
            series = s["controls"]["series"]["ctl_series"]["tt_27c_1.20v"]
            self.assertEqual(series["shift_counts_mv"], {"-0.500": 200})
            self.assertTrue(series["pass"])
            off = s["controls"]["mismatch_off"]
            self.assertEqual(len(off), 45)
            self.assertTrue(all(v["pass"] for k, v in off.items() if k.startswith("tt_")))
            self.assertTrue(off["tt_27c_1.20v"]["seeds_equal_main"])
            self.assertFalse(off["ff_27c_1.20v"]["seeds_equal_main"])  # main.ff not returned
            self.assertTrue(s["controls"]["mismatch_on"]["tt_27c_1.20v"]["pass"])
            self.assertTrue(full["graded"])
            self.assertEqual(full["not_graded_because"], [])
            self.assertTrue(all(i["body_is_what_ran"] for i in s["parts"].values()))
            text = offset.tables(s)
            self.assertIn("| `tt_-40c_1.08v` | 200 | 199 | 1 | 0 | 0 | 0 |", text)
            self.assertIn("timestep_too_small", text)
            rows = (campaign / "samples.csv").read_text().splitlines()
            self.assertEqual(len(rows), 1 + 9 * 200 + 200 + 45 * 20)

    def test_a_split_part_is_checked_against_every_jobs_netlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign, vos = self.build(tmp)
            fake_envelope(campaign, "main.tt", vos)
            path = campaign / "main.tt.envelope.json"
            env = json.loads(path.read_text())
            sha = env["environment"]["netlist_sha256"]
            env["environment"]["remote"] = {"job_ids": ["a", "b"], "fleet": [
                {"job_id": "a", "runner_netlist_closure": [{"sha256": sha}],
                 "runner_klt_version": "0.10.0", "instance_type": "m6i.4xlarge"},
                {"job_id": "b", "runner_netlist_closure": [{"sha256": sha}],
                 "runner_klt_version": "0.10.0", "instance_type": "c7i.4xlarge"}]}
            path.write_text(json.dumps(env))
            info = offset.reduce(campaign)["parts"]["main.tt"]
            self.assertTrue(info["body_is_what_ran"])
            self.assertEqual((info["jobs_reporting_netlist"], info["runner_klt_version"],
                              info["instance_types"], info["job_ids"]),
                             (2, "0.10.0", ["c7i.4xlarge", "m6i.4xlarge"], ["a", "b"]))
            # one job that simulated something else is enough to say NO
            env["environment"]["remote"]["fleet"][1]["runner_netlist_closure"] = [{"sha256": "0" * 64}]
            path.write_text(json.dumps(env))
            s = offset.reduce(campaign)
            self.assertFalse(s["parts"]["main.tt"]["body_is_what_ran"])
            self.assertIn("the checked body is not the netlist that ran",
                          s["points"]["main.tt"]["tt_27c_1.20v"]["not_graded_because"])
            self.assertIn("| 200 | NO | a, b |", offset.tables(s))
            # a part none of whose jobs ran has no netlist to compare
            grid = [("mos_ff_mismatch", v, c) for v in offset.SUPPLIES for c in offset.TEMPERATURES]
            fake_envelope(campaign, "main.ff", vos, lost=grid)
            s = offset.reduce(campaign)
            self.assertEqual(s["parts"]["main.ff"]["draws_ran"], 0)
            self.assertIn("| 200 | nothing ran | klt-sim-main.ff |", offset.tables(s))

    def test_mismatch_off_control_must_use_the_main_runs_seeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign, vos = self.build(tmp)
            fake_envelope(campaign, "main.tt", vos)
            fake_envelope(campaign, "ctl_mmoff", lambda *a: 0.0, pair=False, seed0=2000)
            s = offset.reduce(campaign)
            off = s["controls"]["mismatch_off"]["tt_27c_1.20v"]
            self.assertTrue(off["pass"])               # zero spread, identical draws
            self.assertFalse(off["seeds_equal_main"])  # but other seeds than the main run
            point = s["points"]["main.tt"]["tt_27c_1.20v"]
            self.assertFalse(point["graded"])
            self.assertEqual(point["verdict"]["target"], "not graded")
            self.assertEqual(point["not_graded_because"],
                             ["mismatch-off control's seeds are not the main run's"])

    def test_common_mode_study(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign, vos = self.build(tmp)
            five = [f"{p}_125c_1.08v" for p in ("ff", "fs", "tt", "sf", "ss")]
            offset.build(campaign, ["cm"], five, 500, 30_000, "", "")
            # hotter and lower supply is worse; ff a little worse than the rest
            def spread(proc, supply, temp, k):
                scale = 1 + 0.2 * (temp == 125) + 0.2 * (supply == 1.08) + 0.01 * ("ff" in proc)
                return vos(proc, supply, temp, k) * scale
            for p in offset.CORNERS:
                fake_envelope(campaign, f"main.{p}", spread)
            fake_envelope(campaign, "cm_m050", spread)
            fake_envelope(campaign, "cm_p050", lambda *a: 1.1 * spread(*a))
            # without the mismatch-off control no point is graded, and so no study
            s = offset.reduce(campaign)
            ungraded = s["points"]["main.ff"]["ff_125c_1.08v"]
            self.assertEqual(ungraded["verdict"]["target"], "not graded")
            self.assertEqual(ungraded["verdict_ungated"]["target"], "pass")
            self.assertEqual(ungraded["not_graded_because"], ["mismatch-off control not returned"])
            self.assertEqual(s["cm_study"]["verdict"]["target"], "no verdict")
            self.assertIn("mismatch-off control not returned: 55 point(s)", offset.tables(s))
            fake_envelope(campaign, "ctl_mmoff", lambda *a: 0.0, pair=False)
            s = offset.reduce(campaign)
            study = s["cm_study"]
            self.assertEqual(sorted(study["corners"]), sorted(five))  # four tie, plus ff
            self.assertEqual((study["not_selected"], study["not_run"]), ([], []))
            self.assertEqual(study["verdict"]["target"], "pass")
            shift = s["controls"]["cm"]["cm_p050"]["ff_125c_1.08v"]
            self.assertEqual(shift["paired"], 200)
            self.assertIn("Study verdict: 15 mV **pass**", offset.tables(s))
            # a selected corner that was not run leaves the study without a verdict
            main = {pt: (part, st) for part, pts in s["points"].items()
                    if part.startswith("main.") for pt, st in pts.items()}
            del s["points"]["cm_m050"]["ff_125c_1.08v"]
            again = offset.cm_study(s["parts"], s["points"], main)
            self.assertEqual(again["verdict"]["target"], "no verdict")
            self.assertEqual(again["not_run"], [("cm_m050", "ff_125c_1.08v")])
            # a common-mode part whose job never ran has run no corner at all
            fake_envelope(campaign, "cm_p050", vos, lost={
                ("mos_" + pt[:2] + "_mismatch", 1.08, 125) for pt in five})
            idle = offset.reduce(campaign)["cm_study"]
            self.assertEqual(idle["not_selected"], [])
            self.assertEqual([pt for n, pt in idle["not_run"] if n == "cm_p050"], sorted(idle["corners"]))
            self.assertEqual(idle["verdict"]["target"], "no verdict")

    def test_a_job_that_did_not_run(self):
        """A refused submission and a shard that never ran are reported as not run,
        not as failed simulations, and leave their points without a verdict."""
        with tempfile.TemporaryDirectory() as tmp:
            campaign, vos = self.build(tmp)
            lost = {("mos_tt_mismatch", 1.32, t) for t in (-40, 27, 125)}
            fake_envelope(campaign, "main.tt", vos, lost=lost,
                          drop={("mos_tt_mismatch", 1.08, 27, 3)})
            fake_envelope(campaign, "ctl_mmoff", lambda *a: 0.0, pair=False)
            (campaign / "ctl_series.envelope.json").write_text(json.dumps(
                {"schema_version": 1, "error": {"code": "batch_no_capacity",
                                                "limit": "shared_vcpu_budget", "message": "m"}}))
            s = offset.reduce(campaign)
            self.assertEqual(s["parts_refused"]["ctl_series"]["code"], "batch_no_capacity")
            word = offset._series_word
            half = {"pass": False, "mean_shift_mv": -0.5, "expected_shift_mv": -0.5, "unpaired": 100}
            self.assertEqual(word(half), "not complete, so no pass")
            self.assertEqual(word({**half, "mean_shift_mv": None}), "not complete, so no pass")
            self.assertEqual(word({**half, "mean_shift_mv": -0.4}), "FAIL")
            self.assertEqual(word({**half, "unpaired": 0, "mean_shift_mv": -0.45}), "FAIL")
            self.assertEqual(word({**half, "unpaired": 0, "pass": True}), "pass")
            self.assertNotIn("ctl_series", s["parts"])
            gone = s["points"]["main.tt"]["tt_27c_1.32v"]
            self.assertEqual((gone["not_run"], gone["failed"], gone["usable"]), (200, 0, 0))
            self.assertEqual(gone["unusable_draws"], [])
            self.assertEqual(gone["not_graded_because"], ["no draw returned"])
            self.assertNotIn("tt_27c_1.32v", s["controls"]["mismatch_on"])
            self.assertEqual(len(s["controls"]["mismatch_on"]), 6)
            self.assertEqual(gone["verdict_ungated"]["target"], "no verdict (incomplete)")
            one = s["points"]["main.tt"]["tt_27c_1.08v"]
            self.assertEqual((one["not_run"], one["failed"], one["usable"]), (0, 1, 199))
            text = offset.tables(s)
            self.assertIn("Part `ctl_series` was refused at submission and ran nothing: "
                          "`batch_no_capacity`, limit `shared_vcpu_budget`.", text)
            self.assertIn("Points whose job did not run (3;", text)
            self.assertNotIn("| `tt_27c_1.32v` |", text)
            self.assertIn("| `tt_27c_1.08v` | 200 | 199 | 1 | 0 | 0 | 0 |", text)
            self.assertEqual(text.count("| not_run |"), 0)
            rows = (campaign / "samples.csv").read_text().splitlines()
            self.assertEqual(sum(",not_run," in r for r in rows), 600)

    def test_changed_body_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign, vos = self.build(tmp)
            fake_envelope(campaign, "main.tt", vos)
            body = campaign / "main.tt.body.spice"
            body.write_text(body.read_text() + "* edited after the run\n")
            self.assertFalse(offset.reduce(campaign)["parts"]["main.tt"]["body_is_what_ran"])

    def test_build_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign, _ = self.build(tmp)
            with self.assertRaises(SystemExit):
                offset.build(campaign, ["controls"], [], 500, 30_000, "", "")


class DeckCheckTest(unittest.TestCase):
    """`decks`: what each returned per-draw deck ran with."""

    DECK = ("* klt sim -- generated corner deck, do not edit\n.options seed={seed}\n"
            ".param mc_sample_index=0\n.lib /opt/pdk/ihp-sg13cmos5l/libs.tech/ngspice/models/"
            "cornerMOSlv.lib {section}\n.include /somewhere/else/{body}\n.temp {temp}\n.end\n")

    def test_reads_section_body_temperature_and_seed(self):
        d = offset.read_deck(self.DECK.format(seed=7, section="mos_ff_mismatch",
                                              body="main.ff.body.spice", temp=-40))
        self.assertEqual(d, {"sections": [("cornerMOSlv.lib", "mos_ff_mismatch")],
                             "includes": ["main.ff.body.spice"], "seeds": [7], "temps": [-40.0]})

    def test_counts_a_deck_that_ran_something_else(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign = Path(tmp)
            offset.build(campaign, ["rerun"], ["ff_-40c_1.08v"], 500, 30_000, "t", "")
            fake_envelope(campaign, "rerun_t", lambda *a: 1.2)
            offset.reduce(campaign)
            root = campaign / "artifacts" / "rerun_t"
            wrong = {3: {"section": "mos_ff"}, 4: {"body": "other.body.spice"},
                     5: {"temp": 27}, 6: {"seed": 1}}
            for k in range(8):
                fields = {"seed": 1000 + k, "section": "mos_ff_mismatch",
                          "body": "rerun_t.body.spice", "temp": -40, **wrong.get(k, {})}
                # draws 4 to 7 as a split part returns them: under the job id
                d = (root / "klt-sim-job" if k >= 4 else root) / f"mos_ff_mismatch_1p080V_n40C_mc{k}"
                d.mkdir(parents=True)
                (d / "corner.cir").write_text(self.DECK.format(**fields))
            r = offset.check_decks(campaign)["rerun_t"]
            self.assertEqual((r["decks"], r["all_four"], r["points"]), (8, 4, 1))
            self.assertEqual((r["own_mismatch_section"], r["part_body_included"],
                              r["temperature"], r["seed_as_recorded"]), (7, 7, 7, 7))
            self.assertEqual(sorted(r["bad"]), [f"mos_ff_mismatch_1p080V_n40C_mc{k}"
                                                for k in (3, 4, 5, 6)])
            self.assertEqual(json.loads((campaign / "decks.json").read_text())["rerun_t"], r)
            # a directory the fleet would not have written is reported, not skipped
            odd = root / "mos_ff_mismatch_1p080V_m40C_mc9"
            odd.mkdir()
            (odd / "corner.cir").write_text(self.DECK.format(
                seed=1009, section="mos_ff_mismatch", body="rerun_t.body.spice", temp=-40))
            r = offset.check_decks(campaign)["rerun_t"]
            self.assertEqual((r["decks"], r["all_four"]), (8, 4))
            self.assertIn(odd.name, r["bad"])


if __name__ == "__main__":
    unittest.main()
