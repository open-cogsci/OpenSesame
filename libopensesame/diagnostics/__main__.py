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

Command-line interface for the system diagnostics.

    python -m libopensesame.diagnostics [items|display|all] [options]
    opensesame-diagnostics [items|display|all] [options]

Exit codes: 0 when everything that ran passed (skips are allowed), 1 when
at least one thing failed, 2 on a usage error.

The orchestrator's stdout is clean: it carries only the JSONL event stream
when `--stream` is set. Children write their results to files and their
stdout and stderr to logs.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile

from libopensesame.diagnostics import discovery, report, sysinfo
from libopensesame.diagnostics.model import Kind, Result, Status
from libopensesame.diagnostics.orchestrator import (
    BackendPlan,
    Orchestrator,
    OrchestratorOptions,
)

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2

ITEM_HARNESS = 'libopensesame.diagnostics.item_harness'
DISPLAY_HARNESS = 'libopensesame.diagnostics.display_harness'


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parses the command line.

    Parameters
    ----------
    argv : list of str, optional
        Defaults to `sys.argv[1:]`.

    Returns
    -------
    argparse.Namespace
    """
    parser = argparse.ArgumentParser(
        prog='opensesame-diagnostics',
        description='Runs system diagnostics on this system: every item on '
        'every backend, and a display timing check.',
    )
    parser.add_argument(
        'what',
        nargs='?',
        choices=['items', 'display', 'all'],
        default='all',
        help='What to run (default: all)',
    )
    parser.add_argument(
        '--backends',
        default='',
        help='Comma-separated backend names. Default: all known backends.',
    )
    parser.add_argument(
        '--item-types',
        default='',
        help='Comma-separated item types. Default: all that opt in.',
    )
    parser.add_argument(
        '--item-timeout',
        type=float,
        default=20.0,
        help='Watchdog per item in seconds (default: 20)',
    )
    parser.add_argument(
        '--init-timeout',
        type=float,
        default=120.0,
        help='Watchdog for backend initialization in seconds (default: 120)',
    )
    parser.add_argument(
        '--fullscreen',
        action='store_true',
        help='Run the item diagnostics fullscreen as well',
    )
    parser.add_argument(
        '--no-interactive',
        action='store_true',
        help='Display: measure timing only, skip the prompts',
    )
    parser.add_argument('--json', metavar='PATH', help='Write the JSON report')
    parser.add_argument('--markdown', metavar='PATH', help='Write the Markdown report')
    parser.add_argument('--text', metavar='PATH', help='Write the plain-text report')
    parser.add_argument(
        '--stream',
        action='store_true',
        help='Emit every event as JSON Lines on stdout (used by the GUI)',
    )
    parser.add_argument(
        '--keep',
        action='store_true',
        help='Keep the temporary folder and print its path',
    )
    parser.add_argument(
        '--list',
        action='store_true',
        help='List the known backends and opted-in items, and exit',
    )
    parser.add_argument(
        '--ascii',
        action='store_true',
        help='Use ASCII labels instead of symbols in the text report',
    )
    return parser.parse_args(argv)


def list_output() -> str:
    """The `--list` output: backends and opted-in items.

    Returns
    -------
    str
    """
    d = discovery.discover()
    out = [f'Backends: {", ".join(d["backends"])}', 'Items:']
    for item in d['items']:
        line = f'  {item["item_type"]}'
        if item['variables']:
            line += f'  {item["variables"]}'
        if item['inherited']:
            line += '  (inherited)'
        out.append(line)
    if d['problems']:
        out.append('Not available:')
        for problem in d['problems']:
            out.append(f'  {problem["item_type"]}: {problem["message"]}')
    if d['excluded']:
        out.append(
            f'Not run (need a fixture or are containers): {", ".join(d["excluded"])}'
        )
    return '\n'.join(out) + '\n'


def build_plans(
    args: argparse.Namespace, available: list[str] | None = None
) -> list[BackendPlan]:
    """The plans for a run.

    Parameters
    ----------
    args : argparse.Namespace
    args : argparse.Namespace
        The parsed command line.
    available : list of str, optional
        The backends to use when `--backends` is not given. Defaults to
        every known backend.

    Returns
    -------
    list of BackendPlan
    """
    backends = (
        [b for b in args.backends.split(',') if b]
        if args.backends
        else (available if available is not None else discovery.backend_names())
    )
    plans: list[BackendPlan] = []
    if args.what in ('items', 'all'):
        for backend in backends:
            plans.append(
                BackendPlan(
                    backend=backend,
                    items=[t for t in args.item_types.split(',') if t] or None,
                )
            )
    if args.what in ('display', 'all'):
        for backend in backends:
            plans.append(
                BackendPlan(
                    backend=backend,
                    harness=DISPLAY_HARNESS,
                    interactive=not args.no_interactive,
                )
            )
    return plans


def run(args: argparse.Namespace) -> int:
    """Runs the diagnostics and writes the reports.

    Parameters
    ----------
    args : argparse.Namespace
        The parsed command line.

    Returns
    -------
    int
        The exit code.
    """
    if args.list:
        sys.stdout.write(list_output())
        return EXIT_OK
    workdir = tempfile.mkdtemp(prefix='opensesame-diagnostics-')
    stream = (
        (lambda event: sys.stdout.write(json_dumps(event) + '\n'))
        if args.stream
        else None
    )
    options = OrchestratorOptions(
        workdir=workdir,
        item_timeout=args.item_timeout,
        init_timeout=args.init_timeout,
        stream=stream,
    )
    orchestrator = Orchestrator(options)
    plans = build_plans(args)
    try:
        results = orchestrator.run(plans, stdin=sys.stdin)
    except KeyboardInterrupt:
        results = orchestrator.results
    finally:
        if not args.keep:
            shutil.rmtree(workdir, ignore_errors=True)
        else:
            print(f'Temporary folder: {workdir}', file=sys.stderr)
    system_info = sysinfo.collect()
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as fd:
            fd.write(report.to_json(results, system_info))
    if args.markdown:
        with open(args.markdown, 'w', encoding='utf-8') as fd:
            fd.write(report.to_markdown(results, system_info))
    if args.text:
        with open(args.text, 'w', encoding='utf-8') as fd:
            fd.write(report.to_text(results, system_info, ascii_only=args.ascii))
    if not args.stream:
        sys.stdout.write(report.to_text(results, system_info, ascii_only=args.ascii))
    return EXIT_FAILED if orchestrator.failed() else EXIT_OK


def json_dumps(obj) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False, default=str)


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Parameters
    ----------
    argv : list of str, optional
        Defaults to `sys.argv[1:]`.

    Returns
    -------
    int
        The exit code.
    """
    args = parse_args(argv)
    try:
        return run(args)
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
