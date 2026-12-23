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
from unittest.mock import Mock

from libopensesame.exceptions import OSException, UnexpectedError, UserAborted
from libqtopensesame import qtopensesame
from libqtopensesame.qtopensesame import QtOpenSesame

RUN_SETTINGS = {
    'fullscreen': True,
    'subject_nr': 7,
    'logfile': '/tmp/subject-7.csv',
}


class DummyExtensionManager:

    def __init__(self, handler=None):
        self.handler = handler
        self.provide_calls = []
        self.events = []

    def provide(self, name, **kwargs):
        self.provide_calls.append((name, kwargs))
        return self.handler

    def fire(self, event, **kwargs):
        self.events.append((event, kwargs))
        return {}


class DummyMainWindow:
    """Exercises the real dispatch methods without constructing a GUI."""

    run_experiment = QtOpenSesame.run_experiment
    _run_with_handler = QtOpenSesame._run_with_handler

    def __init__(self, handler=None):
        self.extension_manager = DummyExtensionManager(handler)
        self.enable_states = []
        self.get_ready_calls = 0

    def get_ready(self):
        self.get_ready_calls += 1

    def enable(self, enabled=True):
        self.enable_states.append(enabled)


def patch_settings(monkeypatch, return_value):
    get_settings = Mock(return_value=return_value)
    monkeypatch.setattr(qtopensesame, 'get_experiment_settings', get_settings)
    return get_settings


def test_jupyter_console_is_the_default(monkeypatch):
    win = DummyMainWindow()
    get_settings = patch_settings(monkeypatch, RUN_SETTINGS)

    win.run_experiment(quick=True)

    assert win.get_ready_calls == 1
    assert win.extension_manager.provide_calls == [
        ('experiment_run_handler', {})
    ]
    assert win.extension_manager.events == [
        ('run_experiment_in_jupyter', {'quick': True})
    ]
    # JupyterConsole re-enables the GUI asynchronously when the run ends.
    assert win.enable_states == [False]
    get_settings.assert_not_called()


def test_custom_handler_receives_settings_and_regular_events(monkeypatch):
    handler = Mock(return_value=None)
    win = DummyMainWindow(handler)
    get_settings = patch_settings(monkeypatch, RUN_SETTINGS)

    win.run_experiment(quick=True)

    get_settings.assert_called_once_with(win, quick=True)
    handler.assert_called_once_with(**RUN_SETTINGS)
    assert win.extension_manager.events == [
        ('run_experiment', {'fullscreen': True}),
        ('end_experiment', {'ret_val': None}),
    ]
    assert win.enable_states == [False, True]


def test_cancelling_settings_skips_handler_and_reenables_gui(monkeypatch):
    handler = Mock()
    win = DummyMainWindow(handler)
    patch_settings(monkeypatch, None)

    win.run_experiment()

    handler.assert_not_called()
    assert win.extension_manager.events == [('run_experiment_canceled', {})]
    assert win.enable_states == [False, True]


def test_osexception_from_handler_is_passed_to_end_experiment(monkeypatch):
    error = UserAborted('Experiment started in external browser')
    win = DummyMainWindow(Mock(return_value=error))
    patch_settings(monkeypatch, RUN_SETTINGS)

    win.run_experiment()

    assert win.extension_manager.events[-1] == (
        'end_experiment', {'ret_val': error}
    )
    assert win.enable_states == [False, True]


def test_handler_exception_is_reported_and_reenables_gui(monkeypatch):
    handler = Mock(side_effect=ValueError('deliberate failure'))
    win = DummyMainWindow(handler)
    patch_settings(monkeypatch, RUN_SETTINGS)

    win.run_experiment()

    event, kwargs = win.extension_manager.events[-1]
    assert event == 'end_experiment'
    assert isinstance(kwargs['ret_val'], UnexpectedError)
    assert 'deliberate failure' in str(kwargs['ret_val'])
    assert 'ValueError' in kwargs['ret_val']._traceback
    assert win.enable_states == [False, True]


def test_invalid_handler_return_value_is_reported(monkeypatch):
    win = DummyMainWindow(Mock(return_value='not an exception'))
    patch_settings(monkeypatch, RUN_SETTINGS)

    win.run_experiment()

    event, kwargs = win.extension_manager.events[-1]
    assert event == 'end_experiment'
    assert isinstance(kwargs['ret_val'], UnexpectedError)
    assert isinstance(kwargs['ret_val'], OSException)
    assert 'must return None or an OSException' in str(kwargs['ret_val'])
    assert win.enable_states == [False, True]
