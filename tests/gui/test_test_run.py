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

import faulthandler
import os
from pathlib import Path
import signal
import time
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

# Dump the stacks of all threads to stderr on SIGUSR1, to see where a run
# that does not end is stuck (kill -USR1 <pid of pytest>).
faulthandler.register(signal.SIGUSR1, all_threads=True)

# A minimal experiment that waits for a key press, collects a keyboard
# response, and logs. With a real keyboard this never finishes on its own;
# a test run emulates the responses.
PASS_SCRIPT = """
define sequence experiment
\trun welcome always
\trun response always
\trun logger always

define sketchpad welcome
\tset duration "keypress"
\tdraw textline 0 0 "Hello" center=1 color=white

define keyboard_response response
\tset timeout "infinite"

define logger logger
\tlog
"""

CRASH_SCRIPT = """
define sequence experiment
\trun crash always

define inline_script crash
\t___run__
\traise ValueError('deliberate crash')
\t__end__
"""

HANG_SCRIPT = """
define sequence experiment
\trun hang always

define inline_script hang
\t___run__
\twhile True:
\t\tclock.sleep(100)
\t__end__
"""


FORMS_SCRIPT = """
define sequence experiment
\trun text_display always
\trun text_input always
\trun check_text always
\trun multiple_choice always
\trun check_multiple always
\trun consent always
\trun check_consent always

define form_text_display text_display

define form_text_input text_input

define inline_script check_text
\t___run__
\tassert var.response == 'test'
\tassert var.form_response == 'test'
\t__end__

define form_multiple_choice multiple_choice
\tset allow_multiple "no"
\tset advance_immediately "yes"

define inline_script check_multiple
\t___run__
\tassert var.response == 'Yes'
\tassert var.form_response == 'Yes'
\t__end__

define form_consent consent

define inline_script check_consent
\t___run__
\tassert var.accept_status == 'yes'
\tassert var.checkbox_status == 'I have read and understood the information shown above'
\tassert var.form_response == 'Participate!'
\t__end__
"""


def _wait(app, future, timeout=90, label=''):
    """Waits for a Future while the GUI event loop runs, as the test_run tool
    does from the agent thread. Fails (rather than hangs) when the run does
    not report back within `timeout` seconds."""
    deadline = time.monotonic() + timeout
    while not future.done():
        app.processEvents()
        if time.monotonic() > deadline:
            raise TimeoutError(
                'the test run (%s) did not end within %s s' % (label, timeout)
            )
        time.sleep(0.01)
    return future.result()


class check_test_run(unittest.TestCase):
    """Runs run_test() of the jupyter_console extension against a real
    experiment kernel, offscreen.
    """

    def _run(self, script, label='', **kwargs):
        print('  test run: %s ...' % label, flush=True)
        win = self.win
        win.regenerate(script)
        print('  regenerated', flush=True)
        ext = win.extension_manager['JupyterConsole']
        tab_count = ext._jupyter_console.tab_widget.count()
        original_add_tab = ext._add_experiment_tab

        def add_tab_and_check_environment(*args, **kwds):
            tab = original_add_tab(*args, **kwds)
            if tab is not None and kwds.get('test_run'):
                # Check while the kernel is still idle, before _start_run()
                # sends the setup and experiment cells. Querying after
                # run_test() returns would race a fast experiment.
                self._check_kernel_environment(ext, tab)
            return tab

        ext._add_experiment_tab = add_tab_and_check_environment
        try:
            future = ext.run_test(**kwargs)
        finally:
            ext._add_experiment_tab = original_add_tab
        state = ext._test_run
        workdir = state['workdir'] if state is not None else None
        tab = state['tab'] if state is not None else None
        print('  started', flush=True)
        result = _wait(self.app, future, label=label)
        print('  result: %s' % result['status'], flush=True)
        # The Future is resolved only after test-run resources are gone.
        self.assertIsNone(ext._test_run)
        self.assertEqual(ext._jupyter_console.tab_widget.count(), tab_count)
        if workdir is not None:
            self.assertFalse(os.path.exists(workdir), workdir)
        if tab is not None:
            self.assertEqual(ext._jupyter_console.tab_widget.indexOf(tab), -1)
        return result

    def _check_kernel_environment(self, ext, tab):
        """Fails clearly if the kernel uses stale installed OpenSesame copies.

        The backends are new source files, so a stale openexp otherwise fails
        later with a misleading ModuleNotFoundError during the experiment.
        """
        import openexp
        import libopensesame

        manager = tab.kernel_manager
        self.assertEqual(manager.kernel_name, ext._kernel_spec['kernel_name'])
        self.assertTrue(
            manager.kernel_spec.resource_dir.startswith(
                ext._kernel_spec['temporary_spec_dir']
            )
        )
        expression = (
            "dict(openexp=__import__('openexp').__file__, "
            "libopensesame=__import__('libopensesame').__file__, "
            "keyboard=__import__('importlib').import_module("
            "'openexp._keyboard.auto_response').__file__, "
            "mouse=__import__('importlib').import_module("
            "'openexp._mouse.auto_response').__file__)"
        )
        origins = tab.query_json(expression, timeout=20)
        self.assertIsInstance(origins, dict, origins)
        expected = {
            'openexp': openexp.__file__,
            'libopensesame': libopensesame.__file__,
            'keyboard': str(
                Path(openexp.__file__).parent / '_keyboard' / 'auto_response.py'
            ),
            'mouse': str(Path(openexp.__file__).parent / '_mouse' / 'auto_response.py'),
        }
        self.assertEqual(
            origins, expected, f'actual={origins!r}\nexpected={expected!r}'
        )

    def runTest(self):
        print(
            'Checking test runs through the jupyter_console extension ...', flush=True
        )
        # A passing run: emulated responses, no user interaction.
        result = self._run(PASS_SCRIPT, label='pass', log=True)
        self.assertEqual(result['status'], 'PASSED', result)
        self.assertTrue(result['auto_response'])
        self.assertIsNotNone(result['duration_s'])
        self.assertIsNone(result['exception'])
        self.assertIn('response', result['variables'], result['variables'])
        self.assertIn('log.csv', result['log'])
        # The logfile records its path, which must be in the temporary folder
        # created for the test run.
        self.assertIn('opensesame_test_run_', result['log'])
        # The GUI is enabled again and no experiment is running.
        ext = self.win.extension_manager['JupyterConsole']
        self.assertIsNone(ext._experiment_tab)
        print('  pass run checked', flush=True)
        # Standard forms complete with deterministic, appropriate input.
        result = self._run(
            FORMS_SCRIPT,
            label='forms',
            variables=['response', 'accept_status', 'checkbox_status', 'form_response'],
        )
        self.assertEqual(result['status'], 'PASSED', result)
        self.assertEqual(result['variables']['response'], 'Yes')
        self.assertEqual(result['variables']['accept_status'], 'yes')
        self.assertEqual(result['variables']['form_response'], 'Participate!')
        print('  forms checked', flush=True)
        # A crashing experiment reports the exception, item and phase.
        result = self._run(CRASH_SCRIPT, label='crash')
        self.assertEqual(result['status'], 'CRASHED', result)
        self.assertEqual(result['exception']['type'], 'ValueError')
        self.assertEqual(result['exception']['item'], 'crash')
        self.assertEqual(result['exception']['phase'], 'run')
        self.assertIn('deliberate crash', result['traceback'])
        print('  crash run checked', flush=True)
        # A hanging experiment is stopped by the watchdog.
        t0 = time.monotonic()
        result = self._run(HANG_SCRIPT, label='hang', timeout_s=3)
        self.assertEqual(result['status'], 'TIMED_OUT', result)
        self.assertLess(time.monotonic() - t0, 60)
        print('  hang run checked', flush=True)
        # A forced stop shuts down the kernel on a worker thread. Result
        # delivery waits for that worker and for removal of the tab.
        win = self.win
        win.regenerate(HANG_SCRIPT)
        ext = win.extension_manager['JupyterConsole']
        tab_count = ext._jupyter_console.tab_widget.count()
        future = ext.run_test(timeout_s=60)
        state = ext._test_run
        workdir, tab = state['workdir'], state['tab']
        ext._restart_kernel(tab)
        result = _wait(self.app, future, label='forced stop')
        self.assertEqual(result['status'], 'ABORTED', result)
        self.assertIsNone(ext._test_run)
        self.assertFalse(os.path.exists(workdir), workdir)
        self.assertEqual(ext._jupyter_console.tab_widget.count(), tab_count)
        self.assertEqual(ext._jupyter_console.tab_widget.indexOf(tab), -1)
        print('  forced stop checked', flush=True)
        # A second call while a run is in progress is refused.
        win = self.win
        win.regenerate(PASS_SCRIPT)
        ext = win.extension_manager['JupyterConsole']
        future = ext.run_test()
        with self.assertRaises(RuntimeError):
            ext.run_test()
        result = _wait(self.app, future, label='second')
        self.assertEqual(result['status'], 'PASSED', result)
        self.assertIsNone(ext._test_run)
        print('  concurrent run refused', flush=True)


if __name__ == '__main__':
    unittest.main()
