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

Pure functions for analyzing display flip timing.

The display harness measures, for every frame, the time immediately before
and immediately after `canvas.show()`. From these timestamps this module
computes interval statistics and classifies how the backend appears to flip.

Everything here is a pure function of its input, so it is unit tested with
synthetic timestamps (`tests/basic/test_diagnostics_timing.py`) and can be
reused on saved measurements.

Vocabulary
----------
frame interval
    The time between two consecutive `show()` calls returning, that is
    `t_after[i + 1] - t_after[i]`. With a blocking flip this is the refresh
    period (16.7 ms at 60 Hz).
show duration
    The time a single `show()` call blocks, `t_after[i] - t_before[i]`.
"""

from __future__ import annotations

import enum
import statistics
from collections.abc import Sequence

# --- Classification thresholds ------------------------------------------- #
#
# These are starting points. They must be tuned with real measurements on
# Linux (X11 and Wayland), Windows and macOS before a release; see the plan,
# section 5.3. Until then they are deliberately generous, so that a healthy
# system is classified BLOCKING and nothing healthy is flagged.

#: A flip is BLOCKING only if `show()` blocks for at least this fraction of a
#: typical frame interval. 0.5 means: at least half of the refresh period.
BLOCKING_MIN_SHOW_RATIO = 0.5

#: A flip is BLOCKING only if at least this fraction of the frame intervals
#: lies within `REGULAR_TOLERANCE` of the median interval. 0.9 allows one
#: dropped frame in ten.
BLOCKING_MIN_FRACTION_REGULAR = 0.9

#: A flip is NON_BLOCKING if `show()` returns in less than this fraction of a
#: frame interval. 0.2 means: in less than a fifth of the refresh period.
NON_BLOCKING_MAX_SHOW_RATIO = 0.2

#: An interval is regular if it is within this fraction of the median.
REGULAR_TOLERANCE = 0.10

#: An interval is dropped (a missed vertical retrace) if it is at least this
#: many times the median interval.
DROPPED_FACTOR = 1.5

#: How many of the largest intervals are reported individually.
N_WORST_INTERVALS = 5


class FlipClass(str, enum.Enum):
    """How the backend's `show()` appears to behave."""

    BLOCKING = 'BLOCKING'
    NON_BLOCKING = 'NON_BLOCKING'
    INCONCLUSIVE = 'INCONCLUSIVE'


def _median(values: Sequence[float]) -> float:
    return float(statistics.median(values)) if values else float('nan')


def frame_intervals(
    t_after: Sequence[float], exclude_after: Sequence[int] = ()
) -> list[float]:
    """The interval between consecutive `show()` calls.

    Parameters
    ----------
    t_after : sequence of float
        Timestamps taken immediately after each `show()`, in nanoseconds.
    exclude_after : sequence of int, optional
        Indices `i` for which the interval `[i, i + 1]` must be left out.
        The display harness uses this for the interval that follows a
        keyboard poll, which is slower than a plain frame.

    Returns
    -------
    list of float
        Intervals in milliseconds: `t_after[i + 1] - t_after[i]` for every
        `i` except those in `exclude_after` and the last index.
    """
    skip = set(exclude_after)
    return [
        (t_after[i + 1] - t_after[i]) / 1e6
        for i in range(len(t_after) - 1)
        if i not in skip
    ]


def show_durations(t_before: Sequence[float], t_after: Sequence[float]) -> list[float]:
    """How long each `show()` call blocked.

    Parameters
    ----------
    t_before : sequence of float
        Timestamps taken immediately before each `show()`, in nanoseconds.
    t_after : sequence of float
        Timestamps taken immediately after each `show()`, in nanoseconds.

    Returns
    -------
    list of float
        Durations in milliseconds.
    """
    n = min(len(t_before), len(t_after))
    return [(t_after[i] - t_before[i]) / 1e6 for i in range(n)]


def classify(
    median_interval_ms: float, fraction_regular: float, show_ratio: float
) -> FlipClass:
    """Classifies a flip from its summary numbers.

    Parameters
    ----------
    median_interval_ms : float
        The median interval between frames, in milliseconds.
    fraction_regular : float
        The fraction of intervals within `REGULAR_TOLERANCE` of the median.
    show_ratio : float
        The median `show()` duration divided by the median interval.

    Returns
    -------
    FlipClass
    """
    # Fewer than two intervals means no pacing information at all.
    if not median_interval_ms > 0:
        return FlipClass.INCONCLUSIVE
    if (
        show_ratio >= BLOCKING_MIN_SHOW_RATIO
        and fraction_regular >= BLOCKING_MIN_FRACTION_REGULAR
    ):
        return FlipClass.BLOCKING
    if show_ratio < NON_BLOCKING_MAX_SHOW_RATIO:
        return FlipClass.NON_BLOCKING
    return FlipClass.INCONCLUSIVE


def analyze_flip_timing(
    t_before: Sequence[float],
    t_after: Sequence[float],
    exclude_after: Sequence[int] = (),
    reported_refresh_hz: float | None = None,
) -> dict:
    """Computes the timing statistics and the flip classification.

    Parameters
    ----------
    t_before : sequence of float
        `time.perf_counter_ns()` immediately before each `show()`.
    t_after : sequence of float
        `time.perf_counter_ns()` immediately after each `show()`.
    exclude_after : sequence of int, optional
        Frame indices whose following interval is excluded from the
        statistics (see `frame_intervals`).
    reported_refresh_hz : float, optional
        The refresh rate that the backend reports, if it reports one. Used
        only to compare with the measured rate.

    Returns
    -------
    dict
        A JSON-able dict with the keys described in the plan, section 5.3:
        `n_frames`, `median_interval_ms`, `refresh_hz`,
        `fraction_regular`, `fraction_dropped`, `show_ratio`,
        `median_show_ms`, `worst_intervals_ms`, `flip`, and
        `refresh_hz_reported` and `refresh_mismatch` when a reported rate
        was given.
    """
    intervals = frame_intervals(t_after, exclude_after)
    durations = show_durations(t_before, t_after)
    n_frames = min(len(t_before), len(t_after))

    median_interval = _median(intervals)
    median_show = _median(durations)

    if intervals and median_interval > 0:
        lo = median_interval * (1 - REGULAR_TOLERANCE)
        hi = median_interval * (1 + REGULAR_TOLERANCE)
        n_regular = sum(1 for x in intervals if lo <= x <= hi)
        n_dropped = sum(1 for x in intervals if x >= DROPPED_FACTOR * median_interval)
        fraction_regular = n_regular / len(intervals)
        fraction_dropped = n_dropped / len(intervals)
        refresh_hz = 1000.0 / median_interval
        show_ratio = median_show / median_interval if median_show >= 0 else float('nan')
        worst = sorted(intervals, reverse=True)[:N_WORST_INTERVALS]
    else:
        fraction_regular = fraction_dropped = 0.0
        refresh_hz = float('nan')
        show_ratio = float('nan')
        worst = []

    flip = classify(median_interval, fraction_regular, show_ratio)

    out = {
        'n_frames': n_frames,
        'n_intervals': len(intervals),
        'median_interval_ms': median_interval,
        'refresh_hz': refresh_hz,
        'fraction_regular': fraction_regular,
        'fraction_dropped': fraction_dropped,
        'median_show_ms': median_show,
        'show_ratio': show_ratio,
        'worst_intervals_ms': worst,
        'flip': flip.value,
    }
    if reported_refresh_hz:
        out['refresh_hz_reported'] = float(reported_refresh_hz)
        # A 10% tolerance absorbs rounding (59.94 Hz is reported as 60).
        out['refresh_mismatch'] = not (
            0.9 * reported_refresh_hz <= refresh_hz <= 1.1 * reported_refresh_hz
        )
    return out


def verdict(flip: FlipClass, tearing_answer: int | None) -> tuple[str, str]:
    """The display verdict for a flip class and the user's answer.

    This implements the matrix of the plan, section 5.5. The text is
    deliberately hedged ("appears to"), because only a photodiode can prove
    that a frame is tied to the physical display.

    Parameters
    ----------
    flip : FlipClass
        The flip classification.
    tearing_answer : int or None
        The user's answer to "Did you see horizontal tearing?":
        1 = no, 2 = yes, 3 = no tearing but stutter, 4 = nothing useful.
        `None` when the question was skipped (`--no-interactive`).

    Returns
    -------
    tuple
        A (level, text) tuple, where level is one of `ok`, `warning`,
        `error`.
    """
    if tearing_answer == 4:
        return (
            'error',
            (
                'The stimulus could not be seen properly. Check the '
                'resolution and whether the window was shown at all.'
            ),
        )
    if flip == FlipClass.BLOCKING:
        if tearing_answer == 2:
            return (
                'warning',
                (
                    'The flip appears to block, but tearing was seen. This '
                    'may be a compositor or driver setting. Timing may still '
                    'be unreliable.'
                ),
            )
        if tearing_answer == 3:
            return (
                'warning',
                (
                    'Presentation appears to be synchronized with the '
                    'display, but the motion was uneven. Compare with the '
                    'dropped-frame fraction.'
                ),
            )
        return ('ok', 'Presentation appears to be synchronized with the display.')
    if flip == FlipClass.NON_BLOCKING:
        if tearing_answer == 1:
            return (
                'warning',
                (
                    'The flip does not appear to block, yet no tearing was '
                    'seen. A compositor may be buffering frames, and the '
                    'timestamps of show() may not reflect when a frame '
                    'appeared.'
                ),
            )
        return (
            'error',
            ('Presentation does not appear to be synchronized with the display.'),
        )
    return (
        'warning',
        (
            'Inconclusive. The timing numbers are neither clearly blocking '
            'nor clearly non-blocking; include them in any bug report.'
        ),
    )
