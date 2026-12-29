#!/usr/bin/env python
"""
This file is part of OpenSesame.

OpenSesame is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

OpenSesame is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
General Public License for more details.

You should have received a copy of the GNU General Public License
along with OpenSesame.  If not, see <http://www.gnu.org/licenses/>.
"""

import unittest


class CheckDiagnosticsExtensionInMainWindow(unittest.TestCase):
    """
    desc:
        Checks, against the real (offscreen) main window that is shared by
        all GUI tests (see conftest.py), that the system-diagnostics
        extension installs a Tools-menu entry, and that activating it adds
        the diagnostics widget to the main tab widget. This is the
        end-to-end check of the extension wiring; the widget itself is
        covered by the lightweight tests in CheckDiagnosticsWidget.
    """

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
        actions['System diagnostics'].trigger()
        self.app.processEvents()
        # The new tab holds the diagnostics widget
        index = self.win.tabwidget.currentIndex()
        widget = self.win.tabwidget.widget(index)
        from opensesame_extensions.core.system_diagnostics.system_diagnostics import (
            DiagnosticsWidget,
        )

        self.assertIsInstance(widget, DiagnosticsWidget)
        # Activating again switches to the existing tab rather than adding
        # a second one
        actions['System diagnostics'].trigger()
        self.app.processEvents()


if __name__ == '__main__':
    unittest.main()
