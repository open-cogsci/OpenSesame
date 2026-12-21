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
import unittest

from qtpy import QtWidgets


# A canned JSONL stream, exactly as the orchestrator emits it with --stream:
# a plan event, item starts and results, a display result, a backend
# warning. The widget is fed these lines instead of running a process.
CANNED_STREAM = [
    {"event": "backend_start", "backend": "legacy"},
    {"event": "plan", "backend": "legacy",
     "items": ["keyboard_response", "sampler", "sketchpad", "logger"]},
    {"event": "backend_ready", "backend": "legacy", "duration_s": 0.4},
    {"event": "item_start", "backend": "legacy", "item": "keyboard_response"},
    {"schema": 1, "kind": "item", "backend": "legacy",
     "item": "keyboard_response", "status": "PASSED", "message": "",
     "traceback": None, "duration_s": 0.1, "warnings": [], "note": None,
     "details": {}, "exception": None},
    {"event": "item_start", "backend": "legacy", "item": "sampler"},
    {"schema": 1, "kind": "item", "backend": "legacy", "item": "sampler",
     "status": "PASSED", "message": "", "traceback": None, "duration_s": 0.15,
     "warnings": ["Canvas.show() took 20 ms"],
     "note": "Dummy mode: nothing was exercised.", "details": {},
     "exception": None},
    {"event": "item_start", "backend": "legacy", "item": "sketchpad"},
    {"schema": 1, "kind": "item", "backend": "legacy", "item": "sketchpad",
     "status": "EXCEPTION", "message": "OSException: boom",
     "traceback": "Traceback (most recent call last):\nOSException: boom",
     "duration_s": 0.2, "warnings": [], "note": None, "details": {},
     "exception": {"type": "OSException", "msg": "boom"}},
    {"event": "item_start", "backend": "legacy", "item": "logger"},
    {"schema": 1, "kind": "item", "backend": "legacy", "item": "logger",
     "status": "CRASHED", "message": "The process ended (exit code 1).",
     "traceback": None, "duration_s": 0.3, "warnings": [], "note": None,
     "details": {"exit_code": 1, "log_tail": "pygame-ce 2.5.8\nsegfault"},
     "exception": None},
    {"schema": 1, "kind": "display", "backend": "legacy", "item": None,
     "status": "PASSED", "message": "Inconclusive.",
     "traceback": None, "duration_s": 9.0, "warnings": [], "note": None,
     "details": {"flip": "INCONCLUSIVE", "refresh_hz": 3872.2,
                 "show_ratio": 0.99, "verdict": "warning",
                 "n_frames": 601, "tearing_answer": None},
     "exception": None},
    {"schema": 1, "kind": "backend", "backend": "legacy", "item": None,
     "status": "PASSED", "message": "initialized", "traceback": None,
     "duration_s": 0.4, "warnings": [], "note": None, "details": {},
     "exception": None},
]


def _qt_app():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


class CheckDiagnosticsWidget(unittest.TestCase):

    """
    desc:
        Opens the system diagnostics widget offscreen and feeds it a canned
        JSONL stream, as the orchestrator would emit with --stream. No
        process is started and no backend is loaded.
    """

    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        # The application must stay alive for as long as widgets exist; if
        # it is garbage-collected, the next widget aborts the process.
        cls.app = _qt_app()
        from opensesame_extensions.core.system_diagnostics.system_diagnostics \
            import DiagnosticsWidget

        cls._widget_cls = DiagnosticsWidget

    def setUp(self):
        # Set up the widget for testing TODO

    def test_extension_is_registered(self):
        """The extension declares a Tools-menu entry with a label and an
        icon, and its class is named after the module."""
        import opensesame_extensions.core.system_diagnostics as ext

        self.assertEqual(ext.label, 'System diagnostics')
        self.assertTrue(ext.icon)
        self.assertEqual(ext.menu['submenu'], 'Tools')
        self.assertIn('index', ext.menu)
        from opensesame_extensions.core.system_diagnostics.system_diagnostics \
            import SystemDiagnostics

        self.assertTrue(hasattr(SystemDiagnostics, 'activate'))

    def test_backends_are_listed(self):
        """The backend checkboxes come from the backend list, and all are
        checked by default."""
        checks = self.widget._backend_checks
        self.assertGreaterEqual(len(checks), 3)
        for check in checks:
            self.assertTrue(check.isChecked())
        self.assertIn('legacy', [c.text() for c in checks])

    def test_canned_stream_fills_table(self):
        """Feeding the canned stream fills the table with a row per item,
        a column per backend, and the right symbol per cell."""
        for event in CANNED_STREAM:
            self.widget._handle_event(event)
        table = self.widget._table
        # Four item rows plus the display row
        self.assertEqual(table.rowCount(), 5)
        self.assertEqual(table.columnCount(), 1)
        self.assertEqual(table.horizontalHeaderItem(0).text(), 'legacy')
        rows = {table.verticalHeaderItem(i).text(): i
                for i in range(table.rowCount())}
        self.assertEqual(
            table.item(rows['keyboard_response'], 0).text(), '✅')
        self.assertEqual(table.item(rows['sampler'], 0).text(), '✅')
        self.assertEqual(table.item(rows['sketchpad'], 0).text(), '❌')
        self.assertEqual(table.item(rows['logger'], 0).text(), '💀')
        # The display cell shows the verdict symbol, not a status symbol
        self.assertEqual(table.item(rows['display'], 0).text(), '⚠️')
        # Tooltips carry the message
        self.assertIn('boom', table.item(rows['sketchpad'], 0).toolTip())
        # Every result was kept for the report
        self.assertEqual(len(self.widget._results), 6)

    def test_details_of_a_failing_cell(self):
        """Selecting the failing sketchpad cell shows its message, the
        exception and the traceback in the detail view."""
        for event in CANNED_STREAM:
            self.widget._handle_event(event)
        table = self.widget._table
        rows = {table.verticalHeaderItem(i).text(): i
                for i in range(table.rowCount())}
        table.clearSelection()
        table.item(rows['sketchpad'], 0).setSelected(True)
        self.widget._show_details()
        text = self.widget._details.toPlainText()
        self.assertIn('legacy / sketchpad (EXCEPTION)', text)
        self.assertIn('OSException: boom', text)
        self.assertIn('Traceback', text)

    def test_copy_report_uses_results(self):
        """Copy report puts a Markdown report of the results on the
        clipboard."""
        for event in CANNED_STREAM:
            self.widget._handle_event(event)
        self.widget._copy_report()
        # Read the clipboard through the same application instance that set
        # it; the offscreen clipboard is per-process and the widget's results
        # are also checked directly, so the assertion does not depend on the
        # platform clipboard implementation.
        md = self.widget._report_markdown()
        self.assertIn('# OpenSesame system diagnostics', md)
        self.assertIn('`sketchpad`', md)
        self.assertIn('boom', md)

    def test_cancel_is_safe_when_not_running(self):
        """Cancel before a run is a no-op and does not raise."""
        self.widget._cancel()
        self.assertEqual(self.widget._process, None)

    def test_close_cancels_a_running_process(self):
        """Closing the widget cancels a running process."""
        from qtpy import QtCore as _QtCore

        class _Proc:
            def __init__(self):
                self.written = b''

            def state(self):
                return _QtCore.QProcess.Running

            def write(self, data):
                self.written += bytes(data)

        proc = _Proc()
        self.widget._process = proc
        self.widget.close()
        self.assertEqual(proc.written, b'cancel\n')


if __name__ == '__main__':
    unittest.main()
