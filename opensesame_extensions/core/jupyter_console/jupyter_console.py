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

from libqtopensesame.misc.config import cfg
from libqtopensesame.extensions import BaseExtension
from libopensesame.oslogging import oslogger
from libopensesame.exceptions import OSException, UserKilled
from qtpy.QtWidgets import QShortcut
from qtpy.QtCore import Qt, QTimer, QObject, Signal, Slot
from qtpy.QtGui import QKeySequence
from libqtopensesame.misc.translate import translation_context
from libqtopensesame.misc.experiment_settings import (
    get_experiment_settings,
)
from pyqt_code_editor.components.jupyter_console import JupyterConsole as JupyterDock
from pyqt_code_editor.components.jupyter_console import kernel_installer
from pyqt_code_editor.components.workspace_explorer import WorkspaceExplorer
import concurrent.futures
import os
import shutil
import sys
import tempfile
import threading
import time

_ = translation_context('JupyterConsole', category='extension')

# The first cell of an experiment run. It stores the experiment definition
# and the run settings in the kernel without showing a 50 KB string literal
# in the console: it is executed silently.
SETUP_CELL = """def _describe_test_run_exception(e):
    # Inline scripts wrap the original exception in PythonError. Report the
    # root cause to the test-run caller, but retain the item and phase of the
    # OpenSesame exception, which the root cause usually does not have.
    from libopensesame.experiment_result import describe_exception
    outer = describe_exception(e)
    cause = e
    seen = set()
    while id(cause) not in seen:
        seen.add(id(cause))
        next_cause = cause.__cause__ or cause.__context__
        if next_cause is None:
            break
        cause = next_cause
    description = describe_exception(cause)
    for attr in ('item', 'phase'):
        if attr not in description and attr in outer:
            description[attr] = outer[attr]
    return description


def run_experiment():
    # Everything that can fail is inside the try block, so that the outcome
    # of the run is always recorded in _experiment_result. exp.end() already
    # syncs the workspace one last time; the sync here also covers a run that
    # ended with an exception.
    global _experiment_result, _experiment, _test_run_exception
    _experiment_result = None
    _test_run_exception = None
    _experiment_setup = _experiment
    try:
        import signal
        # The kernel process inherits SIGINT-related state from the process
        # that launched it, and backends (pygame among them) may install
        # their own SIGINT handling. A keyboard interrupt from the GUI is
        # a plain SIGINT, so make sure that it raises KeyboardInterrupt in
        # the thread that runs this cell, for the whole duration of the
        # run. ipykernel does this for every cell, but a backend that is
        # initialized during the cell can undo it.
        signal.signal(signal.SIGINT, signal.default_int_handler)
        from libopensesame.experiment_result import describe_exception
        from libopensesame.experiment import Experiment as RuntimeExperiment
        exp = RuntimeExperiment(
            string=_experiment['script'],
            pool_folder=_experiment['pool_folder'],
            experiment_path=_experiment['experiment_path'],
            fullscreen=_experiment['fullscreen'],
            subject_nr=_experiment['subject_nr'],
            logfile=_experiment['logfile'],
        )
        del _experiment
        if _experiment_setup.get('_test_run'):
            # A test run: emulated responses, see TEST_RUN_SETUP.
            exec(_experiment_setup['_test_run'])
        exp.run()
        win, clock, log = exp.window, exp.clock, exp.log
    except BaseException as e:
        # The traceback is kept for the test_run tool, which reports where an
        # exception came from. It is unused for a regular run.
        global _experiment_traceback
        import traceback
        _experiment_traceback = traceback.format_exc()
        # A KeyboardInterrupt is the user pressing Stop in the GUI. Turn it
        # into a UserAborted, which is shown as a message rather than as a
        # traceback, and record the outcome as usual.
        from libopensesame.exceptions import UserAborted
        if isinstance(e, KeyboardInterrupt):
            e = UserAborted('The experiment was aborted')
            _experiment_result = describe_exception(e)
            if _experiment_setup.get('_test_run'):
                _test_run_exception = describe_exception(e)
            raise e from None
        _experiment_result = describe_exception(e)
        if _experiment_setup.get('_test_run'):
            _test_run_exception = _describe_test_run_exception(e)
        raise
    finally:
        # Experiment.run() ends the experiment itself, also when it was
        # interrupted or raised: it closes the display and the sound, and
        # stops the heartbeat. That only leaves the case where the
        # Experiment object could not even be built, in which case there
        # is nothing to clean up either. The sync here is a safety net for
        # a run that ended before exp.end() could do the final sync.
        if 'exp' in locals():
            exp.running = False
            if exp.heartbeat is not None:
                exp.heartbeat.stop()
                exp.heartbeat = None
            exp.sync_workspace(final=True)
            exp.end()
            
_experiment = %r            
"""

# The cell that starts the experiment. It is shown in the console, so it
# reads as a plain script. The experiment is built from the script that the
# setup cell stored and run. Whatever happens, the heartbeat is stopped and
# the workspace is synced into the user namespace one last time; the
# outcome is kept in _experiment_result for the GUI to pick up.
START_CELL = 'run_experiment()'

# The name under which the outcome of a run is kept in the kernel: None, or
# a description of the exception (see libopensesame.experiment_result).
RESULT_NAME = '_experiment_result'

# The name under which the traceback of a failed run is kept in the kernel.
TRACEBACK_NAME = '_experiment_traceback'

# The root-cause exception description of a test run, stored in the kernel.
TEST_RUN_EXCEPTION_NAME = '_test_run_exception'

# The default timeout of a test run, in seconds, and its maximum.
TEST_RUN_TIMEOUT = 60
TEST_RUN_MAX_TIMEOUT = 600

# How much of the console output and the logfile of a test run is returned,
# in characters. The head and the tail are kept, because a traceback is at
# the end and the context is at the start.
TEST_RUN_OUTPUT_LIMIT = 8000

# The code that a test run executes (see run_test) right before the
# experiment is run. A test run emulates all keyboard and mouse responses, so
# that the experiment runs without a user: the auto_response backends are
# selected through the experiment variables (see
# openexp._keyboard.auto_response), and items that need hardware are
# switched to dummy mode. The code is executed with exec() inside the body of
# run_experiment(), where `exp` is the experiment that is about to run, and
# must therefore not be indented.
TEST_RUN_SETUP = """exp.var.keyboard_backend = 'auto_response'
exp.var.mouse_backend = 'auto_response'
exp.auto_response = True
for _name in list(exp.items):
    if exp.items[_name].item_type in ('joystick', 'srbox'):
        exp.items[_name].var._dummy = 'yes'
"""


class _TestRunCleanupDispatcher(QObject):
    """Delivers test-run cleanup completion from a worker to the GUI thread.
    BaseExtension itself is not a QObject, so the Qt receiver lives here.
    """

    kernel_shutdown = Signal(object)

    def __init__(self, callback):
        super().__init__()
        self._callback = callback
        self.kernel_shutdown.connect(self._dispatch)

    @Slot(object)
    def _dispatch(self, state):
        self._callback(state)


class JupyterConsole(BaseExtension):
    """The Jupyter console dock, the workspace explorer, and the execution of
    experiments. See dev_docs/jupyter_experiment_execution_plan.md.
    """

    def event_startup(self):
        self._experiment_tab = None
        self._last_experiment_tab = None
        self._experiment_msg_id = None
        self._finish_notified = False
        self._stop_timer = None
        self._kernel_error = None
        self._kernel_spec = None
        self._kernel_ready = threading.Event()
        # Bookkeeping of test runs and their asynchronous cleanup (see
        # run_test). _test_run remains set until the result has been delivered
        # and the tab and temporary folder have been removed.
        self._test_run = None
        self._test_run_cleanup_thread = None
        self._closing = False
        self._test_run_dispatcher = _TestRunCleanupDispatcher(
            self._on_test_run_kernel_shutdown
        )
        self._jupyter_console = JupyterDock(
            self.main_window, start_default_kernel=False
        )
        self.main_window.addDockWidget(Qt.BottomDockWidgetArea, self._jupyter_console)
        self._workspace_explorer = WorkspaceExplorer(
            self.main_window, jupyter_console=self._jupyter_console
        )
        self.main_window.addDockWidget(Qt.RightDockWidgetArea, self._workspace_explorer)
        self._jupyter_console.workspace_updated.connect(self._workspace_explorer.update)
        # The checked state of both actions follows the actual visibility
        # of their dock, whichever way it was changed: through the action
        # itself, the dock's close button, or a restored window state.
        self._jupyter_console.visibilityChanged.connect(
            self._on_console_visibility_changed
        )
        self._workspace_explorer.visibilityChanged.connect(
            self._on_workspace_explorer_visibility_changed
        )
        # A cell of the experiment tab has finished: the signal carries the
        # msg_id of the cell, so the start cell can be recognised.
        self._jupyter_console.cell_finished.connect(self._on_cell_finished)
        # The output of a cell, which is how a test run collects the console
        # output of the experiment (see _on_execution_complete).
        self._jupyter_console.execution_complete.connect(self._on_execution_complete)
        self._add_workspace_explorer_action()
        self._set_console_visible(cfg.jupyter_visible)
        self._set_workspace_explorer_visible(cfg.workspace_explorer_visible)
        self._shortcut_focus = QShortcut(
            QKeySequence(cfg.jupyter_focus_shortcut),
            self.main_window,
            self._focus,
            context=Qt.ApplicationShortcut,
        )
        self._prepare_kernel()
        self._add_experiment_tab(title='Python')

    def event_close(self):
        """Shuts down every kernel, and removes the temporary kernelspec."""
        if self._closing:
            return
        self._closing = True
        if not hasattr(self, '_jupyter_console'):
            # Startup failed before the console was constructed.
            return
        self._kernel_ready.wait(timeout=2)
        if self._test_run_cleanup_thread is not None:
            self._test_run_cleanup_thread.join(timeout=10)
        if self._test_run is not None:
            state = self._test_run
            if state['result'] is None:
                # Do not leave an MCP caller waiting forever if the window is
                # closed during startup or result collection.
                state['result'] = {
                    'status': 'ABORTED',
                    'exception': {
                        'type': 'UserAborted',
                        'msg': 'OpenSesame was closed during the test run',
                    },
                }
            self._close_test_run_tab(state['tab'], shutdown_kernel=True)
            self._resolve_test_run()
        # event_close is also called directly by tests, which do not always
        # close the main window. Stop channels before the QApplication and its
        # ZMQ sockets are destroyed, so that the interpreter can exit cleanly.
        # Remove tabs directly: JupyterDock.close_tab() creates a replacement
        # when the last tab is closed, which would make a drain loop endless.
        dock = self._jupyter_console
        tabs = [dock.tab_widget.widget(i) for i in range(dock.tab_widget.count())]
        for tab in tabs:
            try:
                tab.shutdown_kernel()
            except Exception:  # noqa: BLE001  (the application is closing)
                oslogger.warning('Could not shut down a console kernel', exc_info=True)
            dock.tab_widget.removeTab(dock.tab_widget.indexOf(tab))
            tab.deleteLater()
        kernel_installer.remove_temporary_kernelspec(
            self._kernel_spec and self._kernel_spec['temporary_spec_dir']
        )

    # ---------------------------------------------------------------------
    # The experiment kernel
    # ---------------------------------------------------------------------
    def _prepare_kernel(self):
        """Makes the interpreter that runs OpenSesame usable as a kernel, by
        checking for ipykernel (installed if it is missing) and writing a
        kernelspec to a temporary directory. Nothing is written to the user's
        kernel directory.

        The experiment kernel runs in the same interpreter as OpenSesame
        itself, so it sees the same site-packages. What it would not see is
        anything that OpenSesame added to sys.path at run time (plug-ins,
        the folder that OpenSesame was started from), because those are not
        part of the interpreter's default path. The main process's sys.path,
        minus those default entries, is therefore passed to the kernel as
        PYTHONPATH through the kernelspec's env.
        """
        try:
            result = kernel_installer.prepare_environment(
                sys.executable, env=self._kernel_env()
            )
        except kernel_installer.KernelSetupError as e:
            oslogger.warning('Could not prepare the experiment kernel: %s', e)
            self._kernel_error = str(e)
        except Exception:  # noqa: BLE001  (reported to the user)
            oslogger.warning('Could not prepare the experiment kernel', exc_info=True)
            self._kernel_error = _('See the debug window for details.')
        else:
            self._kernel_spec = result
        finally:
            self._kernel_ready.set()

    @staticmethod
    def _kernel_env():
        """The environment for the experiment kernel: PYTHONPATH, set to the
        entries that this process added to sys.path beyond the interpreter's
        own defaults, in order, joined with os.pathsep. Returns {} if there is
        nothing to add.

        Entries are made absolute in this process. A relative entry such as
        '.' would otherwise be resolved against the experiment kernel's
        working directory, not against this process, and could select an
        unrelated or stale installed copy of OpenSesame.

        Returns
        -------
        dict
            A dict to pass as the ``env`` of the kernelspec.
        """
        import site
        import sysconfig

        # Everything that the interpreter puts on sys.path by itself. The
        # kernel runs the same interpreter, so these are added there anyway.
        default_entries = set(sysconfig.get_paths().values())
        default_entries.update(
            {
                site.getusersitepackages(),
                # The zip archive and the extension modules. The interpreter adds
                # both itself, but sysconfig does not report them; they sit next
                # to the stdlib folder.
                os.path.join(
                    os.path.dirname(sysconfig.get_path('stdlib')),
                    f'python{sys.version_info[0]}{sys.version_info[1]}.zip',
                ),
                os.path.join(sysconfig.get_path('stdlib'), 'lib-dynload'),
            }
        )
        default_entries.update(site.getsitepackages())
        # The interpreter represents the script directory/current directory
        # as an empty entry, and PYTHONPATH may contain relative entries such
        # as '.'. Both must be resolved before the environment crosses into a
        # process with a different working directory.
        default_entries = {
            os.path.realpath(entry) for entry in default_entries if entry
        }
        extra = []
        for entry in sys.path:
            entry = os.path.realpath(entry or os.curdir)
            if entry in default_entries:
                continue
            if entry not in extra:
                extra.append(entry)
        oslogger.debug('experiment kernel PYTHONPATH: %r', extra)
        if not extra:
            return {}
        return {'PYTHONPATH': os.pathsep.join(extra)}

    def _wait_for_kernel(self):
        """Waits for the kernel preparation, showing what is going on.

        Returns
        -------
        bool
            True if the kernel is ready, False if it is not (a notification
            has been shown then).
        """
        if not self._kernel_ready.wait(timeout=30):
            self.main_window.notify(
                _(
                    'The experiment could not be started, because preparing the '
                    'Python environment of OpenSesame as a kernel took too '
                    'long.'
                ),
                category='warning',
            )
            return False
        if self._kernel_error is not None:
            self.main_window.notify(
                _(
                    'The experiment could not be started, because the Python '
                    'environment of OpenSesame could not be prepared as a '
                    'kernel:\n\n%s'
                )
                % self._kernel_error,
                category='warning',
            )
            return False
        return True

    # ---------------------------------------------------------------------
    # Running experiments
    # ---------------------------------------------------------------------
    def event_run_experiment_in_jupyter(self, quick=False):
        """Runs the experiment that is open in the GUI in a new console tab,
        which has a fresh kernel.

        Parameters
        ----------
        quick : bool, optional
            Whether to use default settings for the log-file and subject
            number.
        """
        oslogger.info('run: starting')
        if self._experiment_tab is not None or self._test_run is not None:
            oslogger.warning(
                'An experiment is already running or its result '
                'is still being collected'
            )
            return
        try:
            script = self.main_window.experiment.to_string()
        except Exception as e:  # noqa: BLE001  (shown to the user)
            md = (
                _(
                    '# Error\n\nFailed to generate experiment for the '
                    'following reason:\n\n- '
                )
                + e.markdown()
            )
            self.tabwidget.open_markdown(md)
            return self._cancel()
        settings = get_experiment_settings(self.main_window, quick=quick)
        if settings is None:
            return self._cancel()
        self._start_run(settings, script=script)

    def run_test(self, timeout_s=TEST_RUN_TIMEOUT, log=False, variables=None):
        """Runs the experiment that is open in the GUI as a test run, that is,
        without any user interaction: all keyboard and mouse responses are
        emulated (see openexp._keyboard.auto_response), the experiment runs
        in a window (not fullscreen), and the logfile is written to a
        temporary folder so that the user's data is never touched. Used by
        the test_run tool of the Sigmund MCP server.

        Must be called on the GUI thread. Returns a
        `concurrent.futures.Future` that is resolved with a dict when the run
        has ended (see _collect_test_run_result), or with an `Exception` when
        the run could not be started. A second call while an experiment is
        running raises `RuntimeError`.

        Parameters
        ----------
        timeout_s : int, optional
            The maximum duration of the run, in seconds. The run is stopped
            when it takes longer.
        log : bool, optional
            Whether the logfile is read back and included in the result.
        variables : list of str, NoneType, optional
            The names of workspace variables to include in the result, or
            None for the variables that response items set.

        Returns
        -------
        concurrent.futures.Future
            Resolved with the result dict, or with an exception.
        """
        if self._experiment_tab is not None or self._test_run is not None:
            raise RuntimeError(
                'An experiment is already running or its '
                'result is still being collected'
            )
        timeout_s = max(1, min(int(timeout_s), TEST_RUN_MAX_TIMEOUT))
        workdir = tempfile.mkdtemp(prefix='opensesame_test_run_')
        settings = {
            'fullscreen': False,
            'subject_nr': 999,
            'logfile': os.path.join(workdir, 'log.csv'),
        }
        self._test_run = {
            'future': concurrent.futures.Future(),
            'timeout_s': timeout_s,
            'log': bool(log),
            'variables': list(variables) if variables else None,
            'output': [],
            'start_time': None,
            'workdir': workdir,
            'timer': None,
            'tab': None,
            'result': None,
            'cleanup_started': False,
            # Set by the watchdog (see _check_test_run_timed_out).
            'timed_out': False,
        }
        # The Future is kept here, because _start_run may end the run right
        # away (when the kernel or the console tab is not available) and
        # then clears self._test_run.
        future = self._test_run['future']
        try:
            script = self.main_window.experiment.to_string()
        except Exception as e:  # noqa: BLE001  (reported to the caller)
            self._test_run['result'] = {
                'status': 'SETUP_FAILED',
                'exception': {'type': type(e).__name__, 'msg': str(e)},
            }
            self._resolve_test_run()
            return future
        self._start_run(settings, script=script, test_run=True)
        return future

    def _start_run(self, settings, script, test_run=False):
        """The shared start of a regular run and a test run: opens the console
        tab, sends the setup cell and the start cell, and starts the watchdog
        of a test run.

        Parameters
        ----------
        settings : dict
            The run settings: fullscreen, subject_nr and logfile.
        script : str
            The experiment script.
        test_run : bool, optional
            Whether this is a test run.
        """
        if not self._wait_for_kernel():
            self._cancel()
            if test_run and self._test_run is not None:
                self._test_run['result'] = {
                    'status': 'SETUP_FAILED',
                    'exception': {'type': 'OSException', 'msg': self._kernel_error},
                }
                self._resolve_test_run()
            return
        oslogger.info('run: kernel ready, opening the console tab')
        tab = self._add_experiment_tab(test_run=test_run)
        oslogger.info('run: console tab open: %r', tab is not None)
        if tab is None:
            self.main_window.notify(
                _(
                    'The experiment could not be started: the console tab for '
                    'the experiment could not be created.'
                ),
                category='warning',
            )
            self._cancel()
            if test_run and self._test_run is not None:
                self._test_run['result'] = {'status': 'SETUP_FAILED'}
                self._resolve_test_run()
            return
        self._experiment_tab = tab
        self._finish_notified = False
        tab.change_directory(self._working_directory())
        setup = SETUP_CELL % {
            **self._setup_dict(settings, script=script),
            '_test_run': TEST_RUN_SETUP if test_run else '',
        }
        # Requests on the shell channel are executed in order, so the start
        # cell can be sent right after the setup cell.
        tab.execute_silently(setup, internal=True, hide_output=True)
        self._experiment_msg_id = tab.execute_tracked(
            START_CELL,
        )
        oslogger.info('run: start cell sent, msg_id=%r', self._experiment_msg_id)
        if test_run and self._test_run is not None:
            self._test_run['start_time'] = time.monotonic()
            # The watchdog of the test run. A regular run has no watchdog: the
            # user stops it.
            timer = QTimer(self.main_window)
            timer.setSingleShot(True)
            timer.timeout.connect(self._check_test_run_timed_out)
            self._test_run['timer'] = timer
            timer.start(self._test_run['timeout_s'] * 1000)
        self.extension_manager.fire('run_experiment', fullscreen=settings['fullscreen'])

    def _setup_dict(self, settings, script=None):
        """The dict that the setup cell stores in the kernel.

        Parameters
        ----------
        settings : dict
            The run settings.
        script : str, optional
            The experiment script, or None to generate it from the GUI
            experiment.
        """
        if script is None:
            script = self.main_window.experiment.to_string()
        return {
            'script': script,
            'pool_folder': self.main_window.experiment.pool.folder(),
            'experiment_path': self._experiment_path(),
            'fullscreen': settings['fullscreen'],
            'subject_nr': settings['subject_nr'],
            'logfile': settings['logfile'],
        }

    def _experiment_path(self):
        """The folder of the experiment (the folder it was loaded from), or
        None if the experiment has not been saved.
        """
        return self.main_window.experiment.experiment_path

    def _working_directory(self):
        """The working directory of the experiment kernel: the folder of the
        experiment, or the file pool if the experiment has not been saved.
        """
        return self._experiment_path() or self.main_window.experiment.pool.folder()

    def _add_experiment_tab(self, title=None, test_run=False):
        """Opens a new console tab with a fresh kernel, in which the
        experiment will run. A test run owns its tab and removes it later.
        """
        if title is None:
            title = self.main_window.experiment.var.title
        spec = self._kernel_spec
        tab = self._jupyter_console.add_console_tab(
            # Use the name returned by prepare_environment(), rather than a
            # hard-coded alias. In particular, KernelManager rewrites 'python'
            # to 'python3' and would bypass the temporary spec and its env.
            spec['kernel_name'],
            kernel_spec_manager=spec['kernel_spec_manager'],
            python_executable=sys.executable,
            display_name=title,
        )
        if tab is not None:
            self._set_console_visible(True)
            tab.jupyter_widget.setFocus()
            if test_run:
                self._test_run['tab'] = tab
                # The runner collects the variables it needs explicitly.
                # Automatic refreshes would leave deferred queries and timers
                # behind when this owned tab is removed.
                tab.execution_complete.disconnect(tab._on_execution_complete)
            # A kernel that dies mid-run never replies to the start cell, so
            # the run would never end. The restarter brings the kernel back
            # in the same tab; end the run when it does.
            tab.kernel_manager.kernel_restarted.connect(
                lambda: self._on_kernel_restarted(tab)
            )
        return tab

    def _on_kernel_restarted(self, tab):
        """The kernel of an experiment tab was restarted, i.e. it died (or
        was killed, see event_stop_experiment)."""
        if self._experiment_tab is tab and not self._finish_notified:
            self._finish_experiment(
                OSException(
                    _(
                        'The Python process of the experiment died '
                        'unexpectedly and was restarted.'
                    )
                )
            )

    def _cancel(self):
        """Ends a run that ended before it started."""
        self.extension_manager.fire('run_experiment_canceled')
        self.main_window.enable(True)

    def _on_cell_finished(self, msg_id, content):
        """A cell has finished in one of the console tabs. Only the start cell
        of the running experiment matters here."""
        if self._experiment_tab is None or self._experiment_msg_id is None:
            return
        if msg_id != self._experiment_msg_id:
            return
        oslogger.info('run: the start cell has finished')
        # This runs while the shell channel is being dispatched. Reading the
        # outcome means waiting for another shell reply, so it is deferred
        # by one turn of the event loop rather than nested here.
        tab = self._experiment_tab
        QTimer.singleShot(0, lambda: self._on_start_cell_finished(tab))

    def _on_execution_complete(self, output, content):
        """A cell has produced output. The output of the start cell of a test
        run is collected for the result of the run.

        Parameters
        ----------
        output : str
            The text output of the cell.
        content : dict
            The raw output parts, and the msg_id of the cell.
        """
        if self._test_run is None or self._experiment_msg_id is None:
            return
        if (
            not isinstance(content, dict)
            or content.get('msg_id') != self._experiment_msg_id
        ):
            return
        self._test_run['output'].append(output or '')

    def _on_start_cell_finished(self, tab):
        """The start cell has finished, whichever way it ended: read the
        outcome that it recorded, and end the run.
        """
        if self._experiment_tab is not tab or self._finish_notified:
            return
        from libopensesame.experiment_result import exception_from_description

        # The outcome is None when the experiment ended cleanly, and a dict
        # when it did not. It is missing when the cell never got as far as
        # recording it (or when the kernel has died), which is an error too.
        description = tab.query_json(
            f'globals().get({RESULT_NAME!r}, "missing")', timeout=10
        )
        oslogger.info('run: outcome read back: %r', description)
        if description == 'missing' or not isinstance(description, (dict, type(None))):
            ret_val = OSException(_('The experiment ended unexpectedly.'))
        else:
            ret_val = exception_from_description(description)
        self._finish_experiment(ret_val)

    def _finish_experiment(self, ret_val):
        """Ends the run. Called once per run, however the run ended: by
        completing, by an exception, by an interrupt, or by a kernel that
        was killed.
        """
        if self._finish_notified:
            return
        self._finish_notified = True
        if self._stop_timer is not None:
            self._stop_timer.stop()
            self._stop_timer = None
        tab, self._experiment_tab = self._experiment_tab, None
        self._experiment_msg_id = None
        if self._test_run is None:
            self._last_experiment_tab = tab
        oslogger.info('run: ending the run with %r', ret_val)
        # The result of a test run is collected before end_experiment fires,
        # while the kernel still holds the outcome and the variables of the
        # run.
        test_result = self._collect_test_run_result(ret_val, tab)
        self.extension_manager.fire('end_experiment', ret_val=ret_val)
        oslogger.info('run: end_experiment done')
        # The GUI was disabled when the start cell was sent (see
        # QtOpenSesame.run_experiment); the run is asynchronous, so it is
        # enabled again here.
        self.main_window.enable(True)
        oslogger.info('run: GUI re-enabled')
        is_test_run = test_result is not None
        if ret_val is None and tab is not None and not is_test_run:
            # The data files live in the kernel; after_experiment asks for
            # them through provide_jupyter_workspace_variable.
            data_files = tab.query_json('globals().get("data_files")', timeout=10)
            oslogger.info('run: data files read back: %r', data_files)
            self.extension_manager.fire(
                'process_data_files',
                data_files=data_files if isinstance(data_files, list) else [],
            )
        if tab is not None and not is_test_run:
            # The final table was published before the cell ended; this
            # refresh picks up anything the user does in the tab afterwards.
            # (While the kernel is being killed and restarted, the tab skips
            # the query itself and relinks once the new kernel is up.)
            tab.update_workspace()
        if is_test_run:
            self._finish_test_run(tab, test_result)
        oslogger.info('run: finished')

    def _finish_test_run(self, tab, result):
        """Cleans up a test run and resolves its Future with `result`.

        A forced stop needs kernel shutdown on a worker thread. Otherwise the
        tab is closed immediately. In both cases the Future is resolved only
        after the tab and temporary folder are gone, so a subsequent run starts
        with clean state.
        """
        state = self._test_run
        if state is None:
            return
        state['result'] = result
        state['tab'] = tab
        if state['cleanup_started']:
            # A forced-stop worker is already shutting down the kernel and
            # will finish cleanup through _on_test_run_kernel_shutdown().
            return
        state['cleanup_started'] = True
        self._close_test_run_tab(tab, shutdown_kernel=True)
        self._resolve_test_run()

    def _shutdown_test_run_kernel_off_thread(self, tab, state):
        """Shuts down the kernel of a forcibly stopped test run off the GUI
        thread, then asks the GUI thread to remove its tab.
        """
        try:
            if tab is not None:
                # Stop channel threads before the manager's ZMQ context is
                # destroyed. Kernel shutdown itself blocks until the process
                # and its connection resources are cleaned up.
                tab.kernel_client.stop_channels()
                tab.kernel_manager.shutdown_kernel(now=True)
        except Exception:  # noqa: BLE001  (the tab can still be removed)
            oslogger.warning('Could not shut down the test-run kernel', exc_info=True)
        self._test_run_dispatcher.kernel_shutdown.emit(state)

    def _on_test_run_kernel_shutdown(self, state):
        """Completes test-run cleanup on the GUI thread after a worker has
        shut down its kernel.
        """
        if self._test_run is not state:
            return
        self._test_run_cleanup_thread = None
        self._close_test_run_tab(state.get('tab'))
        self._resolve_test_run()

    def _close_test_run_tab(self, tab, shutdown_kernel=False):
        """Removes a test-run console tab without creating a replacement.
        The kernel is shut down first unless a cleanup worker already did so.
        """
        if tab is None:
            return
        if shutdown_kernel:
            try:
                tab.shutdown_kernel()
            except Exception:  # noqa: BLE001  (the tab can still be removed)
                oslogger.warning(
                    'Could not shut down the test-run kernel', exc_info=True
                )
        dock = self._jupyter_console
        index = dock.tab_widget.indexOf(tab)
        if index >= 0:
            dock.tab_widget.removeTab(index)
        tab.deleteLater()

    def _discard_test_run(self):
        """Drops test-run bookkeeping and removes its temporary folder."""
        state, self._test_run = self._test_run, None
        if state is None:
            return
        if state['timer'] is not None:
            state['timer'].stop()
        shutil.rmtree(state['workdir'], ignore_errors=True)

    # ---------------------------------------------------------------------
    # Test runs
    # ---------------------------------------------------------------------
    def _collect_test_run_result(self, ret_val, tab):
        """The result dict of a test run, read back from the kernel. Returns
        None when the run that ended was not a test run.

        Parameters
        ----------
        ret_val : Exception, NoneType
            The exception that ended the run, or None.
        tab : JupyterConsoleTab
            The tab in which the experiment ran.

        Returns
        -------
        dict, NoneType
        """
        if self._test_run is None:
            return None
        state = self._test_run
        if state['timer'] is not None:
            state['timer'].stop()
        import time

        duration_s = None
        if state['start_time'] is not None:
            duration_s = round(time.monotonic() - state['start_time'], 3)
        result = {
            'status': self._test_run_status(ret_val, state['timed_out']),
            'duration_s': duration_s,
            'stdout': _truncate('\n'.join(state['output'])),
            'exception': None,
            'traceback': None,
            'log': None,
            'variables': {},
            'auto_response': True,
        }
        if ret_val is not None:
            result['exception'] = {
                'type': type(ret_val).__name__,
                'msg': str(ret_val),
                'item': getattr(ret_val, 'item', None),
                'phase': getattr(ret_val, 'phase', None),
            }
        # A forced stop shuts down the kernel, so it cannot be asked for
        # anything then. The outcome of the run is still reported through
        # ret_val. An interrupt that ended the cell normally can still be
        # queried, even when the watchdog initiated the stop.
        if tab is not None and not state['cleanup_started']:
            description = tab.query_json(
                f'globals().get({TEST_RUN_EXCEPTION_NAME!r})', timeout=10
            )
            if isinstance(description, dict):
                # Unlike the GUI's reconstructed exception, this retains the
                # original exception class (for example ValueError rather
                # than the PythonError wrapper of an inline script).
                result['exception'] = {
                    key: description.get(key)
                    for key in ('type', 'msg', 'item', 'phase')
                }
            traceback_text = tab.query_json(
                f'globals().get({TRACEBACK_NAME!r})', timeout=10
            )
            if isinstance(traceback_text, str) and traceback_text:
                result['traceback'] = _truncate(traceback_text)
            result['variables'] = self._query_test_run_variables(
                tab, state['variables']
            )
        if state['log']:
            result['log'] = _truncate(_read_logfile(state['workdir']))
        oslogger.info(
            'test_run: %s',
            {
                k: (v if k != 'log' else '<%d chars>' % len(v or ''))
                for k, v in result.items()
            },
        )
        return result

    @staticmethod
    def _test_run_status(ret_val, timed_out=False):
        """The status of a finished test run.

        Parameters
        ----------
        ret_val : Exception, NoneType
            The exception that ended the run, or None.
        timed_out : bool, optional
            Whether the watchdog stopped the run.

        Returns
        -------
        str
            PASSED, CRASHED, TIMED_OUT or ABORTED.
        """
        from libopensesame.exceptions import UserAborted

        if timed_out:
            return 'TIMED_OUT'
        if ret_val is None:
            return 'PASSED'
        if isinstance(ret_val, UserAborted):
            # UserKilled is a subclass of UserAborted. Without the watchdog
            # flag above, a manual stop is an abort, not a timeout.
            return 'ABORTED'
        return 'CRASHED'

    @staticmethod
    def _query_test_run_variables(tab, names=None):
        """The values of variables after a test run, read back from the
        kernel. With names=None, the variables that response items set are
        returned.

        Parameters
        ----------
        tab : JupyterConsoleTab
            The tab in which the experiment ran.
        names : list of str, NoneType, optional
            The names of the variables.

        Returns
        -------
        dict
        """
        if not names:
            names = ['response', 'response_time', 'correct', 'acc', 'avg_rt']
        # VarStore.get() treats a default of None as no default and raises
        # VariableDoesNotExist. Check membership first, and fetch all requested
        # variables in one query so that missing ones are simply omitted.
        value = tab.query_json(
            '({name: var.get(name, _eval=False) for name in %r if name in var} '
            'if "var" in globals() else {})' % names,
            timeout=10,
        )
        return value if isinstance(value, dict) else {}

    def _resolve_test_run(self):
        """Resolves the Future of the current test run after cleanup."""
        state = self._test_run
        if state is None:
            return
        result = state['result']
        self._discard_test_run()
        if not state['future'].done():
            state['future'].set_result(result)

    def _check_test_run_timed_out(self):
        """The watchdog of a test run has fired: the experiment is still
        running. It is stopped through the regular stop machinery (an
        interrupt, then a forced kill when that does not end the run), which
        ends the run with a UserKilled, reported as TIMED_OUT (see
        _test_run_status).
        """
        if self._test_run is None or self._experiment_tab is None:
            return
        oslogger.warning(
            'test_run: the experiment did not finish within %s s',
            self._test_run['timeout_s'],
        )
        # The interrupt normally ends the run as a UserAborted (a
        # KeyboardInterrupt in the start cell); the flag is what makes the
        # result say TIMED_OUT rather than ABORTED.
        self._test_run['timed_out'] = True
        self.event_stop_experiment()

    # ---------------------------------------------------------------------
    # Stopping experiments
    # ---------------------------------------------------------------------
    def event_stop_experiment(self):
        """Stops the running experiment. The first stop sends a keyboard
        interrupt to the kernel, which normally ends the experiment within
        a moment. The grace-period timer is started as a fallback: if the
        start cell has not replied when it expires, the kernel did not act
        on the interrupt and is killed. A second stop during the grace
        period kills the kernel right away instead, and cancels the
        fallback kill so that it cannot fire afterwards. In both cases the
        kernel is restarted in place, and the run ends as 'stopped
        forcibly'.

        The stop action stays enabled during the grace period so that the
        user can press it a second time; a press after the run has ended is
        a no-op.
        """
        tab = self._experiment_tab
        if tab is None:
            oslogger.debug('Experiment stop requested, but no experiment is running')
            return
        if self._stop_timer is not None:
            oslogger.info('Experiment stop requested again: killing kernel')
            self._restart_kernel(tab)
            return
        oslogger.info('Experiment stop requested: interrupting the kernel')
        tab.interrupt_kernel()
        # The run ends when the start cell replies (see _on_cell_finished),
        # which also stops this timer. If the timer fires instead, the
        # interrupt did not take effect (see _check_stopped).
        self._stop_timer = QTimer(self.main_window)
        self._stop_timer.setSingleShot(True)
        self._stop_timer.timeout.connect(self._check_stopped)
        self._stop_timer.start(cfg.experiment_stop_grace_period * 1000)

    def _check_stopped(self):
        """Called when the grace period after an interrupt has passed.

        The start cell replying ends the run, and _finish_experiment stops
        this timer. So if this is called at all, the start cell has not
        replied: the interrupt did not take effect, and the kernel must be
        killed. (The kernel's busy state is not consulted: the queries that
        the GUI itself sends while the experiment runs also make the kernel
        busy, so that state says nothing about the start cell.)
        """
        self._stop_timer = None
        tab = self._experiment_tab
        if tab is None or self._finish_notified:
            # The run ended in between; nothing to kill.
            return
        oslogger.warning('Experiment did not respond to an interrupt')
        self._restart_kernel(tab)

    def _restart_kernel(self, tab):
        """Stops the kernel and ends the run as stopped forcibly. Ordinary
        runs restart the kernel in the same tab; test runs shut it down for
        cleanup. The fallback kill of a pending grace
        period is cancelled first, so that the kernel is never killed twice
        (and the run never ended twice). The kill itself takes a few seconds,
        so it runs on a worker thread; the run ends right away, before the
        kernel is actually gone.
        """
        if self._stop_timer is not None:
            self._stop_timer.stop()
            self._stop_timer = None
        is_test_run = self._test_run is not None
        if is_test_run:
            # The test-run cleanup worker shuts down the old kernel. Restarting
            # it would only create a process that nobody will use.
            state = self._test_run
            if state['cleanup_started']:
                return
            # Collect the outcome and any remaining kernel data before the
            # worker destroys the kernel. _finish_test_run() sees that cleanup
            # has started and leaves final completion to the worker's signal.
            state['cleanup_started'] = True
            # stop_restarter() stops a QTimer and must run on the GUI thread.
            # This tab is being discarded, so disable autorestart before the
            # worker calls shutdown_kernel(), which also stops the restarter.
            tab.kernel_manager.autorestart = False
            tab.kernel_manager.stop_restarter()
            self._finish_experiment(
                UserKilled(_('The experiment was stopped forcibly.'))
            )
            thread = threading.Thread(
                target=self._shutdown_test_run_kernel_off_thread,
                args=(tab, state),
                daemon=True,
            )
            self._test_run_cleanup_thread = thread
            thread.start()
            return
        threading.Thread(
            target=self._restart_kernel_off_thread, args=(tab,), daemon=True
        ).start()
        self._finish_experiment(UserKilled(_('The experiment was stopped forcibly.')))

    @staticmethod
    def _restart_kernel_off_thread(tab):
        try:
            # Not shutdown_kernel(now=True): that stops the restarter, so
            # nothing would restart the kernel. A forced restart kills the
            # kernel and starts a new one in place, and the tab relinks the
            # workspace explorer to the new kernel itself (this restart is
            # not announced by qtconsole's kernel_restarted, unlike a
            # kernel that the autorestarter brings back).
            tab.force_restart_kernel(now=True)
        except Exception:  # noqa: BLE001  (the tab stays usable)
            oslogger.warning('Could not restart the experiment kernel', exc_info=True)

    # ---------------------------------------------------------------------
    # Provides
    # ---------------------------------------------------------------------
    def provide_jupyter_experiment_runner(self):
        """Indicates that this extension runs experiments."""
        return True

    def provide_jupyter_workspace_variable(self, name=None):
        """The value of a variable in the kernel of the last experiment, or
        None if it cannot be determined. The kernel must be idle, which it is
        once the experiment has ended.

        Parameters
        ----------
        name : str, optional
            The name of the variable.
        """
        tab = self._last_experiment_tab
        if tab is None:
            return None
        # globals().get rather than the bare name: a missing name is then
        # None, not an error.
        return tab.query_json(f'globals().get({name!r})', timeout=10)

    # ---------------------------------------------------------------------
    # The console dock
    # ---------------------------------------------------------------------
    def event_jupyter_run_code(self, code):
        self._jupyter_console.execute_code(code)

    def activate(self):
        """Toggles the Jupyter console. The action is checkable, so a click
        has already checked/ unchecked it; the shortcut calls activate()
        directly, in which case the action is toggled here.
        """
        if (
            self.action is not None
            and self.action.isChecked() == self._jupyter_console.isVisible()
        ):
            self.action.setChecked(not self._jupyter_console.isVisible())
        self._set_console_visible(self.action.isChecked())

    def _add_workspace_explorer_action(self):
        """Adds a second, checkable toolbar action for the workspace
        explorer, right after the console action. (BaseExtension creates only
        one action per extension.)
        """
        self.workspace_explorer_action = self.qaction(
            'os-inspector',
            _('Show workspace explorer'),
            self._toggle_workspace_explorer,
            checkable=True,
            tooltip=_('Show the workspace explorer (variables of the Jupyter console)'),
        )
        self.workspace_explorer_action.setObjectName('action_workspace_explorer')
        # Insert directly after the console action (which is the last action
        # if it cannot be found, in which case the action is appended).
        actions = self.toolbar.actions()
        index = (
            actions.index(self.action) + 1 if self.action in actions else len(actions)
        )
        before = actions[index] if index < len(actions) else None
        self.toolbar.insertAction(before, self.workspace_explorer_action)
        self._on_workspace_explorer_visibility_changed(
            self._workspace_explorer.isVisible()
        )

    def _toggle_workspace_explorer(self):
        if (
            self.workspace_explorer_action.isChecked()
            == self._workspace_explorer.isVisible()
        ):
            self.workspace_explorer_action.setChecked(
                not self._workspace_explorer.isVisible()
            )
        self._set_workspace_explorer_visible(self.workspace_explorer_action.isChecked())

    def _set_console_visible(self, visible):
        """Shows or hides the Jupyter console dock."""
        cfg.jupyter_visible = visible
        self._jupyter_console.setVisible(visible)

    def _set_workspace_explorer_visible(self, visible):
        cfg.workspace_explorer_visible = visible
        self._workspace_explorer.setVisible(visible)

    def _on_console_visibility_changed(self, visible):
        """Keeps the console action and the configuration in sync with the
        actual visibility of the console dock.
        """
        cfg.jupyter_visible = visible
        self.set_checked(visible)

    def _on_workspace_explorer_visibility_changed(self, visible):
        """Keeps the workspace-explorer action and the configuration in sync
        with the actual visibility of the workspace explorer.
        """
        cfg.workspace_explorer_visible = visible
        self.workspace_explorer_action.setChecked(visible)

    def _focus(self):
        self._set_console_visible(True)


# ----------------------------------------------------------------------
# Helpers of test runs
# ----------------------------------------------------------------------


def _truncate(text, limit=TEST_RUN_OUTPUT_LIMIT):
    """Truncates text to `limit` characters, keeping the head and the tail
    (a traceback is at the end, the context is at the start).

    Parameters
    ----------
    text : str, NoneType
        The text to truncate.
    limit : int, optional
        The maximum length.

    Returns
    -------
    str
    """
    if not text:
        return ''
    if len(text) <= limit:
        return text
    half = limit // 2
    return (
        f'{text[:half]}\n... ({len(text) - limit} characters truncated) '
        f'...\n{text[-half:]}'
    )


def _read_logfile(workdir):
    """The content of the logfile of a test run, as text, or a message when
    it could not be read.

    Parameters
    ----------
    workdir : str
        The folder in which the logfile was written.

    Returns
    -------
    str
    """
    path = os.path.join(workdir, 'log.csv')
    try:
        with open(path, encoding='utf-8', errors='replace') as fd:
            return fd.read()
    except OSError as e:
        return f'(the logfile could not be read: {e})'
