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

Item diagnostics harness: the child process that runs every opted-in item on
one backend.

Invoked by the orchestrator as:

    python -m libopensesame.diagnostics.item_harness --backend BACKEND
        --results RESULTS.jsonl --workdir DIR [--fullscreen] [--item-types a,b]

Results are appended to `--results` as JSON Lines, one object per line and
flushed after every line, so that the orchestrator can read them while this
process runs (and after it has been killed). Nothing is written to stdout:
pygame prints a banner there, and the backends print warnings. The
orchestrator redirects stdout and stderr to `child.log`.

Events
------
`{"event": "backend_start", "backend": ...}`
    Written first. Tells the orchestrator that the process is alive.
`{"event": "plan", "backend": ..., "items": [...]}`
    The ordered list of items that this process is going to run. Written
    before the backend is initialized, so that the orchestrator knows what
    is still outstanding even if initialization kills the process.
`{"event": "backend_ready", "backend": ..., "duration_s": ...}`
    The runtime is initialized. From here on, the per-item watchdog applies.
`{"event": "item_start", "backend": ..., "item": ...}`
    An item is about to run. The orchestrator starts the item watchdog.
`Result.to_jsonl()` (kind `item`)
    The outcome of an item. A result with `details.discovery` is a problem
    found while building the item (a missing dependency, or any other
    exception); the orchestrator reports those once, not once per backend.
`Result.to_jsonl()` (kind `backend`)
    The backend as a whole: `UNAVAILABLE` when initialization failed, or a
    shutdown warning when `exp.end()` raised.

If the process dies between `item_start` and the item result, the
orchestrator records the item as `CRASHED` (or `TIMEOUT` when the watchdog
killed it first).

Never touches the user's state: the logfile, the file pool and the
working directory all live under `--workdir`.

Import order matters. The plugin manager is built when the first
`Experiment` is constructed, and it scans the `opensesame_plugins` namespace
package *at that moment*. Extra plugin folders therefore have to be on
`sys.path` (or `PYTHONPATH`) before that happens. The orchestrator puts them
in the child's `PYTHONPATH`; `--plugin-path` is a fallback for when this
module is run by hand.
"""

from __future__ import annotations

import argparse
import faulthandler
import json
import os
import sys
import time
import traceback
import warnings
from pathlib import Path

from libopensesame.diagnostics import discovery
from libopensesame.diagnostics.model import Result, Status

# The name under which the harness's sound file is known in the pool. Must
# match Sampler.auto_diagnostics.
SAMPLE_NAME = 'diagnostics.wav'


class DiagnosticsAborted(Exception):
    """Raised in place of the pause screen when Escape is pressed."""


def _emit(path: str, result: Result) -> None:
    """Appends one result to the results file and flushes it.

    Parameters
    ----------
    path : str
        The results file.
    result : Result
        The result to write.
    """
    with open(path, 'a', encoding='utf-8') as fd:
        fd.write(result.to_jsonl() + '\n')
        fd.flush()
        os.fsync(fd.fileno())


def _emit_event(path: str, **event) -> None:
    """Appends a plain event dict to the results file.

    Parameters
    ----------
    path : str
        The results file.
    **event : dict
        The event fields. Must include `event`.
    """
    with open(path, 'a', encoding='utf-8') as fd:
        fd.write(json.dumps(event, ensure_ascii=False) + '\n')
        fd.flush()
        os.fsync(fd.fileno())


class WarningCollector:
    """Captures Python warnings per item, deduplicated.

    A form that draws ten text widgets emits the same pygame deprecation ten
    times; the report only needs it once, with a count.
    """

    def __init__(self):
        self.messages: list[str] = []

    def __enter__(self):
        self._ctx = warnings.catch_warnings(record=True)
        self._records = self._ctx.__enter__()
        warnings.simplefilter('always')
        return self

    def __exit__(self, *exc):
        self._ctx.__exit__(*exc)
        counts: dict[str, int] = {}
        for record in self._records:
            counts[str(record.message)] = counts.get(str(record.message), 0) + 1
        self.messages = [
            text if n == 1 else f'{text} (x{n})' for text, n in counts.items()
        ]
        return False


def _init_runtime(exp, backend: str) -> list[str]:
    """Initializes the runtime step by step, as `Experiment.run()` does.

    `init_sound` is isolated: a failing sound device must only break the
    `sampler` and `synth` items, not every item.

    Parameters
    ----------
    exp : experiment
        The experiment.
    backend : str
        The backend name.

    Returns
    -------
    list of str
        Warnings about initialization steps that were skipped.
    """
    notes = []
    exp.var.canvas_backend = backend
    exp.init_random()
    exp.init_display()
    exp.init_clock()
    try:
        exp.init_sound()
    except Exception as e:  # noqa: BLE001  (reported as a note)
        notes.append(
            f'Sound could not be initialized ({type(e).__name__}: '
            f'{e}); sampler and synth will likely fail.'
        )
    exp.init_log()
    exp.python_workspace.init_globals()
    exp.reset_feedback()
    return notes


def _patch_pause(exp) -> None:
    """Replaces `exp.pause()` with a function that raises.

    Both keyboard backends call `experiment.pause()` when Escape is pressed.
    In the harness, Escape must abort the item, not open a pause screen.

    Parameters
    ----------
    exp : experiment
        The experiment.
    """

    def pause():
        raise DiagnosticsAborted('Aborted with Escape')

    exp.pause = pause


def _run_item(
    exp,
    spec: discovery.ItemSpec,
    backend: str,
    results_path: str,
    sequence_name: str = 'diagnostics_sequence',
    item_name: str = 'diagnostics_item',
) -> Result:
    """Runs one item, wrapped in a sequence, and returns its result.

    Parameters
    ----------
    exp : experiment
        The experiment.
    spec : ItemSpec
        The item to run.
    backend : str
        The backend name.
    results_path : str
        The results file, for the `item_start` event.
    sequence_name : str, optional
        The name of the wrapper sequence.
    item_name : str, optional
        The name of the item.

    Returns
    -------
    Result
    """
    from libopensesame.item_stack import item_stack_singleton

    _emit_event(results_path, event='item_start', backend=backend, item=spec.item_type)
    t0 = time.perf_counter()
    status, message, tb, exc, warns = Status.PASSED, '', None, None, []
    try:
        with WarningCollector() as collector:
            item = exp.items.new(spec.item_type, name=item_name, allow_rename=False)
            for key, value in spec.variables.items():
                item.var.set(key, value)
            sequence = exp.items.new('sequence', name=sequence_name, allow_rename=False)
            sequence.items = [(item_name, 'True', True)]
            exp.items.execute(sequence_name)
        warns = collector.messages
    except DiagnosticsAborted as e:
        status, message = Status.ABORTED, str(e)
        exc = {'type': type(e).__name__, 'msg': str(e)}
    except Exception as e:  # noqa: BLE001  (the point of the harness)
        from libopensesame.experiment_result import describe_exception

        status = Status.EXCEPTION
        message = f'{type(e).__name__}: {str(e).splitlines()[0][:200]}'
        tb = traceback.format_exc()
        exc = describe_exception(e)
    finally:
        # An exception leaves entries on the item stack, and the items
        # must go so that the next item gets a clean experiment.
        item_stack_singleton.clear()
        for name in (sequence_name, item_name):
            try:
                del exp.items[name]
            except Exception:  # noqa: BLE001
                pass
        faulthandler.cancel_dump_traceback_later()
    return Result.item_result(
        spec.item_type,
        status,
        backend,
        message=message,
        traceback=tb,
        exception=exc,
        duration_s=time.perf_counter() - t0,
        warnings=warns,
        note=spec.note,
    )


def run(
    backend: str,
    results_path: str,
    workdir: str,
    item_types: list[str] | None = None,
    fullscreen: bool = False,
    item_timeout: float = 20.0,
) -> int:
    """Runs every opted-in item on `backend`.

    Parameters
    ----------
    backend : str
        The backend name.
    results_path : str
        The results file (JSON Lines).
    workdir : str
        A fresh folder for the logfile, the pool and the child log.
    item_types : list of str, optional
        The item types to run. `None` for all that opt in.
    fullscreen : bool, optional
        Run fullscreen rather than windowed.
    item_timeout : float, optional
        Used only to arm faulthandler shortly before the orchestrator's
        watchdog would kill this process.

    Returns
    -------
    int
        0 when every item produced a result, 1 when the backend could not
        be initialized.
    """
    from libopensesame.experiment import experiment
    from openexp import resources

    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    log_path = workdir / 'child.log'
    # Importing libopensesame.diagnostics registered the resources folder
    sample_path = resources['diagnostics.wav']

    # Native crashes (segfaults) and, shortly before the watchdog fires,
    # the stacks of all threads, go to the child log.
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
                fullscreen=fullscreen,
            )
            specs, problems = discovery.discover_items(exp, item_types)
            # An item type that cannot be built is reported once per backend
            # here and collapsed by the orchestrator (details.discovery), so
            # that a plugin that fails to import is not reported once per
            # backend in the final report.
            for problem in problems:
                if problem['type'] == 'missing_dependency':
                    _emit(
                        results_path,
                        Result.item_result(
                            problem['item_type'],
                            Status.SKIPPED,
                            backend,
                            message='missing dependency: '
                            f'{problem["missing_dependency"]}',
                            details={'discovery': True},
                        ),
                    )
                else:
                    _emit(
                        results_path,
                        Result.item_result(
                            problem['item_type'],
                            Status.EXCEPTION,
                            backend,
                            message=problem['message'],
                            details={'discovery': True},
                        ),
                    )
            # The full, ordered list goes out before anything is
            # initialized, so that the orchestrator knows what still has to
            # run even if this process dies during initialization.
            _emit_event(
                results_path,
                event='plan',
                backend=backend,
                items=[spec.item_type for spec in specs],
            )
            exp.pool.add(sample_path, SAMPLE_NAME)
            _patch_pause(exp)
            notes = _init_runtime(exp, backend)
        except Exception as e:  # noqa: BLE001  (reported as UNAVAILABLE)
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
        _emit(
            results_path,
            Result.backend_result(
                backend,
                Status.PASSED,
                message='initialized',
                duration_s=time.perf_counter() - t0,
                warnings=notes,
            ),
        )
        _emit_event(
            results_path,
            event='backend_ready',
            backend=backend,
            duration_s=time.perf_counter() - t0,
        )
        # A warm-up canvas: the first show() on a backend loads fonts and
        # shaders, which is a one-off cost that must not be read as an
        # item timing.
        try:
            from openexp.canvas import Canvas

            Canvas(exp).show()
        except Exception:  # noqa: BLE001
            pass
        for spec in specs:
            faulthandler.dump_traceback_later(
                max(item_timeout - 2, 1), file=log_fd, exit=False
            )
            _emit(results_path, _run_item(exp, spec, backend, results_path))
        try:
            exp.end()
        except Exception as e:  # noqa: BLE001  (a shutdown warning)
            _emit(
                results_path,
                Result.backend_result(
                    backend,
                    Status.PASSED,
                    message=f'warning at shutdown: {type(e).__name__}: {e}',
                    traceback=traceback.format_exc(),
                ),
            )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Parameters
    ----------
    argv : list of str, optional
        Defaults to `sys.argv[1:]`.

    Returns
    -------
    int
        The exit code (see `run()`).
    """
    parser = argparse.ArgumentParser(
        prog='libopensesame.diagnostics.item_harness',
        description='Runs the item diagnostics on one backend. Started by '
        'the orchestrator; not meant to be run directly.',
    )
    parser.add_argument('--backend', required=True)
    parser.add_argument('--results', required=True)
    parser.add_argument('--workdir', required=True)
    parser.add_argument('--fullscreen', action='store_true')
    parser.add_argument(
        '--item-types', default='', help='Comma-separated; default: all that opt in'
    )
    parser.add_argument(
        '--plugin-path',
        default='',
        help='Folders (os.pathsep-separated) that are put '
        'on sys.path before discovery, so that plugins '
        'there are found. Used by the tests to inject '
        'fault items.',
    )
    parser.add_argument('--item-timeout', type=float, default=20.0)
    args = parser.parse_args(argv)
    # Before anything imports the plugin manager. With -m, sys.path[0] is
    # the cwd; the folder goes in front of it.
    for folder in [f for f in args.plugin_path.split(os.pathsep) if f]:
        if folder not in sys.path:
            sys.path.insert(0, folder)
    item_types = [t for t in args.item_types.split(',') if t] or None
    return run(
        args.backend,
        args.results,
        args.workdir,
        item_types,
        args.fullscreen,
        args.item_timeout,
    )


if __name__ == '__main__':
    sys.exit(main())
