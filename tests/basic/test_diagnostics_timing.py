#!/usr/bin/env python
"""
This file is part of OpenSesame.

OpenSesame is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

OpenSesame is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with OpenSesame.  If not, see <http://www.gnu.org/licenses/>.
"""
import math
import random
import unittest

from libopensesame.diagnostics.timing import (
    DROPPED_FACTOR,
    NON_BLOCKING_MAX_SHOW_RATIO,
    FlipClass,
    analyze_flip_timing,
    classify,
    frame_intervals,
    show_durations,
    verdict,
)


def synthetic(n_frames, refresh_hz, show_ms, dropped=(), noise_ms=0.0,
              seed=1):
    """Builds (t_before, t_after) for a synthetic flip sequence.

    Parameters
    ----------
    n_frames : int
        The number of frames.
    refresh_hz : float
        The refresh rate, which determines the frame interval.
    show_ms : float
        How long each show() blocks, in milliseconds.
    dropped : iterable of int
        Frame indices whose interval is doubled (one missed retrace).
    noise_ms : float
        The standard deviation of Gaussian jitter on the intervals.
    seed : int
        The seed for the jitter.

    Returns
    -------
    tuple of list
        (t_before, t_after) in nanoseconds.
    """
    rng = random.Random(seed)
    interval = 1e9 / refresh_hz
    dropped = set(dropped)
    # With a blocking flip, show() returns at (or just after) the vertical
    # retrace, and the next show() is called one refresh period later. So the
    # interval between consecutive t_after values is the refresh period, and
    # the show() call occupies the last show_ms of it.
    t_before, t_after = [], []
    t = 0.0
    for i in range(n_frames):
        t_before.append(t)
        t += show_ms * 1e6
        t_after.append(t)
        step = interval * (2 if i in dropped else 1)
        if noise_ms:
            step += rng.gauss(0, noise_ms) * 1e6
        # The next show() starts just in time for the next retrace
        t += step - show_ms * 1e6
    return t_before, t_after


class CheckFlipTiming(unittest.TestCase):

    """
    desc:
        Checks the pure timing analysis with synthetic timestamps.
    """

    def test_blocking_60hz(self):
        """A perfect blocking flip at 60 Hz is BLOCKING with a 60 Hz rate."""
        tb, ta = synthetic(600, refresh_hz=60, show_ms=12)
        stats = analyze_flip_timing(tb, ta)
        self.assertEqual(stats['flip'], FlipClass.BLOCKING.value)
        self.assertAlmostEqual(stats['refresh_hz'], 60, places=6)
        self.assertAlmostEqual(stats['median_interval_ms'], 1000 / 60, places=6)
        self.assertAlmostEqual(stats['fraction_regular'], 1.0)
        self.assertAlmostEqual(stats['fraction_dropped'], 0.0)
        self.assertAlmostEqual(stats['show_ratio'], 12 / (1000 / 60), places=6)
        self.assertEqual(stats['n_frames'], 600)
        self.assertEqual(stats['n_intervals'], 599)
        self.assertEqual(len(stats['worst_intervals_ms']), 5)

    def test_blocking_144hz_with_drops(self):
        """A 144 Hz flip with a few dropped frames is still BLOCKING, and
        the drops are counted."""
        dropped = range(100, 700, 100)
        tb, ta = synthetic(1000, refresh_hz=144, show_ms=4, dropped=dropped)
        stats = analyze_flip_timing(tb, ta)
        self.assertEqual(stats['flip'], FlipClass.BLOCKING.value)
        self.assertAlmostEqual(stats['refresh_hz'], 144, places=5)
        self.assertAlmostEqual(stats['fraction_regular'], 1 - 6 / 999, places=6)
        self.assertAlmostEqual(stats['fraction_dropped'], 6 / 999, places=6)
        # Every doubled interval is among the worst
        self.assertTrue(all(x >= 2 * 1000 / 144 - 1e-6
                            for x in stats['worst_intervals_ms']))

    def test_non_blocking(self):
        """A show() that returns almost immediately and is not paced by the
        display runs far faster than any refresh rate and is NON_BLOCKING."""
        # 5 kHz, with show() taking a tenth of the period
        tb, ta = synthetic(600, refresh_hz=5000, show_ms=0.02)
        stats = analyze_flip_timing(tb, ta)
        self.assertEqual(stats['flip'], FlipClass.NON_BLOCKING.value)
        self.assertAlmostEqual(stats['refresh_hz'], 5000, places=4)
        self.assertLess(stats['show_ratio'],
                        NON_BLOCKING_MAX_SHOW_RATIO)
        self.assertAlmostEqual(stats['median_show_ms'], 0.02)

    def test_show_ratio_boundary(self):
        """The non-blocking threshold is exclusive: a show() that takes a
        fifth of the period or more is not classified as non-blocking,
        however regular the frames."""
        period = 0.2  # ms, i.e. 5 kHz
        self.assertEqual(classify(period, 1.0, 0.19), FlipClass.NON_BLOCKING)
        self.assertEqual(classify(period, 1.0, 0.2), FlipClass.INCONCLUSIVE)
        # ... and the blocking threshold is inclusive
        self.assertEqual(classify(16.7, 0.9, 0.5), FlipClass.BLOCKING)
        self.assertEqual(classify(16.7, 0.899, 0.5), FlipClass.INCONCLUSIVE)

    def test_noisy(self):
        """A flip that blocks but with very noisy intervals is
        INCONCLUSIVE, because too few intervals are regular."""
        tb, ta = synthetic(600, refresh_hz=60, show_ms=12, noise_ms=5)
        stats = analyze_flip_timing(tb, ta)
        self.assertEqual(stats['flip'], FlipClass.INCONCLUSIVE.value)
        self.assertLess(stats['fraction_regular'], 0.9)

    def test_exclusion(self):
        """Intervals after a keyboard poll can be excluded."""
        # Make the excluded intervals stand out by marking them as dropped
        tb, ta = synthetic(100, refresh_hz=60, show_ms=12, dropped=[10, 20])
        all_intervals = frame_intervals(ta)
        some = frame_intervals(ta, exclude_after=[10, 20])
        self.assertEqual(len(all_intervals) - len(some), 2)
        self.assertEqual(len(some), 97)
        self.assertNotIn(all_intervals[10], some)
        self.assertNotIn(all_intervals[20], some)
        stats_all = analyze_flip_timing(tb, ta)
        stats_some = analyze_flip_timing(tb, ta, exclude_after=[10, 20])
        self.assertEqual(stats_all['n_intervals'] - stats_some['n_intervals'], 2)

    def test_degenerate_input(self):
        """Fewer than two frames gives no numbers and INCONCLUSIVE."""
        for tb, ta in [([], []), ([1e9], [2e9])]:
            stats = analyze_flip_timing(tb, ta)
            self.assertEqual(stats['flip'], FlipClass.INCONCLUSIVE.value)
            self.assertTrue(math.isnan(stats['refresh_hz']))
            self.assertEqual(stats['worst_intervals_ms'], [])

    def test_refresh_mismatch(self):
        """A measured rate that differs from the reported one is flagged."""
        tb, ta = synthetic(600, refresh_hz=60, show_ms=12)
        self.assertTrue(
            analyze_flip_timing(tb, ta, reported_refresh_hz=144)[
                'refresh_mismatch'])
        # 59.94 vs 60 is within tolerance
        self.assertFalse(
            analyze_flip_timing(tb, ta, reported_refresh_hz=59.94)[
                'refresh_mismatch'])

    def test_unit_conversions(self):
        """frame_intervals() returns milliseconds from nanoseconds and
        show_durations() measures the blocking time of each show()."""
        self.assertEqual(frame_intervals([0, 16_666_667, 33_333_334]),
                         [16.666667, 16.666667])
        self.assertEqual(show_durations([0, 10_000_000], [5_000_000, 10_000_000]),
                         [5.0, 0.0])
        # Mismatched lengths are truncated to the shortest
        self.assertEqual(show_durations([0, 0, 0], [1_000_000]), [1.0])

    def test_classify_thresholds(self):
        """The classification follows the documented thresholds."""
        self.assertEqual(classify(16.7, 0.95, 0.6), FlipClass.BLOCKING)
        # Show blocks, but intervals are irregular
        self.assertEqual(classify(16.7, 0.5, 0.6), FlipClass.INCONCLUSIVE)
        # Intervals regular, but show does not block enough to be blocking
        # and not fast enough to be non-blocking
        self.assertEqual(classify(16.7, 0.95, 0.3), FlipClass.INCONCLUSIVE)
        self.assertEqual(classify(0.2, 0.95, 0.1), FlipClass.NON_BLOCKING)
        self.assertEqual(classify(0, 0, 0), FlipClass.INCONCLUSIVE)

    def test_dropped_factor(self):
        """An interval counts as dropped from DROPPED_FACTOR times the
        median, and as irregular from REGULAR_TOLERANCE away from it."""
        tb, ta = synthetic(200, refresh_hz=100, show_ms=5, dropped=[50])
        stats = analyze_flip_timing(tb, ta)
        self.assertAlmostEqual(stats['fraction_dropped'], 1 / 199, places=6)
        self.assertAlmostEqual(stats['fraction_regular'], 198 / 199, places=6)
        self.assertGreaterEqual(DROPPED_FACTOR, 1.5)


class CheckVerdict(unittest.TestCase):

    """
    desc:
        Checks the verdict matrix (plan section 5.5).
    """

    def test_matrix(self):
        B, N, I = (FlipClass.BLOCKING, FlipClass.NON_BLOCKING,
                   FlipClass.INCONCLUSIVE)
        self.assertEqual(verdict(B, 1)[0], 'ok')
        self.assertEqual(verdict(B, 2)[0], 'warning')
        self.assertEqual(verdict(B, 3)[0], 'warning')
        self.assertEqual(verdict(N, 2)[0], 'error')
        self.assertEqual(verdict(N, 1)[0], 'warning')
        self.assertEqual(verdict(I, 1)[0], 'warning')
        self.assertEqual(verdict(I, None)[0], 'warning')
        # "Nothing useful" is an error regardless of the flip class
        for flip in (B, N, I):
            self.assertEqual(verdict(flip, 4)[0], 'error')

    def test_text_is_hedged(self):
        """The verdict never claims to prove synchronization."""
        for flip in FlipClass:
            for answer in (None, 1, 2, 3):
                text = verdict(flip, answer)[1]
                self.assertNotIn('is synchronized', text.replace(
                    'appears to be synchronized', ''))


if __name__ == '__main__':
    unittest.main()
