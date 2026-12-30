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

Display diagnostics harness: the child process that measures presentation
timing on one backend, in fullscreen, and asks the user about tearing.

Invoked by the orchestrator as:

    python -m libopensesame.diagnostics.display_harness --backend BACKEND
        --results RESULTS.jsonl --workdir DIR [--no-interactive]

Phases (plan, section 5.1)
-------------------------
1. Intro: backend name, photosensitivity warning, "press any key". Times
   out after `INTRO_TIMEOUT_S`.
2. Geometry: a static frame with a border and the requested/actual size.
3. Timing: a fast-moving high-contrast bar, `N_FRAMES` frames, with
   `perf_counter_ns()` timestamps around every `show()`. The keyboard is
   polled every `POLL_EVERY` frames and the interval after each poll is
   excluded from the statistics.
4. Question: "Did you see horizontal tearing?" answered with 1-4.

Escape aborts at any point. With `--no-interactive`, phases 1, 2 and 4 are
skipped and the timing loop runs alone, which is how the diagnostics run in
CI (on a dummy display driver, where the verdict is `NON_BLOCKING` or
`INCONCLUSIVE` by construction).

Events (same JSON Lines protocol as the item harness)
------------------------------------------------------
`backend_start`, `plan`, `backend_ready`, `item_start`/`item` results,
all documented in `item_harness`. The display result is a `Result` of kind
`display`; its `details` hold the timing statistics from
`libopensesame.diagnostics.timing`, the geometry and the user's answer.
"""

from __future__ import annotations

import argparse
import faulthandler
import gc
import os
import sys
import time
import traceback
from pathlib import Path

from libopensesame.diagnostics.model import Result, Status
from libopensesame.diagnostics.timing import analyze_flip_timing, verdict

#: How long the intro screen waits for a key, in seconds.
INTRO_TIMEOUT_S = 60.0

#: How long the geometry frame is shown, in seconds.
GEOMETRY_S = 2.0

#: Warm-up frames, discarded from the statistics.
WARMUP_FRAMES = 60

#: Measured frames. With `MAX_MEASUREMENT_S`, whichever takes longer.
N_FRAMES = 600

#: Stop measuring after this many seconds, even if `N_FRAMES` is not
#: reached (whichever is longer wins, so this is a floor, not a ceiling).
MAX_MEASUREMENT_S = 8.0

#: Poll the keyboard (for Escape) every this many frames. The interval after
#: a poll is excluded, because the poll itself takes time.
POLL_EVERY = 15

#: How many pre-built canvases the moving bar cycles through.
N_POSITIONS = 8

#: The width of the moving bar, in pixels.
BAR_WIDTH_PX = 120

#: Wait at most this long for an answer, in seconds.
QUESTION_TIMEOUT_S = 60.0


class DisplayAborted(Exception):
    """Raised when the user presses Escape (through the patched pause)."""


def _emit(path: str, result: Result) -> None:
    with open(path, 'a', encoding='utf-8') as fd:
        fd.write(result.to_jsonl() + '\n')
        fd.flush()
        os.fsync(fd.fileno())


def _emit_event(path: str, **event) -> None:
    import json

    with open(path, 'a', encoding='utf-8') as fd:
        fd.write(json.dumps(event, ensure_ascii=False) + '\n')
        fd.flush()
        os.fsync(fd.fileno())


def _key(kb, timeout):
    """A key press, or None on timeout. Raises on Escape."""
    key, _ = kb.get_key()
    return key


def _new_canvas(exp):
    from openexp.canvas import Canvas

    return Canvas(exp)


def _show_text(exp, text, timeout=None):
    """Shows a text and waits for a key (or a timeout). Returns the key."""
    from openexp.keyboard import Keyboard

    canvas = _new_canvas(exp)
    canvas.text(text, x=0, y=0, color='white')
    canvas.show()
    kb = Keyboard(exp, timeout=int(timeout * 1000) if timeout else None, keylist=None)
    key, _ = kb.get_key()
    return key


def _probe_display(exp, backend: str) -> dict:
    """What the backend can tell us about the display it created.

    Everything is best-effort: a probe that cannot be answered is left out
    rather than raising, so that a probe failure never masks the measurement.

    Parameters
    ----------
    exp : experiment
        The experiment, with the display initialized.
    backend : str
        The backend name.

    Returns
    -------
    dict
        JSON-able probe results.
    """
    probe = {}
    try:
        w, h = exp.resolution()
        probe['requested_size'] = [w, h]
    except Exception:  # noqa: BLE001
        pass
    surface = getattr(exp, 'surface', None)
    if surface is not None and hasattr(surface, 'get_size'):
        try:
            probe['surface_size'] = list(surface.get_size())
        except Exception:  # noqa: BLE001
            pass
    try:
        if backend == 'legacy':
            import pygame

            probe['driver'] = pygame.display.get_driver()
            probe['sdl_version'] = '.'.join(str(n) for n in pygame.get_sdl_version())
            try:
                rate = pygame.display.get_current_refresh_rate()
                if rate:
                    probe['reported_refresh_hz'] = rate
            except Exception:  # noqa: BLE001
                pass
            for var in ('pygame_hwsurface', 'pygame_doublebuf', 'pygame_window_frame'):
                if var in exp.var:
                    probe[var] = exp.var.get(var, _eval=False)
        elif backend == 'psycho':
            # The window object is what carries the information; psychopy
            # itself is already imported by the backend at this point.
            win = exp.window
            for attr in ('size', 'units', 'waitBlanking'):
                if hasattr(win, attr):
                    probe['win_' + attr] = getattr(win, attr)
            if 'psychopy_waitblanking' in exp.var:
                probe['psychopy_waitblanking'] = exp.var.get(
                    'psychopy_waitblanking', _eval=False
                )
        elif backend == 'xpyriment':
            import expyriment

            screen = expyriment.screen
            if hasattr(screen, 'size'):
                probe['screen_size'] = list(screen.size)
    except Exception:  # noqa: BLE001
        pass
    return probe


def _build_frames(exp, width: int, height: int, n_positions: int):
    """Pre-builds `n_positions` canvases with the bar at successive x
    positions, so that the measurement loop only calls `show()`."""
    canvases = []
    step = width / n_positions
    for i in range(n_positions):
        canvas = _new_canvas(exp)
        canvas.rect(
            -width / 2 + i * step,
            -height / 2,
            BAR_WIDTH_PX,
            height,
            color='white',
            fill=True,
        )
        canvases.append(canvas)
    return canvases


def _measure(exp, interactive: bool, results_path: str, backend: str, log_fd) -> dict:
    """The timing loop. Returns the raw timestamps and the poll indices.

    Parameters
    ----------
    exp : experiment
        The experiment.
    interactive : bool
        Whether the keyboard is polled for Escape during the loop.
    results_path : str
        For the `item_start` event.
    backend : str
        For the event.
    log_fd : file
        For faulthandler.

    Returns
    -------
    dict
        `t_before`, `t_after` (nanoseconds), `excluded_after` (indices).
    """
    from openexp.keyboard import Keyboard

    width, height = exp.resolution()
    frames = _build_frames(exp, width, height, N_POSITIONS)
    kb = Keyboard(exp, timeout=0) if interactive else None
    t_before, t_after, excluded = [], [], []
    _emit_event(results_path, event='item_start', backend=backend, item='display')
    faulthandler.dump_traceback_later(INTRO_TIMEOUT_S + 30, file=log_fd, exit=False)
    gc.collect()
    gc.disable()
    try:
        i = 0
        t_measure0 = None
        while True:
            canvas = frames[i % N_POSITIONS]
            tb = time.perf_counter_ns()
            canvas.show()
            ta = time.perf_counter_ns()
            t_before.append(tb)
            t_after.append(ta)
            if i == WARMUP_FRAMES:
                # The time floor starts after the warm-up
                t_measure0 = time.perf_counter()
            if i > WARMUP_FRAMES and (
                i - WARMUP_FRAMES >= N_FRAMES
                and time.perf_counter() - t_measure0 >= MAX_MEASUREMENT_S
            ):
                break
            if kb is not None and i % POLL_EVERY == 0:
                if _key(kb, 0) == 'escape':
                    raise DisplayAborted('Aborted with Escape')
                # The interval after a poll is slower; leave it out
                excluded.append(i)
            i += 1
    finally:
        gc.enable()
        faulthandler.cancel_dump_traceback_later()
    return {
        't_before': t_before,
        't_after': t_after,
        'excluded_after': excluded,
    }


def _analyze(measurement: dict, probe: dict) -> dict:
    """Runs the timing analysis on the measurement."""
    t_after = measurement['t_after'][WARMUP_FRAMES:]
    t_before = measurement['t_before'][WARMUP_FRAMES:]
    excluded = [
        i - WARMUP_FRAMES for i in measurement['excluded_after'] if i >= WARMUP_FRAMES
    ]
    return analyze_flip_timing(
        t_before,
        t_after,
        exclude_after=excluded,
        reported_refresh_hz=probe.get('reported_refresh_hz'),
    )


def run(backend: str, results_path: str, workdir: str, interactive: bool = True) -> int:
    """Runs the display diagnostics on `backend`.

    Parameters
    ----------
    backend : str
        The backend name.
    results_path : str
        The results file (JSON Lines).
    workdir : str
        A fresh folder for the child log.
    interactive : bool, optional
        Whether to show the intro and question. `False` for CI.

    Returns
    -------
    int
        0 when the measurement ran, 1 when the backend could not be
        initialized.
    """
    from libopensesame.experiment import experiment

    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    log_path = workdir / 'child.log'

    with open(log_path, 'a', encoding='utf-8') as log_fd:
        faulthandler.enable(file=log_fd)
        _emit_event(results_path, event='backend_start', backend=backend)
        t0 = time.perf_counter()
        try:
            exp = experiment(
                string=None,
                logfile=str(workdir / 'log.csv'),
                pool_folder=str(workdir / 'pool'),
                experiment_path=str(workdir),
                fullscreen=True,
            )
            _emit_event(results_path, event='plan', backend=backend, items=['display'])
            exp.var.canvas_backend = backend
            exp.init_random()
            exp.init_display()
            exp.init_clock()
            exp.init_log()
            exp.python_workspace.init_globals()
            _patch_pause(exp)
        except Exception as e:  # noqa: BLE001
            _emit(
                results_path,
                Result.backend_result(
                    backend,
                    Status.UNAVAILABLE,
                    message=f'{type(e).__name__}: {e}',
                    traceback=traceback.format_exc(),
                    duration_s=time.perf_counter() - t0,
                ),
            )
            return 1
        _emit_event(
            results_path,
            event='backend_ready',
            backend=backend,
            duration_s=time.perf_counter() - t0,
        )
        status = Status.PASSED
        message = ''
        details = {}
        answer = None
        try:
            probe = _probe_display(exp, backend)
            details.update(probe)
            if interactive:
                key = _show_text(
                    exp,
                    f'System diagnostics: {backend} backend\n\n'
                    'The next screen shows a bar moving fast. It may '
                    'flicker.\nPress Escape at any time to stop.\n\n'
                    'Press any key to start.',
                    timeout=INTRO_TIMEOUT_S,
                )
                if key is None:
                    _finish(
                        results_path,
                        backend,
                        Status.TIMEOUT,
                        'No key was pressed on the intro screen.',
                        details,
                        answer,
                        t0,
                    )
                    return 0
                if key == 'escape':
                    raise DisplayAborted('Aborted with Escape')
                # Geometry frame
                canvas = _new_canvas(exp)
                w, h = exp.resolution()
                canvas.rect(-w / 2, -h / 2, w, h, color='white', fill=False)
                canvas.text(
                    f'Requested: {w} x {h}\n'
                    f'Surface: {probe.get("surface_size", probe.get("screen_size", "?"))}',
                    x=0,
                    y=0,
                )
                canvas.show()
                exp.clock.sleep(int(GEOMETRY_S * 1000))
            measurement = _measure(exp, interactive, results_path, backend, log_fd)
            details.update(_analyze(measurement, probe))
            if interactive:
                answer = _ask(exp)
                if answer == 'escape':
                    raise DisplayAborted('Aborted with Escape')
            level, text = verdict(_flip(details.get('flip')), answer)
            details['verdict'] = level
            message = text
            if answer == 4:
                status = Status.PASSED  # a verdict, not a failure
        except DisplayAborted as e:
            status, message = Status.ABORTED, str(e)
        except Exception as e:  # noqa: BLE001
            status = Status.EXCEPTION
            message = f'{type(e).__name__}: {e}'
            details['traceback'] = traceback.format_exc()
        _finish(results_path, backend, status, message, details, answer, t0)
        try:
            exp.end()
        except Exception:  # noqa: BLE001
            pass
    return 0


def _flip(value):
    from libopensesame.diagnostics.timing import FlipClass

    try:
        return FlipClass(value)
    except Exception:  # noqa: BLE001
        return FlipClass.INCONCLUSIVE


def _ask(exp) -> int | None | str:
    """The tearing question. Returns 1-4, None on timeout, 'escape'."""
    from openexp.keyboard import Keyboard

    canvas = _new_canvas(exp)
    canvas.text(
        'Was the animation smooth?\n\n'
        '1  Yes, the bar jumped smoothly between positions.\n'
        '2  No, the bar broke into horizontal slices.\n'
        '3  No, the motion stuttered or the bar skipped positions.\n'
        '4  No, something else was wrong (e.g. nothing appeared at all).\n',
        x=0,
        y=0,
    )
    canvas.show()
    kb = Keyboard(
        exp,
        timeout=int(QUESTION_TIMEOUT_S * 1000),
        keylist=['1', '2', '3', '4', 'escape'],
    )
    key, _ = kb.get_key()
    if key in ('1', '2', '3', '4'):
        return int(key)
    return key


def _patch_pause(exp) -> None:

    def pause():
        raise DisplayAborted('Aborted with Escape')

    exp.pause = pause


def _finish(
    results_path: str,
    backend: str,
    status: Status,
    message: str,
    details: dict,
    answer,
    t0: float,
) -> None:
    details = dict(details)
    details['tearing_answer'] = answer
    _emit(
        results_path,
        Result.display_result(
            backend,
            status,
            message=message,
            details=details,
            duration_s=time.perf_counter() - t0,
        ),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog='libopensesame.diagnostics.display_harness',
        description='Runs the display diagnostics on one backend. Started by '
        'the orchestrator; not meant to be run directly.',
    )
    parser.add_argument('--backend', required=True)
    parser.add_argument('--results', required=True)
    parser.add_argument('--workdir', required=True)
    parser.add_argument(
        '--no-interactive',
        action='store_true',
        help='Measure timing only; skip the prompts',
    )
    # The orchestrator uses one spawn command for both harnesses; these
    # arguments mean nothing here and are accepted so that it does not fail.
    parser.add_argument('--item-types', default='')
    parser.add_argument('--plugin-path', default='')
    parser.add_argument('--item-timeout', type=float, default=20.0)
    args = parser.parse_args(argv)
    return run(
        args.backend, args.results, args.workdir, interactive=not args.no_interactive
    )


if __name__ == '__main__':
    sys.exit(main())
