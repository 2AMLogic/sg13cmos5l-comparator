#!/usr/bin/env python3
"""Say how a graded array-source campaign stands against the consumer's note.

The consumer answered the open points of R5, R6 and R9 in
``spec/comparator-requirement-interpretation.md`` (sg13cmos5l-sar-adc at
``041685b``, proposed) after DR-0006 was written. This reads a campaign's
``results.json`` and writes a second record beside the first. It regrades
nothing: it reports what the same values give under the note's reading, and
what the campaign did not measure.

    python3 sim/kltsim/array_against_note.py sim/array-source-kickback/campaigns/<id>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kltsim import array_grade as g  # noqa: E402
from kltsim import array_kickback as ak  # noqa: E402

NOTE = ("https://github.com/2AMLogic/sg13cmos5l-sar-adc/blob/"
        "041685ba72e512307b0f416adcf9e4e83426d60f/spec/comparator-requirement-interpretation.md")


def span(values: list[float], unit: str) -> str:
    if not values:
        return "no eligible readings"
    return f"{min(values):.2f} to {max(values):.2f} {unit}"


def r5_summary(points: dict) -> list[str]:
    lines = ["## R5 peak disturbance", "",
             "The window runs from the start of the ramp to the later output crossing "
             "and includes the drop across the series resistor. The note measures from "
             "each pin’s own starting level. DR-0006 uses the programmed level.", "",
             "| Input | Larger peak from own start | Pass | Miss | Withheld |",
             "|---|---|---|---|---|"]
    shifts, changed = [], 0
    for arm, label in ak.R5_ARMS.items():
        peaks = []
        for point in points.values():
            block = point["r5"][arm]
            if (block["unqualified"] or block["verdict"] not in ("pass", "miss")
                    or not all(g.have(block.get(pin, {}), "at_t0_uv", "pos_mv", "neg_mv",
                                      "peak_mv") for pin in "pn")):
                continue
            own = []
            for pin in "pn":
                p = block[pin]
                start = p["at_t0_uv"] / 1e3
                peak = max(abs(p["pos_mv"] - start), abs(p["neg_mv"] - start))
                shifts.append(abs(peak - p["peak_mv"]) * 1e3)
                own.append(peak)
            larger = max(own)
            peaks.append(larger)
            changed += (larger <= ak.LIMIT_R5_MV) != (block["verdict"] == "pass")
        passes = sum(v <= ak.LIMIT_R5_MV for v in peaks)
        lines.append(f"| {label} | {span(peaks, 'mV')} | {passes} | {len(peaks) - passes} | "
                     f"{len(g.grid_keys()) - len(peaks)} |")
    if shifts:
        verdicts = ("The R5 verdicts are unchanged." if not changed
                    else f"The reference changes {changed} R5 verdict{'s' if changed != 1 else ''}.")
        lines += ["", f"Across eligible runs the pin peaks shift by up to "
                  f"{max(shifts):.2f} µV. {verdicts}"]
    return lines


def r6_summary(points: dict) -> list[str]:
    def magnitudes(pair: str) -> dict[str, float]:
        blocks = {k: p["r6"][pair] for k, p in points.items()}
        return {k: abs(b["diff_uv"]) for k, b in blocks.items()
                if not b["unqualified"] and g.have(b, "diff_uv", "diff_t0_uv",
                                                   "with_v", "without_v")}

    small, big = magnitudes("s"), magnitudes("b")
    over = sorted(k for k, v in small.items() if v > ak.LIMIT_R8_UV[g.split_key(k)[3]])
    both = small.keys() & big.keys()
    n = len(g.grid_keys())
    return ["## R6 residue at the next decision", "",
            "Only the positive next trial after a negative decision was run. The note "
            "asks for both signs. The reading is at 2.0 ns after the 50 % crossing. "
            "The departure on the arm with the preceding strobe is reported at `t0`.",
            "",
            f"- The note uses only the 0.1 mV pair in R8 (`r6.s.diff_uv`). "
            f"{len(small)}/{n} pairs qualify ({span(list(small.values()), 'µV')}). "
            f"This term alone exceeds the R8 limit at {len(over)} points"
            + (" (" + ", ".join(f"`{k}`" for k in over) + ")" if over else "") + ".",
            f"- At 100 mV (`r6.b.diff_uv`), {len(big)}/{n} pairs qualify "
            f"({span(list(big.values()), 'µV')}). This magnitude is larger "
            f"at {sum(big[k] > small[k] for k in both)} of {len(both)} comparable points. "
            "DR-0006 proposed using the larger magnitude."]


def r9_summary(points: dict) -> list[str]:
    # The first campaign's results predate the settling check. Even a stored
    # pass cannot establish settled capacitance without those measurements.
    rows = {k: p["r9"] for k, p in points.items()}
    eligible = {k: b for k, b in rows.items()
                if not b["unqualified"] and b["verdict"] in ("pass", "miss")
                and g.have(b, "settling_ff", "graded_ff", "drift_bound_ff")
                and all(g.have(b.get(pin, {}), "antiphase_ff", "common_ff") for pin in "pn")}
    middle = [k for k in g.grid_keys() if g.split_key(k)[4] == 0.6]
    verdicts = [eligible[k]["verdict"] for k in middle if k in eligible]
    lines = ["## R9 input capacitance", "",
             "The clock is low after three strobes. Both motions use the measured pin span. "
             "Only qualified results with settling evidence enter these ranges.", "",
             "| Common mode | Eligible whole sweeps | Larger pin, antiphase | Larger pin, common |",
             "|---|---|---|---|"]
    for vcm in ak.COMMON_MODES:
        sweeps = [b for k, b in eligible.items() if g.split_key(k)[4] == vcm]
        ranges = [span([max(b[pin][move] for pin in "pn") for b in sweeps], "fF")
                  for move in ("antiphase_ff", "common_ff")]
        lines.append(f"| {vcm:.3f} V | {len(sweeps)} | {ranges[0]} | {ranges[1]} |")
    return lines + ["",
                    f"At 0.600 V the note covers the whole sweep. Of {len(middle)} points, "
                    f"{verdicts.count('pass')} pass, {verdicts.count('miss')} miss and "
                    f"{len(middle) - len(verdicts)} have no verdict.",
                    "",
                    "At 0.500 and 0.700 V the note grades only the inner half of the "
                    "same-direction sweep. That half was not measured separately, so "
                    "neither common mode has an R9 verdict under the note."]


def render(result: dict) -> str:
    points = result["points"]
    cid = result["campaign"]
    return "\n".join([
        f"# Campaign `{cid}` against the consumer's bench note",
        "",
        "GENERATED by `sim/kltsim/array_against_note.py`. This adds to "
        f"[the campaign record]({cid}.md) using its per-point results.",
        "",
        f"The [consumer’s proposed note]({NOTE}) agrees on full overdrive "
        "(`min(a·VDD, 2c, 2(VDD − c))`, `a` = 0.851827). It also asks for history "
        "at the first DAC step where a row misses. This campaign lacks that history.",
        "",
        *r5_summary(points), "", *r6_summary(points), "", *r9_summary(points), "",
    ])


def main(argv: list[str]) -> int:
    campaign = Path(argv[1])
    result = json.loads((campaign / "results.json").read_text())
    out = ak.EXPERIMENT / "records" / f"{campaign.name}-consumer-note.md"
    if out.exists():
        raise SystemExit(f"{out} exists; records are append-only")
    out.write_text(render(result))
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
