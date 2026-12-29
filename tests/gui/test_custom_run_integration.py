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
from unittest.mock import patch

from libopensesame.exceptions import UserAborted

RUN_SETTINGS = {
    'fullscreen': False,
    'subject_nr': 999,
    'logfile': '/tmp/opensesame-handler-test.csv',
}


class check_experiment_run_handler(unittest.TestCase):
    """Tests custom execution against the real offscreen main window."""

    def test_osweb_handler_bypasses_jupyter_console(self):
        manager = self.win.extension_manager
        if 'experiment_run_handler' not in manager.provides:
            self.skipTest('The installed OSWeb extension has no run handler')
        osweb = manager['Oswebext']
        self.win.experiment.var.canvas_backend = 'osweb'
        jupyter = manager['JupyterConsole']
        dock = jupyter._jupyter_console
        tab_count = dock.tab_widget.count()
        error = UserAborted('Experiment started in external browser')

        # Use the real provider registration and provider method. Only the
        # browser launcher itself is replaced, so no HTML or browser is needed.
        with (
            patch.object(osweb, 'event_osweb_run', return_value=error) as handler,
            patch.object(manager, 'fire', wraps=manager.fire) as fire,
            patch(
                'libqtopensesame.qtopensesame.get_experiment_settings',
                return_value=RUN_SETTINGS,
            ),
        ):
            self.assertEqual(manager.provide('experiment_run_handler'), handler)
            self.win.run_experiment(quick=True)

        handler.assert_called_once_with(**RUN_SETTINGS)
        self.assertEqual(dock.tab_widget.count(), tab_count)
        self.assertIsNone(jupyter._experiment_tab)
        self.assertFalse(
            any(
                call.args == ('run_experiment_in_jupyter',)
                for call in fire.call_args_list
            )
        )
        self.assertTrue(
            any(
                call.args == ('end_experiment',) and call.kwargs == {'ret_val': error}
                for call in fire.call_args_list
            )
        )
        # The synchronous handler must not leave the real GUI disabled.
        self.assertTrue(self.win.centralWidget().isEnabled())
        self.assertFalse(self.win.block_close_event)

    def test_non_osweb_experiment_uses_jupyter_console(self):
        manager = self.win.extension_manager
        jupyter = manager['JupyterConsole']
        self.assertNotEqual(self.win.experiment.var.canvas_backend, 'osweb')

        # Replace only the asynchronous entry point. The real provider must
        # decline the default experiment, allowing the normal event dispatch.
        try:
            with patch.object(
                jupyter, 'event_run_experiment_in_jupyter'
            ) as run_jupyter:
                self.win.run_experiment(quick=True)
            run_jupyter.assert_called_once_with(quick=True)
        finally:
            # The mocked asynchronous entry point does not re-enable the GUI.
            self.win.enable(True)


if __name__ == '__main__':
    unittest.main()
