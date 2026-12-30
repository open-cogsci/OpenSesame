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

Orchestrator: runs the diagnostics children, watches them, and restarts
them when they hang or crash.

The orchestrator never imports a backend. It starts one child process per
backend (`item_harness`, or `display_harness`), follows its progress by
reading the results file that the child appends to, and applies a watchdog:

- Backend initialization: `init_timeout`. The first PsychoPy import is slow
  (44 s measured on a cold cache, see the plan, section 11.1).
- Per item: `item_timeout` (20 s by default).

When an item exceeds its timeout, the child is killed (the whole process
group on POSIX) and the item is recorded as `TIMEOUT`. When the child dies
without a result for the item it was running, the item is `CRASHED`, with
the exit code and the tail of the child log. In both cases the child is
restarted with the items that have not run yet, at most `max_restarts`
times per backend; if initialization fails twice in a row, the remaining
items are `UNAVAILABLE`.

The item list comes from the child: the child discovers the opted-in items
(safe there, where a crash on import cannot take the orchestrator down) and
writes a `plan` event before it initializes the backend. The orchestrator
may hand the child an explicit item list on a restart.

Cancellation: the caller writes `cancel` to the orchestrator's stdin, or
simply closes it (EOF). Either kills the children and ends the run. This
works the same way on every OS; no signals are involved.

This module has no Qt and no backend dependency, so it can be unit tested
with fake processes and a fake clock.
"""

from __future__ import annotations

import io
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from libopensesame.diagnostics.model import Kind, Result, Status

#: Watchdog for backend initialization, in seconds.
INIT_TIMEOUT_S = 120.0

#: Maximum number of restarts per backend.
MAX_RESTARTS = 10

#: How often the results file is polled, in seconds.
POLL_INTERVAL_S = 0.1

#: How much of the child log goes into a crash result.
LOG_TAIL_BYTES = 4000


@dataclass
class BackendPlan:
    """What to run on one backend.

    Attributes
    ----------
    backend : str
        The backend name.
    items : list of str or None
        The item types to run, in order. `None` lets the child discover
        them (the default for a real run). An explicit list is used by the
        tests, to inject fault items.
    harness : str
        The child module, `libopensesame.diagnostics.item_harness` or
        `...display_harness`.
    """

    backend: str
    items: list[str] | None = None
    harness: str = 'libopensesame.diagnostics.item_harness'
    plugin_path: list[str] = field(default_factory=list)
    # For the display harness: measure timing only, skip the prompts (CI).
    interactive: bool = True


@dataclass
class OrchestratorOptions:
    """Options for a run.

    Attributes
    ----------
    workdir : str
        A fresh folder for the results, the logs and the children's files.
    item_timeout : float
        The per-item watchdog, in seconds.
    init_timeout : float
        The backend-initialization watchdog, in seconds.
    max_restarts : int
        Restarts per backend before the remaining items are `UNAVAILABLE`.
    poll_interval : float
        How often to poll the results file, in seconds.
    stream : Callable or None
        Called with every event (a dict) read from a results file, for the
        `--stream` JSONL output.
    """

    workdir: str
    item_timeout: float = 20.0
    init_timeout: float = INIT_TIMEOUT_S
    max_restarts: int = MAX_RESTARTS
    poll_interval: float = POLL_INTERVAL_S
    stream: Callable[[dict], None] | None = None


@dataclass
class _Child:
    """A running child process and what it is working on.

    Attributes
    ----------
    process : subprocess.Popen
    backend : str
    results_path : Path
    log_path : Path
    started : float
        Clock time when the process started.
    ready : bool
        Whether `backend_ready` was seen.
    planned : list of str
        The items the child announced in its `plan` event.
    current : str or None
        The item that is running, or None between items.
    item_started : float or None
        Clock time when `current` started.
    pending : list of str
        Items that still have to run in this process.
    """

    process: subprocess.Popen
    backend: str
    results_path: Path
    log_path: Path
    started: float
    ready: bool = False
    planned: list[str] = field(default_factory=list)
    current: str | None = None
    item_started: float | None = None
    pending: list[str] = field(default_factory=list)


@dataclass
class _Outcome:
    """What happened to one child.

    Attributes
    ----------
    finished : bool
        The child ran everything it was asked to run.
    cancelled : bool
        The user cancelled.
    init_failed : bool
        The child died or hung before `backend_ready`.
    remaining : list of str
        Items that have not produced a result yet.
    """

    finished: bool = False
    cancelled: bool = False
    init_failed: bool = False
    remaining: list[str] = field(default_factory=list)


def child_environment() -> dict[str, str]:
    """The environment for a child: the current environment plus a
    `PYTHONPATH` that makes this interpreter's extra `sys.path` entries
    visible to the child, so that a source checkout (and plugins found
    through it) are importable there too.

    Mirrors `JupyterConsole._kernel_env()` in the jupyter_console extension.

    Returns
    -------
    dict
    """
    import site
    import sysconfig

    env = dict(os.environ)
    default_entries = set(sysconfig.get_paths().values())
    default_entries.update(
        {
            site.getusersitepackages(),
            os.path.join(
                os.path.dirname(sysconfig.get_path('stdlib')),
                f'python{sys.version_info[0]}{sys.version_info[1]}.zip',
            ),
            os.path.join(sysconfig.get_path('stdlib'), 'lib-dynload'),
        }
    )
    default_entries.update(site.getsitepackages())
    extra = []
    for entry in sys.path:
        if not entry or entry in default_entries:
            continue
        if entry not in extra:
            extra.append(entry)
    if extra:
        existing = env.get('PYTHONPATH', '')
        env['PYTHONPATH'] = os.pathsep.join(extra + ([existing] if existing else []))
    return env


def read_events(path: Path, offset: int) -> tuple[list[dict | Result], int]:
    """Reads complete lines appended to a results file since `offset`.

    A line is JSON. A line with an `event` key is an event dict; anything
    else is a `Result`.

    Parameters
    ----------
    path : Path
        The results file.
    offset : int
        The byte offset to read from.

    Returns
    -------
    tuple
        A (items, new_offset) tuple. The offset is a plain byte offset.
    """
    items: list[dict | Result] = []
    try:
        with open(path, 'rb') as fd:
            fd.seek(offset)
            data = fd.read()
    except FileNotFoundError:
        return items, offset
    # Only complete lines: a child writes and flushes line by line, but
    # never rely on it. The file is read in binary mode so that the offset
    # is a plain byte offset, which is what _unread() compares against
    # os.path.getsize().
    end = data.rfind(b'\n')
    if end < 0:
        return items, offset
    for line in data[:end].split(b'\n'):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line.decode('utf-8'))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if 'event' in d:
            items.append(d)
        else:
            items.append(Result.from_dict(d))
    return items, offset + end + 1


def log_tail(path: Path, size: int = LOG_TAIL_BYTES) -> str:
    """The last `size` bytes of a child log, decoded leniently.

    A child has two logs, and both are useful: the orchestrator's own
    `<tag>.log` (stdout and stderr: Python errors, pygame's banner) and the
    harness's `child.log` inside its work directory (faulthandler stacks,
    dumped shortly before the watchdog kills a hung process). The harness's
    log is returned first, so that the stack of a hang is at the top of the
    report.

    Parameters
    ----------
    path : Path
        The orchestrator's log file for the child. The harness's log is
        looked up next to it, in the work directory of the same tag.
    size : int, optional
        How many bytes at most, per log.

    Returns
    -------
    str
    """
    parts = []
    # <backend>_<attempt>.log -> <backend>_<attempt>/child.log
    harness_log = path.with_suffix('') / 'child.log'
    for candidate in (harness_log, path):
        try:
            with open(candidate, 'rb') as fd:
                fd.seek(0, os.SEEK_END)
                fd.seek(max(0, fd.tell() - size))
                text = fd.read().decode('utf-8', errors='replace')
        except OSError:
            continue
        if text.strip():
            parts.append(
                text if candidate is path else f'--- {candidate.name} ---\n{text}'
            )
    return '\n'.join(parts)


def describe_exit(process: subprocess.Popen) -> str:
    """A human-readable description of how a child exited.

    Parameters
    ----------
    process : subprocess.Popen
        A finished process.

    Returns
    -------
    str
        For example `exit code 1`, `killed by signal 11 (SIGSEGV)`, or
        `exit code 3221225477` (an NTSTATUS value on Windows).
    """
    code = process.returncode
    if code is None:
        return 'still running'
    if code < 0:
        try:
            name = signal.Signals(-code).name
        except ValueError:
            name = '?'
        return f'killed by signal {-code} ({name})'
    return f'exit code {code}'


def kill_process_tree(process: subprocess.Popen) -> None:
    """Kills a child and everything it started.

    On POSIX the child is its own process group (`start_new_session=True`),
    so the whole group is signalled. On Windows, `taskkill /T` ends the
    tree. Safe to call on an already-finished process.

    Parameters
    ----------
    process : subprocess.Popen
    """
    if process.poll() is not None:
        return
    try:
        if os.name == 'posix':
            os.killpg(process.pid, signal.SIGKILL)
        else:
            subprocess.run(
                ['taskkill', '/F', '/T', '/PID', str(process.pid)],
                capture_output=True,
                check=False,
            )
    except (ProcessLookupError, PermissionError, OSError):
        try:
            process.kill()
        except OSError:
            pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def stdin_says_cancel(stdin) -> bool:
    """Whether the caller has asked to stop: `cancel` on stdin, or EOF.

    Works with a pipe (the real orchestrator stdin) and with any file-like
    object that has `readline` (tests use `io.StringIO`). A text stream is
    read non-blockingly when it has a fileno; otherwise a single `readline`
    is attempted and whatever it returns is honoured, since a `StringIO`
    never blocks.

    Parameters
    ----------
    stdin : file-like or None
        The orchestrator's stdin, or None when there is none (tests).

    Returns
    -------
    bool
    """
    if stdin is None:
        return False
    try:
        stdin.fileno()
    except (AttributeError, OSError, ValueError, io.UnsupportedOperation):
        # Not a real file: assume it never blocks (StringIO in tests).
        try:
            line = stdin.readline()
        except (OSError, ValueError):
            return False
        return line == '' or line.strip().lower() == 'cancel'
    import selectors

    selector = selectors.DefaultSelector()
    try:
        selector.register(stdin, selectors.EVENT_READ)
        if not selector.select(timeout=0):
            return False
        line = stdin.readline()
        return line == '' or line.strip().lower() == 'cancel'
    except (OSError, ValueError):
        return False
    finally:
        selector.close()


class Orchestrator:
    """Runs the plans on their backends and collects the results.

    Parameters
    ----------
    options : OrchestratorOptions
    clock : callable, optional
        Returns the time in seconds; `time.monotonic` by default. Tests
        inject a fake.
    """

    def __init__(
        self, options: OrchestratorOptions, clock: Callable[[], float] = time.monotonic
    ):
        self.options = options
        self.clock = clock
        self.workdir = Path(options.workdir)
        self.results: list[Result] = []
        # Discovery problems (a plugin that does not import) are reported
        # by every backend; they are kept once.
        self._discovery_seen: set[str] = set()

    # -- Public ----------------------------------------------------------- #

    def run(self, plans: list[BackendPlan], stdin=None) -> list[Result]:
        """Runs every plan, one backend at a time.

        Parameters
        ----------
        plans : list of BackendPlan
        stdin : file-like, optional
            Read for cancellation (see `stdin_says_cancel()`).

        Returns
        -------
        list of Result
            Every result, in the order it was produced.
        """
        self.workdir.mkdir(parents=True, exist_ok=True)
        for i, plan in enumerate(plans):
            if stdin_says_cancel(stdin):
                self._abort(plans[i:])
                break
            self._run_backend(plan, stdin)
        return self.results

    def failed(self) -> bool:
        """Whether anything failed (as opposed to passed, skipped or was
        aborted). This drives the CLI exit code."""
        return any(r.is_failure for r in self.results)

    # -- One backend ------------------------------------------------------ #

    def _run_backend(self, plan: BackendPlan, stdin) -> None:
        remaining = list(plan.items) if plan.items is not None else None
        restarts = 0
        init_failures = 0
        while True:
            if stdin_says_cancel(stdin):
                self._abort([plan], remaining)
                return
            child = self._spawn(plan, remaining, restarts)
            outcome = self._supervise(child, stdin)
            if outcome.finished:
                return
            if outcome.cancelled:
                self._abort([plan], outcome.remaining)
                return
            remaining = outcome.remaining
            if outcome.init_failed:
                init_failures += 1
                if init_failures >= 2:
                    self._mark_unavailable(
                        plan.backend,
                        remaining,
                        'the backend failed to initialize twice in a row',
                    )
                    return
            restarts += 1
            if restarts > self.options.max_restarts:
                self._mark_unavailable(
                    plan.backend,
                    remaining,
                    f'more than {self.options.max_restarts} restarts',
                )
                return

    def _spawn(
        self, plan: BackendPlan, items: list[str] | None, attempt: int
    ) -> _Child:
        tag = f'{plan.backend}_{attempt}'
        results_path = self.workdir / f'{tag}.jsonl'
        log_path = self.workdir / f'{tag}.log'
        # A fresh file per attempt, so that events of a previous process
        # are not read again.
        results_path.write_text('', encoding='utf-8')
        cmd = [
            sys.executable,
            '-m',
            plan.harness,
            '--backend',
            plan.backend,
            '--results',
            str(results_path),
            '--workdir',
            str(self.workdir / tag),
            '--item-timeout',
            str(self.options.item_timeout),
        ]
        if plan.harness.endswith('display_harness'):
            if not plan.interactive:
                cmd += ['--no-interactive']
        elif items is not None:
            cmd += ['--item-types', ','.join(items)]
        # Extra plugin folders must be on the child's PYTHONPATH before the
        # interpreter starts: the plugin manager scans the
        # opensesame_plugins namespace package when the first Experiment is
        # built, and a folder that is only inserted afterwards is missed.
        env = child_environment()
        if plan.plugin_path:
            env['PYTHONPATH'] = os.pathsep.join(
                list(plan.plugin_path)
                + ([env['PYTHONPATH']] if env.get('PYTHONPATH') else [])
            )
        if plan.plugin_path:
            cmd += ['--plugin-path', os.pathsep.join(plan.plugin_path)]
        kwargs = {}
        if os.name == 'posix':
            kwargs['start_new_session'] = True
        else:
            kwargs['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        log_fd = open(log_path, 'ab')
        process = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=log_fd,
            stderr=log_fd,
            env=env,
            **kwargs,
        )
        log_fd.close()
        return _Child(
            process=process,
            backend=plan.backend,
            results_path=results_path,
            log_path=log_path,
            started=self.clock(),
            pending=list(items) if items is not None else [],
        )

    def _supervise(self, child: _Child, stdin) -> _Outcome:
        """Follows one child until it exits or is killed."""
        offset = 0
        opts = self.options
        while True:
            if stdin_says_cancel(stdin):
                kill_process_tree(child.process)
                return _Outcome(cancelled=True, remaining=child.pending)
            # Read first, then poll. The other way round loses a race: a
            # child that writes its last result and exits between the poll
            # and the read looks like it died with an item still running.
            events, offset = read_events(child.results_path, offset)
            for event in events:
                self._handle(child, event)
            process_done = child.process.poll() is not None
            if process_done:
                # Drain whatever was written after the read but before the
                # exit, then decide.
                events, offset = read_events(child.results_path, offset)
                for event in events:
                    self._handle(child, event)
            if process_done and not self._unread(child.results_path, offset):
                # The process is gone and everything it wrote has been read.
                if not child.ready:
                    return _Outcome(init_failed=True, remaining=child.pending)
                if child.current is not None:
                    # It died while an item was running. A non-zero exit or a
                    # signal is a crash; a clean exit (0) with an item still
                    # outstanding means the child stopped early without
                    # reporting, which is the backend's fault, not the item's.
                    if child.process.returncode == 0:
                        self._backend_stopped_early(child)
                    else:
                        self._crashed(child)
                    return _Outcome(remaining=child.pending)
                # Ran out of work. Anything still pending was never started
                # (it would have been announced by an item_start), which
                # means the child was asked for less than the plan: treat
                # it as finished only when nothing is outstanding.
                return _Outcome(finished=not child.pending, remaining=child.pending)
            now = self.clock()
            if child.current is not None and child.item_started is not None:
                if now - child.item_started > opts.item_timeout:
                    self._timed_out(child)
                    kill_process_tree(child.process)
                    return _Outcome(remaining=child.pending)
            elif not child.ready and now - child.started > opts.init_timeout:
                self._init_timed_out(child)
                kill_process_tree(child.process)
                return _Outcome(init_failed=True, remaining=child.pending)
            time.sleep(opts.poll_interval)

    def _unread(self, path: Path, offset: int) -> bool:
        try:
            return os.path.getsize(path) > offset
        except OSError:
            return False

    # -- Event handling --------------------------------------------------- #

    def _handle(self, child: _Child, event: dict | Result) -> None:
        if self.options.stream is not None:
            self.options.stream(event.to_dict() if isinstance(event, Result) else event)
        if isinstance(event, Result):
            if event.item is not None:
                if event.details.get('discovery'):
                    if event.item in self._discovery_seen:
                        return
                    self._discovery_seen.add(event.item)
                if child.current == event.item:
                    child.current = None
                    child.item_started = None
                if event.item in child.pending:
                    child.pending.remove(event.item)
            elif event.kind == Kind.DISPLAY:
                # The display harness runs one unit of work, announced as
                # 'display' in its plan and concluded by a result that does
                # not name an item. Without this, the unit is never
                # concluded, the child looks like it stopped early, and
                # the orchestrator restarts it until the restart cap.
                child.current = None
                child.item_started = None
                if 'display' in child.pending:
                    child.pending.remove('display')
            self.results.append(event)
            return
        kind = event.get('event')
        if kind == 'plan':
            # The child's own list, in the child's order. Items not yet known
            # are pending; the order is the child's, so that a restart asks
            # for the same order.
            order = event.get('items', [])
            for item in order:
                if item not in child.planned:
                    child.planned.append(item)
                    if item not in child.pending:
                        child.pending.append(item)
            child.pending.sort(
                key=lambda item: (
                    child.planned.index(item)
                    if item in child.planned
                    else len(child.planned)
                )
            )
        elif kind == 'backend_ready':
            child.ready = True
        elif kind == 'item_start':
            child.current = event.get('item')
            child.item_started = self.clock()

    # -- Outcomes --------------------------------------------------------- #

    def _crashed(self, child: _Child) -> None:
        self.results.append(
            Result.item_result(
                child.current,
                Status.CRASHED,
                child.backend,
                message='The process ended while the item was running '
                f'({describe_exit(child.process)}).',
                duration_s=self._item_duration(child),
                details={
                    'exit_code': child.process.returncode,
                    'log_tail': log_tail(child.log_path),
                },
            )
        )
        if child.current in child.pending:
            child.pending.remove(child.current)
        child.current = None
        child.item_started = None

    def _backend_stopped_early(self, child: _Child) -> None:
        """The child exited with status 0 while an item was still running.

        That is not a crash of the item: the process ended cleanly, so the
        item is left without a verdict and is run again on the restart. The
        backend gets a warning, because a clean exit in the middle of an
        item is unexpected.
        """
        self.results.append(
            Result.backend_result(
                child.backend,
                Status.PASSED,
                message='warning: the process exited cleanly while an item was '
                f'running ({child.current}); the item is retried',
                details={'item': child.current, 'log_tail': log_tail(child.log_path)},
            )
        )
        # Leave the item pending so that the restart runs it again
        child.current = None
        child.item_started = None

    def _timed_out(self, child: _Child) -> None:
        self.results.append(
            Result.item_result(
                child.current,
                Status.TIMEOUT,
                child.backend,
                message='The item did not finish within '
                f'{self.options.item_timeout:g} s and the process was '
                'killed.',
                duration_s=self._item_duration(child),
                details={'log_tail': log_tail(child.log_path)},
            )
        )
        if child.current in child.pending:
            child.pending.remove(child.current)
        child.current = None
        child.item_started = None

    def _init_timed_out(self, child: _Child) -> None:
        self.results.append(
            Result.backend_result(
                child.backend,
                Status.TIMEOUT,
                message='The backend did not initialize within '
                f'{self.options.init_timeout:g} s and the process was '
                'killed.',
                duration_s=self.clock() - child.started,
                details={'log_tail': log_tail(child.log_path)},
            )
        )

    def _mark_unavailable(
        self, backend: str, items: list[str] | None, reason: str
    ) -> None:
        items = list(items or [])
        self.results.append(
            Result.backend_result(
                backend,
                Status.UNAVAILABLE,
                message=f'{reason}; {len(items)} item(s) not run',
                details={'items': items},
            )
        )
        for item in items:
            self.results.append(
                Result.item_result(
                    item, Status.UNAVAILABLE, backend, message='not run: ' + reason
                )
            )

    def _abort(self, plans: list[BackendPlan], remaining=None) -> None:
        for plan in plans:
            items = list(remaining) if remaining is not None else list(plan.items or [])
            self.results.append(
                Result.backend_result(
                    plan.backend,
                    Status.ABORTED,
                    message='cancelled by the user',
                    details={'items': items},
                )
            )

    def _item_duration(self, child: _Child) -> float | None:
        if child.item_started is None:
            return None
        return self.clock() - child.item_started
