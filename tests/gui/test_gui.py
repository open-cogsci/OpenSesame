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


class check_gui(unittest.TestCase):

    """Checks that the OpenSesame graphical user interface (see conftest.py
    for how it is started offscreen) comes up with the default experiment
    loaded.
    """
    def runTest(self):

        print('Checking the graphical user interface offscreen ...')
        # Extensions that make background network connections or produce
        # asynchronous output must not have been built (see conftest.py).
        extension_names = {
            ext.name() for ext in self.win.extension_manager._extensions
        }
        self.assertTrue({'Analytics', 'Updater', 'Sigmund'}.isdisjoint(
            extension_names), extension_names)
        self.assertTrue(self.win.isVisible())
        self.assertIn('OpenSesame', self.win.windowTitle())
        # The default experiment template should have been loaded, just like
        # during a regular startup.
        self.assertGreater(len(self.win.experiment.items), 0)
        print('Main window created with %d items'
            % len(self.win.experiment.items))


if __name__ == '__main__':
    unittest.main()
