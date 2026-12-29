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

Reports for the system diagnostics.

Three formats over the same `Result` list:

- JSON: the full machine-readable result, for attaching to a bug report.
- Markdown: for pasting in the forum. A summary, the system info, an
  items x backends matrix, the display verdicts, and the details of every
  non-passing cell in collapsible blocks.
- Plain text: for the terminal. The same structure, ASCII only, with an
  ASCII fallback when the terminal cannot encode the symbols.

The raw timestamps of the display measurement are not included; the
statistics are (see `timing.analyze_flip_timing`). Nothing here imports Qt
or a backend.
"""

from __future__ import annotations

import json
from typing import Any

from libopensesame.diagnostics import sysinfo
from libopensesame.diagnostics.model import Kind, Result, Status
from libopensesame.diagnostics.timing import FlipClass

#: Matrix symbols (Markdown). `SKIPPED` and `ABORTED` are not failures, so
#: they get a neutral symbol.
SYMBOLS = {
    Status.PASSED: '✅',
    Status.EXCEPTION: '❌',
    Status.CRASHED: '💀',
    Status.TIMEOUT: '⏱️',
    Status.SKIPPED: '⏭️',
    Status.UNAVAILABLE: '⚠️',
    Status.ABORTED: '🛑',
}

#: ASCII fallback for terminals that cannot encode the symbols.
ASCII_SYMBOLS = {
    Status.PASSED: 'OK',
    Status.EXCEPTION: 'FAIL',
    Status.CRASHED: 'CRASH',
    Status.TIMEOUT: 'TIMEOUT',
    Status.SKIPPED: 'SKIP',
    Status.UNAVAILABLE: 'UNAVAIL',
    Status.ABORTED: 'ABORT',
}

#: How many bytes of a log tail go into a report.
LOG_TAIL_CHARS = 2000

#: The verdict level of a display result, and its symbol.
VERDICT_SYMBOLS = {'ok': '✅', 'warning': '⚠️', 'error': '❌'}
VERDICT_ASCII = {'ok': 'OK', 'warning': 'WARN', 'error': 'FAIL'}


class AsciiOnly:
    """A string wrapper whose `encode` falls back to ASCII labels.

    Used to decide whether the terminal can show the symbols: a plain
    `str.encode` with `errors='strict'` on the symbol set.
    """

    @staticmethod
    def needed(stream=None) -> bool:
        """Whether `stream` cannot encode the matrix symbols.

        Parameters
        ----------
        stream : file-like, optional
            Defaults to `sys.stdout`.

        Returns
        -------
        bool
        """
        import sys

        stream = stream or sys.stdout
        encoding = getattr(stream, 'encoding', None) or 'utf-8'
        try:
            ''.join(SYMBOLS.values()).encode(encoding)
        except (LookupError, UnicodeEncodeError):
            return True
        return False


def _truncate(text: str | None, size: int = LOG_TAIL_CHARS) -> str:
    if not text:
        return ''
    if len(text) <= size:
        return text
    return text[:size] + f'\n… ({len(text) - size} more characters)'


def _cell(results: list[Result], backend: str, item: str) -> Result | None:
    for result in results:
        if (
            result.kind == Kind.ITEM
            and result.backend == backend
            and result.item == item
        ):
            return result
    return None


def _items(results: list[Result]) -> list[str]:
    seen: list[str] = []
    for result in results:
        if result.kind == Kind.ITEM and result.item and result.item not in seen:
            seen.append(result.item)
    return seen


def _backends(results: list[Result]) -> list[str]:
    seen: list[str] = []
    for result in results:
        if result.backend and result.backend not in seen:
            seen.append(result.backend)
    return seen


def _backend_status(results: list[Result], backend: str) -> Status | None:
    """The worst backend-level status for `backend`, or None."""
    statuses = [
        r.status for r in results if r.kind == Kind.BACKEND and r.backend == backend
    ]
    for status in (
        Status.UNAVAILABLE,
        Status.TIMEOUT,
        Status.CRASHED,
        Status.EXCEPTION,
        Status.ABORTED,
    ):
        if status in statuses:
            return status
    return Status.PASSED if Status.PASSED in statuses else None


def summary(results: list[Result]) -> dict[str, Any]:
    """The headline numbers.

    Parameters
    ----------
    results : list of Result

    Returns
    -------
    dict
        `passed`, `failed`, `skipped`, `aborted`, `display` (a list of
        `(backend, level, text)` tuples), `failed_items` (a list of
        `(item, backend, status)` tuples).
    """
    passed = failed = skipped = aborted = 0
    failed_items = []
    display = []
    for result in results:
        if result.kind == Kind.DISPLAY:
            level = result.details.get('verdict')
            if level:
                display.append((result.backend, level, result.message))
            elif result.status not in (Status.PASSED, Status.ABORTED):
                display.append((result.backend, 'error', result.message))
            continue
        if result.kind == Kind.BACKEND:
            continue
        if result.status == Status.PASSED:
            passed += 1
        elif result.status == Status.SKIPPED:
            skipped += 1
        elif result.status == Status.ABORTED:
            aborted += 1
        else:
            failed += 1
            failed_items.append((result.item, result.backend, result.status))
    return {
        'passed': passed,
        'failed': failed,
        'skipped': skipped,
        'aborted': aborted,
        'display': display,
        'failed_items': failed_items,
    }


def to_json(results: list[Result], system_info: dict | None = None) -> str:
    """The full report as a JSON string.

    Parameters
    ----------
    results : list of Result
    system_info : dict, optional
        As returned by `sysinfo.collect()`. Collected when omitted.

    Returns
    -------
    str
    """
    return json.dumps(
        {
            'schema': 1,
            'system': system_info if system_info is not None else sysinfo.collect(),
            'summary': summary(results),
            'results': [r.to_dict() for r in results],
        },
        indent=2,
        ensure_ascii=False,
        default=str,
    )


def to_markdown(results: list[Result], system_info: dict | None = None) -> str:
    """The report as Markdown, for pasting in the forum.

    Parameters
    ----------
    results : list of Result
    system_info : dict, optional
        As returned by `sysinfo.collect()`.

    Returns
    -------
    str
    """
    info = system_info if system_info is not None else sysinfo.collect()
    s = summary(results)
    out: list[str] = []
    out.append('# OpenSesame system diagnostics\n')
    headline = (
        f'{s["passed"]} passed, {s["failed"]} failed, '
        f'{s["skipped"]} skipped, {s["aborted"]} aborted'
    )
    display_summary = ', '.join(
        f'{backend}: {VERDICT_SYMBOLS.get(level, "")} {level}'
        for backend, level, _ in s['display']
    )
    out.append(
        f'**{headline}**'
        + (f' · display: {display_summary}' if display_summary else '')
        + '\n'
    )
    # System information
    out.append('## System\n')
    out.append(
        f'- OpenSesame {info.get("opensesame_version")} '
        f'({info.get("opensesame_codename")})'
    )
    out.append(
        f'- Python {info.get("python_version")} ({info.get("python_implementation")})'
    )
    out.append(f'- {info.get("os")}, {info.get("architecture")}')
    if info.get('session_type'):
        out.append(f'- Session type: {info.get("session_type")}')
    packages = ', '.join(
        f'{name} {version}' for name, version in info.get('packages', {}).items()
    )
    out.append(f'- Packages: {packages}')
    env = info.get('environment', {})
    if env:
        out.append('- Environment: ' + ', '.join(f'{k}={v}' for k, v in env.items()))
    out.append('')
    # Items x backends matrix
    items = _items(results)
    backends = _backends(results)
    if items:
        out.append('## Items\n')
        out.append('| Item | ' + ' | '.join(backends) + ' |')
        out.append('|---|' + '---|' * len(backends))
        for item in items:
            cells = []
            for backend in backends:
                result = _cell(results, backend, item)
                cells.append(SYMBOLS[result.status] if result else '')
            out.append(f'| `{item}` | ' + ' | '.join(cells) + ' |')
        out.append('')
        out.append(
            'Legend: ✅ passed · ❌ exception · 💀 crashed · '
            '⏱️ timeout · ⏭️ skipped · ⚠️ unavailable · 🛑 aborted\n'
        )
    # Display verdicts
    if s['display']:
        out.append('## Display\n')
        for backend, level, text in s['display']:
            symbol = VERDICT_SYMBOLS.get(level, '')
            out.append(f'- **{backend}**: {symbol} {text}')
        for result in results:
            if result.kind == Kind.DISPLAY and result.details:
                stats = {
                    k: result.details[k]
                    for k in (
                        'flip',
                        'refresh_hz',
                        'median_interval_ms',
                        'show_ratio',
                        'fraction_regular',
                        'fraction_dropped',
                        'n_frames',
                        'requested_size',
                        'surface_size',
                        'driver',
                    )
                    if k in result.details
                }
                if stats:
                    out.append(
                        f'  - {result.backend}: '
                        + ', '.join(f'{k}={v}' for k, v in stats.items())
                    )
        out.append('')
    # Details of everything that did not pass
    out.append(_details_section(results))
    return '\n'.join(out)


def _details_section(results: list[Result]) -> str:
    out: list[str] = []
    for result in results:
        if result.status == Status.PASSED and not result.warnings and not result.note:
            continue
        if result.kind == Kind.BACKEND and result.status == Status.PASSED:
            continue
        title = f'{result.backend or "-"} / {result.item or result.kind.value}'
        symbol = SYMBOLS.get(result.status, '')
        out.append(
            f'<details><summary>{symbol} {title}: '
            f'{result.status.value}'
            + (f' — {result.message}' if result.message else '')
            + '</summary>\n'
        )
        if result.note:
            out.append(f'Note: {result.note}\n')
        if result.exception:
            out.append(
                f'Exception: `{result.exception.get("type")}`: '
                f'{result.exception.get("msg")}\n'
            )
        if result.warnings:
            out.append('Warnings:\n')
            for warning in result.warnings:
                out.append(f'- {warning}')
            out.append('')
        if result.traceback:
            out.append(f'Traceback:\n```\n{_truncate(result.traceback)}\n```\n')
        log_tail = result.details.get('log_tail')
        if log_tail:
            out.append(f'Log tail:\n```\n{_truncate(log_tail)}\n```\n')
        out.append('</details>\n')
    if out:
        return '## Details\n\n' + '\n'.join(out)
    return ''


def to_text(
    results: list[Result],
    system_info: dict | None = None,
    ascii_only: bool | None = None,
) -> str:
    """The report as plain text, for the terminal.

    Parameters
    ----------
    results : list of Result
    system_info : dict, optional
        As returned by `sysinfo.collect()`.
    ascii_only : bool, optional
        Force ASCII labels. Defaults to whether `sys.stdout` cannot encode
        the symbols.

    Returns
    -------
    str
    """
    if ascii_only is None:
        ascii_only = AsciiOnly.needed()
    symbols = ASCII_SYMBOLS if ascii_only else SYMBOLS
    info = system_info if system_info is not None else sysinfo.collect()
    s = summary(results)
    out: list[str] = []
    out.append('OpenSesame system diagnostics')
    out.append('=' * 28)
    out.append(
        f'{s["passed"]} passed, {s["failed"]} failed, '
        f'{s["skipped"]} skipped, {s["aborted"]} aborted'
    )
    if s['display']:
        for backend, level, text in s['display']:
            mark = VERDICT_ASCII[level] if ascii_only else VERDICT_SYMBOLS[level]
            out.append(f'display {backend}: {mark} {text}')
    out.append('')
    out.append(
        f'System: OpenSesame {info.get("opensesame_version")} '
        f'({info.get("opensesame_codename")}), '
        f'Python {info.get("python_version")}, '
        f'{info.get("os")}, {info.get("architecture")}'
    )
    if info.get('session_type'):
        out.append(f'Session type: {info.get("session_type")}')
    packages = ', '.join(
        f'{name} {version}' for name, version in info.get('packages', {}).items()
    )
    out.append(f'Packages: {packages}')
    env = info.get('environment', {})
    if env:
        out.append('Environment: ' + ', '.join(f'{k}={v}' for k, v in env.items()))
    out.append('')
    items = _items(results)
    backends = _backends(results)
    if items:
        # Column widths
        widths = [max(len(ASCII_SYMBOLS[s]) for s in Status) for _ in backends]
        item_width = max([len(i) for i in items] + [4])
        header = (
            'Item'.ljust(item_width)
            + '  '
            + '  '.join(b[:w].ljust(w) for b, w in zip(backends, widths, strict=False))
        )
        out.append(header)
        out.append('-' * len(header))
        for item in items:
            cells = []
            for backend in backends:
                result = _cell(results, backend, item)
                cells.append(symbols[result.status] if result else '')
            out.append(
                item.ljust(item_width)
                + '  '
                + '  '.join(c.ljust(w) for c, w in zip(cells, widths, strict=False))
            )
        out.append('')
        legend = ' · '.join(
            f'{ASCII_SYMBOLS[status]} {status.value.lower()}' for status in Status
        )
        out.append(f'Legend: {legend}')
        out.append('')
    if s['display']:
        for backend, level, text in s['display']:
            mark = VERDICT_ASCII[level] if ascii_only else VERDICT_SYMBOLS[level]
            out.append(f'Display {backend}: {mark}')
            out.append(f'  {text}')
        for result in results:
            if result.kind == Kind.DISPLAY and result.details:
                stats = {
                    k: result.details[k]
                    for k in (
                        'flip',
                        'refresh_hz',
                        'median_interval_ms',
                        'show_ratio',
                        'fraction_regular',
                        'fraction_dropped',
                        'n_frames',
                        'requested_size',
                        'driver',
                    )
                    if k in result.details
                }
                if stats:
                    out.append(
                        f'  {result.backend}: '
                        + ', '.join(f'{k}={v}' for k, v in stats.items())
                    )
        out.append('')
    for result in results:
        if (
            result.status == Status.PASSED
            and not result.warnings
            and result.note is None
        ):
            continue
        if result.kind == Kind.BACKEND and result.status == Status.PASSED:
            continue
        title = f'{result.backend or "-"} / {result.item or result.kind.value}'
        out.append(
            f'{symbols.get(result.status, "")} {title}: '
            f'{result.status.value}'
            + (f' — {result.message}' if result.message else '')
        )
        if result.note:
            out.append(f'  Note: {result.note}')
        if result.exception:
            out.append(
                f'  Exception: {result.exception.get("type")}: '
                f'{result.exception.get("msg")}'
            )
        for warning in result.warnings:
            out.append(f'  Warning: {warning}')
        if result.traceback:
            out.append('  Traceback:')
            for line in _truncate(result.traceback).splitlines():
                out.append(f'    {line}')
        log_tail = result.details.get('log_tail')
        if log_tail:
            out.append('  Log tail:')
            for line in _truncate(log_tail).splitlines():
                out.append(f'    {line}')
    return '\n'.join(out) + '\n'


def flip_summary(stats: dict) -> str:
    """A one-line description of a display measurement.

    Parameters
    ----------
    stats : dict
        As returned by `timing.analyze_flip_timing`.

    Returns
    -------
    str
    """
    try:
        flip = FlipClass(stats.get('flip'))
    except ValueError:
        flip = FlipClass.INCONCLUSIVE
    return (
        f'{flip.value}, {stats.get("refresh_hz", float("nan")):.2f} Hz, '
        f'show ratio {stats.get("show_ratio", float("nan")):.2f}'
    )
