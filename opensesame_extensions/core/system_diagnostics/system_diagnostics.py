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

System diagnostics dialog: runs the diagnostics CLI in a subprocess and
shows the results as they arrive.

The dialog never touches the user's experiment or settings. It starts
`python -m libopensesame.diagnostics --stream ...` with `QProcess`, parses
the JSONL events on stdout, and fills the table, the progress bar and the
detail view. Cancelling writes `cancel` to the process's stdin, which the
orchestrator honours on every platform.
"""

import json
import sys

from libopensesame.diagnostics.model import Kind, Result, Status
from libqtopensesame.extensions import BaseExtension
from libopensesame.oslogging import oslogger
from qtpy import QtCore, QtGui, QtWidgets
from libqtopensesame.misc.translate import translation_context

_ = translation_context('system_diagnostics', category='extension')

# The symbols shown in the table cells, and the colours that go with them.
CELL_SYMBOLS = {
    Status.PASSED: '✅',
    Status.EXCEPTION: '❌',
    Status.CRASHED: '💀',
    Status.TIMEOUT: '⏱️',
    Status.SKIPPED: '⏭️',
    Status.UNAVAILABLE: '⚠️',
    Status.ABORTED: '🛑',
}
CELL_COLORS = {
    Status.PASSED: '#2e7d32',
    Status.EXCEPTION: '#c62828',
    Status.CRASHED: '#6a1b9a',
    Status.TIMEOUT: '#ef6c00',
    Status.SKIPPED: '#607d8b',
    Status.UNAVAILABLE: '#b71c1c',
    Status.ABORTED: '#455a64',
}
VERDICT_SYMBOLS = {'ok': '✅', 'warning': '⚠️', 'error': '❌'}

# The photosensitivity warning that precedes the display check.
# Translatable literals must stay on one line, otherwise the translation
# pipeline (translation_tools/collect-translatables.py) does not see them.
PHOTOSENSITIVITY_WARNING = _(
    'The display check shows a bar that moves fast and may flicker. If you are photosensitive, do not run it. Press Escape at any time to stop.'
)


class DiagnosticsWidget(QtWidgets.QWidget):
    """The system diagnostics window."""

    cancelled = QtCore.Signal()

    def __init__(self, main_window, parent=None):
        super().__init__(main_window)
        self._process = None
        self._results: list[Result] = []
        self._backend_cols: dict[str, int] = {}
        self._item_rows: dict[str, int] = {}
        self._inflight: dict[tuple[str, str], str] = {}
        self._build_ui()
        self._fill_backend_boxes()

    # -- UI --------------------------------------------------------------- #

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        # Controls
        controls = QtWidgets.QHBoxLayout()
        self._btn_items = QtWidgets.QPushButton(_('Run item diagnostics'))
        self._btn_items.clicked.connect(self._run_items)
        controls.addWidget(self._btn_items)
        self._btn_display = QtWidgets.QPushButton(_('Run display diagnostics'))
        self._btn_display.clicked.connect(self._run_display)
        controls.addWidget(self._btn_display)
        self._btn_cancel = QtWidgets.QPushButton(_('Cancel'))
        self._btn_cancel.setEnabled(False)
        self._btn_cancel.clicked.connect(self._cancel)
        controls.addWidget(self._btn_cancel)
        controls.addStretch(1)
        self._backends_widget = QtWidgets.QWidget()
        self._backends_layout = QtWidgets.QHBoxLayout(self._backends_widget)
        self._backends_layout.setContentsMargins(0, 0, 0, 0)
        controls.addWidget(QtWidgets.QLabel(_('Backends:')))
        controls.addWidget(self._backends_widget)
        layout.addLayout(controls)
        # Status line + progress
        self._status = QtWidgets.QLabel(_('Ready.'))
        layout.addWidget(self._status)
        # Results table
        self._table = QtWidgets.QTableWidget()
        self._table.setEditTriggers(QtWidgets.QTableWidget.NoEditTriggers)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.setAlternatingRowColors(True)
        self._table.itemSelectionChanged.connect(self._show_details)
        layout.addWidget(self._table, stretch=1)
        # Details
        self._details = QtWidgets.QPlainTextEdit()
        self._details.setReadOnly(True)
        self._details.setMaximumHeight(180)
        layout.addWidget(self._details)
        # Report buttons
        reports = QtWidgets.QHBoxLayout()
        self._btn_copy = QtWidgets.QPushButton(_('Copy report to clipboard'))
        self._btn_copy.clicked.connect(self._copy_report)
        self._btn_copy.setEnabled(False)
        reports.addWidget(self._btn_copy)
        self._btn_save = QtWidgets.QPushButton(_('Save report…'))
        self._btn_save.clicked.connect(self._save_report)
        self._btn_save.setEnabled(False)
        reports.addWidget(self._btn_save)
        reports.addStretch(1)
        layout.addLayout(reports)

    def _fill_backend_boxes(self):
        """Fills the backend checkboxes from `--list`, without running
        anything."""
        from libopensesame.diagnostics import discovery

        try:
            names = discovery.backend_names()
        except Exception as e:  # noqa: BLE001
            oslogger.warning(f'could not list backends: {e}')
            names = []
        for name in names:
            check = QtWidgets.QCheckBox(name)
            check.setChecked(True)
            self._backends_layout.addWidget(check)
        self._backend_checks = self._backends_widget.findChildren(QtWidgets.QCheckBox)

    # -- Running ---------------------------------------------------------- #

    def selected_backends(self) -> list[str]:
        return [c.text() for c in self._backend_checks if c.isChecked()]

    def _run_items(self):
        backends = self.selected_backends()
        if not backends:
            return
        self._start(
            [
                'items',
                '--backends',
                ','.join(backends),
                '--item-timeout',
                '20',
            ]
        )

    def _run_display(self):
        backends = self.selected_backends()
        if not backends:
            return
        answer = QtWidgets.QMessageBox.question(
            self,
            _('Run display diagnostics?'),
            PHOTOSENSITIVITY_WARNING,
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        if answer != QtWidgets.QMessageBox.Yes:
            return
        self._start(
            [
                'display',
                '--backends',
                ','.join(backends),
            ]
        )

    def _start(self, args: list[str]) -> None:
        self._reset()
        self._btn_items.setEnabled(False)
        self._btn_display.setEnabled(False)
        self._btn_cancel.setEnabled(True)
        self._btn_copy.setEnabled(False)
        self._btn_save.setEnabled(False)
        self._status.setText(
            _(
                'Running… Windows may be open and close during testing. Follow the instructions on the screen.'
            )
        )
        env = self._child_environment()
        self._process = QtCore.QProcess(self)
        self._process.setProcessEnvironment(env)
        # The orchestrator reads `cancel` from stdin; keep stdin open.
        self._process.start(
            sys.executable, ['-m', 'libopensesame.diagnostics', '--stream'] + args
        )
        self._process.readyReadStandardOutput.connect(self._read_stdout)
        self._process.finished.connect(self._finished)
        self._process.errorOccurred.connect(self._process_error)
        self._stdout_buffer = bytearray()

    def _child_environment(self) -> QtCore.QProcessEnvironment:
        """The environment for the child, mirroring the orchestrator's own
        `child_environment()`: this interpreter's extra `sys.path` entries
        go into `PYTHONPATH`, so that a source checkout works."""
        from libopensesame.diagnostics.orchestrator import child_environment

        env = QtCore.QProcessEnvironment()
        for key, value in child_environment().items():
            env.insert(key, value)
        return env

    def _reset(self) -> None:
        self._results = []
        self._backend_cols = {}
        self._item_rows = {}
        self._inflight = {}
        self._table.clear()
        self._table.setRowCount(0)
        self._table.setColumnCount(0)
        self._details.clear()

    def _cancel(self) -> None:
        if (
            self._process is not None
            and self._process.state() != QtCore.QProcess.NotRunning
        ):
            self._process.write(b'cancel\n')
            self._status.setText(_('Cancelling…'))

    def _process_error(self, error) -> None:
        if error == QtCore.QProcess.FailedToStart:
            self._status.setText(_('Failed to start the diagnostics process.'))
            self._set_running(False)

    # -- Events from the child -------------------------------------------- #

    def _read_stdout(self) -> None:
        self._stdout_buffer.extend(self._process.readAllStandardOutput())
        while True:
            i = self._stdout_buffer.find(b'\n')
            if i < 0:
                break
            line = bytes(self._stdout_buffer[:i]).decode('utf-8', 'replace')
            del self._stdout_buffer[: i + 1]
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                oslogger.debug(f'non-JSON on diagnostics stdout: {line!r}')
                continue
            try:
                self._handle_event(event)
            except Exception as e:  # noqa: BLE001
                oslogger.warning(f'could not handle diagnostics event: {e}')

    def _handle_event(self, event: dict) -> None:
        if 'event' in event:
            kind = event['event']
            if kind == 'item_start':
                self._status.setText(
                    _('Running %(backend)s / %(item)s…')
                    % {
                        'backend': event.get('backend', ''),
                        'item': event.get('item', ''),
                    }
                )
                self._mark_inflight(event.get('backend'), event.get('item'))
            elif kind == 'plan':
                self._plan(event.get('backend'), event.get('items', []))
            elif kind == 'backend_ready':
                self._mark_backend(event.get('backend'), Status.PASSED)
            return
        # A result
        try:
            result = Result.from_dict(event)
        except Exception:  # noqa: BLE001
            return
        self._results.append(result)
        if result.kind == Kind.ITEM:
            self._set_cell(
                result.backend, result.item, result.status, message=result.message
            )
        elif result.kind == Kind.BACKEND:
            if result.status != Status.PASSED or result.message not in (
                'initialized',
                None,
                '',
            ):
                self._set_cell(
                    result.backend, None, result.status, message=result.message
                )
        elif result.kind == Kind.DISPLAY:
            self._set_cell(
                result.backend,
                'display',
                result.status,
                message=result.message,
                verdict=result.details.get('verdict'),
            )

    def _plan(self, backend: str | None, items: list[str]) -> None:
        if backend is None:
            return
        self._ensure_backend_column(backend)
        for item in items:
            self._ensure_row(item)

    def _mark_inflight(self, backend: str | None, item: str | None) -> None:
        if item is None:
            return
        self._ensure_row(item)
        if backend is not None:
            self._ensure_backend_column(backend)
            self._set_cell_text(backend, item, '…')

    def _mark_backend(self, backend: str | None, status: Status) -> None:
        if backend is not None:
            self._ensure_backend_column(backend)

    # -- Table ------------------------------------------------------------ #

    def _ensure_backend_column(self, backend: str) -> int:
        if backend in self._backend_cols:
            return self._backend_cols[backend]
        col = self._table.columnCount()
        self._table.insertColumn(col)
        self._table.setHorizontalHeaderItem(col, QtWidgets.QTableWidgetItem(backend))
        self._backend_cols[backend] = col
        # Existing rows get an empty cell in the new column
        for row in range(self._table.rowCount()):
            self._table.setItem(row, col, QtWidgets.QTableWidgetItem(''))
        return col

    def _ensure_row(self, item: str) -> int:
        if item in self._item_rows:
            return self._item_rows[item]
        row = self._table.rowCount()
        self._table.insertRow(row)
        self._table.setVerticalHeaderItem(row, QtWidgets.QTableWidgetItem(item))
        self._item_rows[item] = row
        for col in range(self._table.columnCount()):
            self._table.setItem(row, col, QtWidgets.QTableWidgetItem(''))
        return row

    def _set_cell(
        self,
        backend: str | None,
        item: str | None,
        status: Status,
        message: str = '',
        verdict: str | None = None,
    ) -> None:
        if item is not None:
            self._ensure_row(item)
        if backend is not None:
            self._ensure_backend_column(backend)
        if item is None or backend is None:
            return
        text = CELL_SYMBOLS.get(status, status.value)
        if verdict:
            text = VERDICT_SYMBOLS.get(verdict, '')
        self._set_cell_text(
            backend, item, text, color=CELL_COLORS.get(status), message=message
        )

    def _set_cell_text(
        self,
        backend: str,
        item: str,
        text: str,
        color: str | None = None,
        message: str = '',
    ) -> None:
        if item not in self._item_rows or backend not in self._backend_cols:
            return
        table_item = self._table.item(
            self._item_rows[item], self._backend_cols[backend]
        )
        if table_item is None:
            table_item = QtWidgets.QTableWidgetItem()
            self._table.setItem(
                self._item_rows[item], self._backend_cols[backend], table_item
            )
        table_item.setText(text)
        table_item.setTextAlignment(QtCore.Qt.AlignCenter)
        if color:
            table_item.setForeground(QtGui.QBrush(QtGui.QColor(color)))
        if message:
            table_item.setToolTip(message)
        self._table.resizeColumnsToContents()

    def _set_running(self, running: bool) -> None:
        self._btn_items.setEnabled(not running)
        self._btn_display.setEnabled(not running)
        self._btn_cancel.setEnabled(running)

    def _finished(self, code, status) -> None:
        self._read_stdout()
        self._set_running(False)
        self._btn_copy.setEnabled(True)
        self._btn_save.setEnabled(True)
        if code == 0:
            self._status.setText(_('Done. All tests were successful.'))
        elif code == 1:
            self._status.setText(_('Done. Some problems occurred.'))
        else:
            self._status.setText(_('The diagnostics ended with exit code %d.') % code)

    # -- Details and reports ---------------------------------------------- #

    def _show_details(self) -> None:
        rows = {i.row() for i in self._table.selectedIndexes()}
        result_by_pos = {}
        for result in self._results:
            key = (result.backend or '', result.item or '')
            result_by_pos.setdefault(key, result)
        lines = []
        for row in rows:
            item = self._table.verticalHeaderItem(row)
            item_name = item.text() if item else None
            for backend, col in self._backend_cols.items():
                if col not in {i.column() for i in self._table.selectedIndexes()}:
                    continue
                result = result_by_pos.get((backend, item_name or ''))
                if result is None:
                    continue
                lines.append(
                    f'== {backend} / {result.item or result.kind.value} '
                    f'({result.status.value})'
                )
                if result.message:
                    lines.append(result.message)
                if result.note:
                    lines.append(f'Note: {result.note}')
                for warning in result.warnings:
                    lines.append(f'Warning: {warning}')
                if result.traceback:
                    lines.append(result.traceback)
                log_tail = result.details.get('log_tail')
                if log_tail:
                    lines.append(f'Log tail:\n{log_tail}')
        self._details.setPlainText('\n'.join(lines))

    def _report_markdown(self) -> str:
        """The Markdown report of the results collected so far."""
        from libopensesame.diagnostics import report

        return report.to_markdown(self._results)

    def _copy_report(self) -> None:
        QtWidgets.QApplication.clipboard().setText(self._report_markdown())

    def _save_report(self) -> None:
        from libopensesame.diagnostics import report

        path, _filter = QtWidgets.QFileDialog.getSaveFileName(
            self,
            _('Save report'),
            'diagnostics.md',
            _('Markdown (*.md);;JSON (*.json);;Text (*.txt)'),
        )
        if not path:
            return
        if path.endswith('.json'):
            text = report.to_json(self._results)
        elif path.endswith('.txt'):
            text = report.to_text(self._results, ascii_only=True)
        else:
            text = report.to_markdown(self._results)
        with open(path, 'w', encoding='utf-8') as fd:
            fd.write(text)


class SystemDiagnostics(BaseExtension):
    """The Tools-menu entry that opens the diagnostics widget."""

    def activate(self):
        widget = DiagnosticsWidget(self.main_window)
        self.tabwidget.add(widget, icon=self.icon(), name=_('System diagnostics'))
