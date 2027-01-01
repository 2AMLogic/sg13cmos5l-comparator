# Comparator grading examples

These synthetic cases exercise the measurement rules in the
[target specification](target-spec.md). Run them from the repository root
with `python3 -m doctest spec/grading-examples.md`.

## Offset below staircase resolution (row 4)

At a 3 mV step, offsets packed around one staircase threshold fall half in each
adjacent bin, with midpoints at −1.5 and +1.5 mV. Subtracting step²/12 would
report about 1.23 mV of spread, although every offset could be the same. The
interval bounds keep both readings possible: the point passes 15 mV, is not
resolved against 8 mV, and needs a finer step for the stretch.

    >>> from math import sqrt
    >>> from statistics import NormalDist, mean, stdev
    >>> def bounds_mv(midpoints, step):
    ...     h, n = step / 2, len(midpoints)
    ...     m, s, e = abs(mean(midpoints)), stdev(midpoints), h * sqrt(n / (n - 1))
    ...     return max(0.0, m - h) + 3 * max(0.0, s - e), m + h + 3 * (s + e)
    >>> split = [-1.5] * 100 + [1.5] * 100
    >>> round(sqrt(stdev(split)**2 - 3**2 / 12), 2)
    1.23
    >>> [round(v, 2) for v in bounds_mv(split, 3)]
    [0.0, 10.52]

For the mismatch-off control, 200 identical midpoints give zero raw spread.

    >>> stdev([1.5] * 200)
    0.0

## Quiet latch (row 5)

For zero offset and 0.2 mV Gaussian noise, the probability that all 400
decisions at +1 mV favor the positive input is close to one.

    >>> normal = NormalDist()
    >>> round(normal.cdf(1 / 0.2)**400, 4)
    0.9999

Suppose the −1 and +1 mV rungs give 0 and 400 positive decisions. A pilot
locates two closer voltages. Fresh trials at −0.20 and +0.20 mV give 64 and
336 positive decisions out of 400 each. With every source included and the
controls passing at those voltages, this point meets the stretch noise limit.

    >>> z_lo, z_hi = normal.inv_cdf(64 / 400), normal.inv_cdf(336 / 400)
    >>> round((0.20 - (-0.20)) / (z_hi - z_lo), 3)
    0.201

Take 0.90 mV rms of included noise and an upper bound of 0.30 mV rms for
omitted noise. If the two are shown to be uncorrelated, the upper bound on
the total is 0.949 mV and the point passes the 1.0 mV target.

    >>> def total_mv(a, b, rho):
    ...     return sqrt(a*a + b*b + 2*rho*a*b)
    >>> def noise_verdict(lower, upper, limit):
    ...     if upper <= limit:
    ...         return "pass"
    ...     if lower > limit:
    ...         return "miss"
    ...     return "no verdict"
    >>> included, omitted_max, limit = 0.90, 0.30, 1.0
    >>> upper = total_mv(included, omitted_max, 0)
    >>> round(upper, 3), noise_verdict(included, upper, limit)
    (0.949, 'pass')

If the omitted rms is known to be exactly 0.30 mV and the correlation is
known to be +0.5, the total is 1.082 mV and the point misses the target.

    >>> total = total_mv(included, 0.30, 0.5)
    >>> round(total, 3), noise_verdict(total, total, limit)
    (1.082, 'miss')

If 0.30 mV is only an upper bound, then even at correlation +0.5 the actual
omitted rms could be 0.10 mV, giving a passing 0.954 mV. Both outcomes fit the
upper bound. The conservative interval from 0.6 to 1.2 mV gives no verdict
for this point and also applies when the correlation is unknown.

    >>> total = total_mv(included, 0.10, 0.5)
    >>> round(total, 3), noise_verdict(total, total, limit)
    (0.954, 'pass')
    >>> lower = max(0.0, included - omitted_max)
    >>> upper = included + omitted_max
    >>> round(lower, 1), round(upper, 1), noise_verdict(lower, upper, limit)
    (0.6, 1.2, 'no verdict')
    >>> noise_verdict(0.8, limit, limit), noise_verdict(limit, 1.1, limit)
    ('pass', 'no verdict')

Each source is counted once. An input pair giving 0.8 mV at the pin source
passes; adding an independent copy of it at the transistors would report a miss.

    >>> round(total_mv(0.8, 0.8, 0), 2)
    1.13

## Direction change between timing rungs (row 8)

For delays in ns, each pair below follows one direction from 1 mV to 0.1 mV.
The graded τ is 347 ps, a failure. Pairing the slowest delays at the two rungs
would give 87 ps.

    >>> from math import exp, log
    >>> rise_ns, fall_ns = (0.8, 1.6), (1.4, 1.5)
    >>> def tau_ps(at_1_mv, at_0p1_mv):
    ...     return 1000 * (at_0p1_mv - at_1_mv) / log(10)
    >>> round(tau_ps(*rise_ns)), round(tau_ps(*fall_ns))
    (347, 43)
    >>> round(tau_ps(max(rise_ns[0], fall_ns[0]), max(rise_ns[1], fall_ns[1])))
    87

## Charge with a restoring source (row 9)

Drive the DUT side of the probe with the 30 µA, 1 ns calibration pulse.
For the 1 kΩ and 100 fF load, the RC time constant is 0.1 ns. The resistor
current during the pulse is `I·(1 − exp(−t/RC))`. Integrating it and adding
the charge still on the capacitor gives the expected pin reading in fC
(1 µA × 1 ns = 1 fC).

    >>> pulse_ua, width_ns, rc_ns = 30, 1, 0.1
    >>> fraction = 1 - exp(-width_ns / rc_ns)
    >>> cap_fc = 100 * (0.030 * fraction)  # 100 fF times node excursion in V
    >>> resistor_fc = pulse_ua * (width_ns - rc_ns * fraction)
    >>> round(cap_fc, 2), round(resistor_fc, 2), round(cap_fc + resistor_fc, 2)
    (3.0, 27.0, 30.0)

## Residue at the next strobe (row 10)

Take the differential input voltages below in µV. The displacements at 25 ns
would give a passing 70 µV. At the specified endpoint just before the next
edge, the two signed displacements differ by 120 µV and the point fails.

    >>> def residue_uv(vdiff_at_1mv, vdiff_at_100mv):
    ...     return abs((vdiff_at_100mv - 100_000) - (vdiff_at_1mv - 1_000))
    >>> # Pre-strobe baselines of 1,000 and 100,000 µV in this fixture
    >>> residue_uv(980, 100_050), residue_uv(980, 100_100)
    (70, 120)

## Qualification of kickback points (rows 9 and 10)

Output levels are fractions of supply at `t0 − 1 ns`, `t0` and just before the
next edge. The crossing is the rising 50 % crossing in ns after `t0`, or `None`.

    >>> def fresh(before, at_t0, crossing, end):
    ...     return (before <= 0.1 and at_t0 <= 0.1 and crossing is not None
    ...             and 0 < crossing <= 15 and end >= 0.9)
    >>> fresh(0.0, 0.0, 1.08, 1.0)
    True

A stale output is high before the strobe and at the end, and never crosses. A
small charge or residue from that run gets no verdict.

    >>> fresh(1.0, 1.0, None, 1.0)
    False

Row 10 also checks the pin differentials at `t0`, here in mV. The collapsed
stimulus below has correct-looking final outputs but does not qualify, even
with a 7 µV residue.

    >>> def applied(small_mv, big_mv):
    ...     return abs(small_mv - 1) <= 0.02 and abs(big_mv - 100) <= 2
    >>> applied(0.5809, 58.09), applied(1.000, 100.0)
    (False, True)
    >>> def row10(residue, pins_mv, branches, released):
    ...     if not (released and applied(*pins_mv) and all(fresh(*b) for b in branches)):
    ...         return "no verdict"
    ...     return "pass" if residue <= 100 else "miss"
    >>> good, stale = (0.0, 0.0, 1.1, 1.0), (1.0, 1.0, None, 1.0)
    >>> row10(7, (0.5809, 58.09), [good, good], True)
    'no verdict'
    >>> row10(7, (1.0, 100.0), [good, stale], True)
    'no verdict'
    >>> row10(10, (1.0, 100.0), [good, good], False)
    'no verdict'
    >>> row10(10, (1.0, 100.0), [good, good], True)
    'pass'

## Pin limits of the SAR ADC profile (R1, R2, R5 and R8)

The consumer refers its allocations at the converter input to the comparator
pins with `k = (C_s + C_in) / (a·C_top)` and rounds down. Its stated inputs
give the profile's limits for the 10.15 pF and the 12 pF source.

    >>> from math import floor
    >>> c_top, a, c_in = 10.15312, 0.851827, 0.1
    >>> k = [(c_s + c_in) / (a * c_top) for c_s in (c_top, 12.0)]
    >>> [round(v, 4) for v in k]
    [1.1855, 1.3991]
    >>> [floor(0.500 / v * 100) / 100 for v in k]
    [0.42, 0.35]
    >>> [floor(15.0 / v * 10) / 10 for v in k]
    [12.6, 10.7]
    >>> [floor(100 / v / 10) * 10 for v in k]
    [80, 70]

Those are R1 in mV rms, R2 in mV and R8 in µV. The consumer sizes R5 from
row 9's 25 fC on its 10.15 pF array, in mV, and rounds down to 2.4 mV.

    >>> round(25 / 10.15, 2)
    2.46

## Pin level after a source step (R3, R4, R6 and R7)

The pins of the profile's source have no DC path, so a step at the ideal source
divides between C_s and the input capacitance. Take R9's limit of 0.1 pF and
an example overdrive of 100 mV. A step meant to take the differential from
−100 mV to +0.1 mV leaves it negative at both source sizes, in mV.

    >>> def after_step(start, target, c_s, c_in=0.1):
    ...     return start + (target - start) * c_s / (c_s + c_in)
    >>> [round(after_step(-100, 0.1, c_s), 2) for c_s in (10.15, 12.0)]
    [-0.88, -0.73]

## Time constant from a fit (R4)

R4 fits delay against ln(overdrive) from 0.01 to 1 mV. Row 8 uses 0.1 and 1 mV
only. When the delays curve, the two differ. With delays of 1.90, 1.55 and
1.30 ns at 0.01, 0.1 and 1 mV, row 8 reads 109 ps and R4 reads 130 ps.

    >>> from math import log
    >>> from statistics import mean
    >>> def tau_ps(mv, ns):
    ...     x = [log(v) for v in mv]
    ...     mx, my = mean(x), mean(ns)
    ...     slope = sum((p - mx) * (q - my) for p, q in zip(x, ns)) / sum((p - mx)**2 for p in x)
    ...     return round(-slope * 1000)
    >>> tau_ps([0.1, 1.0], [1.55, 1.30])
    109
    >>> tau_ps([0.01, 0.1, 1.0], [1.90, 1.55, 1.30])
    130

The fitted slope does not give the delay of one decade. Here it predicts
0.30 ns from 0.1 to 0.01 mV, and the decision takes 0.35 ns longer.

    >>> round(0.130 * log(10), 2), round(1.90 - 1.55, 2)
    (0.3, 0.35)

## Pin check beside a residue (R6)

Both runs program a 1 mV next input. The preceding strobe leaves 70 µV on the
pins of the second run. Applying the ±2 % check to that run would drop the
point because of the error it is there to measure. The check applies to the
run without the preceding strobe.

    >>> def within_2_percent(pin_mv, programmed_mv):
    ...     return abs(pin_mv - programmed_mv) <= 0.02 * abs(programmed_mv)
    >>> without_strobe, with_strobe = 1.00, 1.07
    >>> within_2_percent(without_strobe, 1.0), within_2_percent(with_strobe, 1.0)
    (True, False)

## Threshold change from two brackets (R7)

Each bracket holds the highest level that decides low and the lowest that
decides high, in µV. Two equal 10 µV brackets do not show a zero change. They
show a change of at most 10 µV.

    >>> def change(reference, after):
    ...     (a, b), (c, d) = reference, after
    ...     return max(0, c - b, a - d), max(d - a, b - c)
    >>> change((0, 10), (0, 10)), change((0, 10), (20, 30)), change((0, 10), (-30, -20))
    ((0, 10), (10, 30), (20, 40))

## Residual sum under two readings (R8)

Each tuple holds |R6|, |R7| and the common-mode term at one grid point, in µV.
The largest sum at any one point is 70 µV. The three grid-worst terms come
from different points and add to 135 µV.

    >>> points = [(40, 10, 20), (10, 45, 10), (15, 5, 50)]
    >>> per_point = max(sum(p) for p in points)
    >>> grid_worst = sum(max(p[i] for p in points) for i in range(3))
    >>> per_point, grid_worst
    (70, 135)

Until a record settles which reading the requirement means, the row passes
only under the stricter one and misses only under the looser one.

    >>> def r8(per_point, grid_worst, limit):
    ...     if grid_worst <= limit:
    ...         return "pass"
    ...     return "miss" if per_point > limit else "no verdict"
    >>> r8(per_point, grid_worst, 80), r8(per_point, grid_worst, 70)
    ('no verdict', 'no verdict')
    >>> r8(60, 75, 80), r8(85, 135, 80)
    ('pass', 'miss')

The bracketed terms enter the largest per-point sum with L and the sum of
grid-worst terms with U. Take a grid of one point with |R6| = 45 µV, where the
two readings agree. Brackets of 10 µV leave the 80 µV limit open, and brackets
of 2 µV settle it.

    >>> def sums(r6, *changes):
    ...     return r6 + sum(low for low, _ in changes), r6 + sum(up for _, up in changes)
    >>> coarse = sums(45, change((0, 10), (20, 30)), change((0, 10), (0, 10)))
    >>> fine = sums(45, change((4, 6), (24, 26)), change((4, 6), (4, 6)))
    >>> coarse, r8(*coarse, 80)
    ((55, 85), 'no verdict')
    >>> fine, r8(*fine, 80)
    ((63, 69), 'pass')
