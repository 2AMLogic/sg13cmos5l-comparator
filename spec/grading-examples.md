# Comparator grading examples

These synthetic cases exercise the measurement rules in the
[target specification](target-spec.md). Run them from the repository root
with `python3 -m doctest spec/grading-examples.md`.

## Offset below staircase resolution (row 4)

At a 3 mV step, 199 draws in one bin and one in the next give a positive raw
spread in mV and a negative corrected variance in mV².

    >>> from statistics import NormalDist, stdev
    >>> step_mv = 3
    >>> raw_mv = stdev([0] * 199 + [step_mv])
    >>> round(raw_mv, 3), round(raw_mv**2 - step_mv**2 / 12, 3)
    (0.212, -0.705)

The next measurement uses a 1.5 mV step over the same span for all 200 draws.
The coarse measurement has no offset verdict. For the mismatch-off control,
200 identical offsets give the required raw spread even at a nonzero step.

    >>> stdev([3] * 200)
    0.0

## Quiet latch (row 5)

For zero offset and 0.2 mV Gaussian noise, the probability that all 400
decisions at +1 mV favor the positive input is close to one.

    >>> normal = NormalDist()
    >>> round(normal.cdf(1 / 0.2)**400, 4)
    0.9999

Suppose the −1 and +1 mV rungs give 0 and 400 positive decisions. A pilot
locates two closer voltages. Fresh trials at −0.20 and +0.20 mV give 64 and
336 positive decisions out of 400 each. With the controls passing at those
voltages, this point meets the stretch noise limit.

    >>> z_lo, z_hi = normal.inv_cdf(64 / 400), normal.inv_cdf(336 / 400)
    >>> round((0.20 - (-0.20)) / (z_hi - z_lo), 3)
    0.201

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
