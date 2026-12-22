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
"""
Shared fixtures for the GUI test suite.

The GUI tests all run against the real (offscreen) OpenSesame main window.
The window is created once per session and shared by all test classes,
because QtWebEngine does not tolerate being torn down and set up again
within the same process: closing a main window destroys its QWebEngineView,
and constructing a new Webbrowser afterwards then aborts the process with a
fatal Qt assertion (a `qt_assert` in libQt6WebEngineCore). This was the
cause of the segfaults that occurred when the GUI tests were run as a
suite, while each test module passed in isolation.

Test classes access the window as `self.win` (bound by the autouse fixture
below) and the application as `self.app`. The window is reset to a clean
state before every test: all tabs are closed and the default experiment
template is reloaded, so that changes made by one test do not leak into
the next.
"""
import os
import sys

# The tests in this group run the graphical user interface on a virtual
# (offscreen) display, so that no real X server or Wayland session is
# required. These settings must be configured before qtpy imports Qt.
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX', '1')
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu')

import pytest


def _create_main_window():
    """Creates the QApplication (if necessary) and the OpenSesame main
    window, and returns (app, main_window)."""
    from pathlib import Path
    import libqtopensesame
    from openexp import resources

    resources.add_resource_folder(
        Path(libqtopensesame.__file__).parent / 'resources')
    # Import QtWebEngine before creating the QApplication, just like the
    # regular entry point does.
    try:
        from qtpy import QtWebEngineWidgets  # noqa: F401
    except ImportError:
        pass
    from qtpy.QtWidgets import QApplication

    # The main window parses the command line during construction, so it is
    # presented with the same arguments as the regular entry point. Qt also
    # requires a non-empty argument list, or QtWebEngine subprocesses will
    # abort.
    argv = ['opensesame', '--start-clean']
    old_argv = sys.argv[:]
    sys.argv = argv[:]
    try:
        app = QApplication.instance() or QApplication(argv)
        from libopensesame.oslogging import oslogger

        if not oslogger.started:
            oslogger.start('test_gui')
        # Extensions that produce background output or make network
        # connections must be disabled before QtOpenSesame builds the
        # extension manager. Register the keys first: normally each extension
        # registers its own key, but that happens too late to prevent it from
        # being built. In particular, the legacy Sigmund copilot can compete
        # with another Sigmund connection, and must not be confused with the
        # separate sigmund_mcp_relay extension.
        from libqtopensesame.misc.config import cfg

        for name in ('analytics', 'updater', 'sigmund'):
            key = f'plugin_enabled_{name}'
            cfg.register(key, True)
            setattr(cfg, key, False)
        # get_started defers its startup handler with a QTimer. After this
        # function restores pytest's arguments, that handler would interpret
        # the test filename as an experiment to open and could block on an
        # unsaved-changes dialog. The startup page is not under test here.
        cfg.register('plugin_enabled_get_started', True)
        cfg.plugin_enabled_get_started = False
        # The old undo manager is disabled for the whole test session, so
        # that it does not interfere with undo_manager_ng (see
        # test_undo_manager_ng.py).
        cfg.register('plugin_enabled_undo_manager', True)
        cfg.plugin_enabled_undo_manager = False
        from libqtopensesame.qtopensesame import QtOpenSesame

        win = QtOpenSesame(app)
        win.resume_init()
        win.restore_window_state()
        win.show()
        app.processEvents()
    finally:
        sys.argv = old_argv
    return app, win


@pytest.fixture(scope='session')
def main_window():
    """The single OpenSesame main window that is shared by all GUI tests."""
    app, win = _create_main_window()
    # Keep the application alive for as long as the window exists; if it is
    # garbage-collected while widgets still exist, the process aborts.
    win._test_app = app
    yield win
    # Close through the regular close event, but do not save the
    # configuration, so that running the tests does not modify the settings
    # of the user who runs them.
    win.save_state = lambda *args, **kwds: None
    win.save_unsaved_changes = lambda: True
    win.close()
    app.processEvents()


@pytest.fixture(scope='session')
def qapp(main_window):
    """The QApplication that the main window belongs to."""
    return main_window._test_app


@pytest.fixture(autouse=True)
def _reset_main_window(request, main_window):
    """Binds the shared main window to the test class (`cls.win` and
    `cls.app`), and resets it to a clean state before every test."""
    cls = request.cls
    if cls is not None:
        cls.win = main_window
        cls.app = main_window._test_app
    main_window.tabwidget.close_all()
    main_window.open_experiment(_default_experiment(main_window),
                                add_to_recent=False)
    request.addfinalizer(lambda: main_window._test_app.processEvents())
    yield
    main_window._test_app.processEvents()


def _default_experiment(win):
    """Returns a fresh Experiment based on the default template."""
    from libopensesame.encoding import safe_open
    from libqtopensesame.items.experiment import Experiment
    from openexp import resources

    with safe_open(resources['templates/default.osexp'], 'r') as fd:
        script = fd.read()
    return Experiment(win, 'experiment', script)
