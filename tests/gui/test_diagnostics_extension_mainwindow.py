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


def _qt_app():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _start_logger():
    """BaseExtension logs while it is constructed; the real application
    starts the logger at import, the tests have to do it explicitly."""
    from libopensesame.oslogging import oslogger

    if not oslogger.started:
        oslogger.start('test_system_diagnostics')


class CheckDiagnosticsExtensionInMainWindow(unittest.TestCase):

    """
    desc:
        Starts the real main window offscreen and checks that the
        system-diagnostics extension installs a Tools-menu entry, and that
        activating it adds the diagnostics widget to the main tab widget.
        This is the end-to-end check of the extension wiring; the widget
        itself is covered by the lightweight tests in
        CheckDiagnosticsWidget.
    """

    @classmethod
    def setUpClass(cls):
        import os
        import sys
        from pathlib import Path

        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX', '1')
        os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu')
        import libqtopensesame
        from openexp import resources

        resources.add_resource_folder(
            Path(libqtopensesame.__file__).parent / 'resources')
        try:
            from qtpy import QtWebEngineWidgets  # noqa: F401
        except ImportError:
            pass
        # The code editor's worker pool is not needed and can keep the
        # process alive at exit.
        try:
            from pyqt_code_editor.worker import manager as worker_manager

            worker_manager.start_worker_pool = lambda: None
        except ImportError:
            pass
        from libqtopensesame.misc.config import cfg

        cfg.register('plugin_enabled_analytics', True)
        cfg.plugin_enabled_analytics = False
        argv = ['opensesame', '--start-clean']
        cls._old_argv = sys.argv[:]
        sys.argv = argv[:]
        cls.app = _qt_app()
        _start_logger()
        from libqtopensesame.qtopensesame import QtOpenSesame

        cls.win = QtOpenSesame(cls.app)
        cls.win.resume_init()
        cls.win.restore_window_state()
        cls.win.show()
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls):
        import sys

        if getattr(cls, 'win', None) is not None:
            # Close through the regular close event, but do not save the
            # configuration, so that the test does not touch the settings
            # of the user who runs it.
            cls.win.save_state = lambda *args, **kwds: None
            cls.win.close()
            cls.win = None
        sys.argv = cls._old_argv

    def _tools_actions(self):
        """The actions of the Tools menu, by text."""
        menubar = self.win.menuBar()
        for action in menubar.actions():
            menu = action.menu()
            if menu is not None and menu.title().replace('&', '') == 'Tools':
                return {a.text().replace('&', ''): a for a in menu.actions()}
        return {}

    def test_extension_is_built(self):
        """The extension is among the built extensions of the main window."""
        names = [ext.name() for ext in self.win.extension_manager._extensions]
        # Extension names are CamelCase, after the class
        self.assertIn('SystemDiagnostics', names)

    def test_tools_menu_has_entry(self):
        """The extension installs a 'System diagnostics' action in the Tools
        menu. Triggering it adds the diagnostics widget as a new tab, and
        triggering it again switches to that tab instead of adding a second
        one."""
        actions = self._tools_actions()
        self.assertIn('System diagnostics', actions)
        before = self.win.tabwidget.count()
        actions['System diagnostics'].trigger()
        self.app.processEvents()
        self.assertEqual(self.win.tabwidget.count(), before + 1)
        # The new tab holds the diagnostics widget
        index = self.win.tabwidget.currentIndex()
        widget = self.win.tabwidget.widget(index)
        from opensesame_extensions.core.system_diagnostics.system_diagnostics \
            import DiagnosticsWidget

        self.assertIsInstance(widget, DiagnosticsWidget)
        # Activating again switches to the existing tab rather than adding
        # a second one
        actions['System diagnostics'].trigger()
        self.app.processEvents()
        self.assertEqual(self.win.tabwidget.count(), before + 1)


if __name__ == '__main__':
    unittest.main()
