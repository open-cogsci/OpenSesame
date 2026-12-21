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
import os
import unittest
from unittest import mock


class check_webbrowser(unittest.TestCase):
    """Tests the command handling of the embedded browser, in particular the
    `help extension <name>` and `help plugin <name>` commands, which used to
    raise a NameError because the folder variable was never assigned.

    The main window is the offscreen window shared by all GUI tests; see
    conftest.py.
    """

    def _browser(self):
        from libqtopensesame.widgets.webbrowser import Webbrowser

        return Webbrowser(self.win)

    def test_help_plugin(self):
        """`help plugin <name>` should load the plugin's markdown file from
        the plugin folder."""
        browser = self._browser()
        plugin_manager = self.win.experiment._plugin_manager
        name = next(iter(plugin_manager._plugins))
        folder = plugin_manager[name].folder
        with mock.patch.object(browser, 'load') as load:
            browser.command('opensesame://help.plugin.%s' % name)
        load.assert_called_once_with(os.path.join(folder, name + '.md'))

    def test_help_extension(self):
        """`help extension <name>` should load the extension's markdown file
        from the extension folder."""
        browser = self._browser()
        extensions = [
            ext for ext in self.win.extension_manager._extensions
            if getattr(ext, 'extension_folder', None)
        ]
        if not extensions:
            self.skipTest('No built extensions available')
        ext = extensions[0]
        name = ext.name()
        with mock.patch.object(browser, 'load') as load:
            browser.command('opensesame://help.extension.%s' % name)
        load.assert_called_once_with(
            os.path.join(ext.extension_folder, name + '.md'))

    def test_help_topic(self):
        """`help <topic>` should open the corresponding help page through the
        tab widget."""
        browser = self._browser()
        with mock.patch.object(
                self.win.ui.tabwidget, 'open_help') as open_help:
            browser.command('opensesame://help.getting_started')
        open_help.assert_called_once_with('getting_started')


if __name__ == '__main__':
    unittest.main()
