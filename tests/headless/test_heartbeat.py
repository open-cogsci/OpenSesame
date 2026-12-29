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

Tests for the workspace sync that makes an experiment observable in a Jupyter
console: libopensesame.experiment.Experiment.sync_workspace and
publish_workspace, and the heartbeat thread that drives them during a run.

No kernel is started. The experiment is given a fake kernel, with the
attributes that the sync uses (shell, session, iopub_socket, get_parent), and
IPython's get_ipython() is monkeypatched to return a shell that owns it.
"""

import json
import time

from libopensesame import experiment as experiment_module
from libopensesame.experiment import Experiment, _preview
from libopensesame.heartbeat import HEARTBEAT_INTERVAL, Heartbeat

# The script of a minimal experiment with one inline_script item, which
# defines a few variables of different types.
SCRIPT = """\
---
API: 2
OpenSesame: 4.0.0
Platform: posix
---
set width "1024"
set height "768"
set start "experiment"

define inline_script my_inline_script
	__run__
	word = 'hello'
	number = 42
	_private = 'hidden'
	wide = 'x' * 100
	__end__
"""


class FakeShell:
    def __init__(self):
        self.user_ns = {
            'In': ['', ''],
            'Out': {},
            '_': 1,
            '__builtin__': object(),
            'get_ipython': lambda: self,
            '__name__': 'main',
        }
        # The names that IPython itself hides from %who
        self.user_ns_hidden = {'__name__': True, '_': True}


class FakeSession:
    def __init__(self):
        self.sent = []

    def send(self, socket, msg_type, content, parent=None):
        self.sent.append(
            {
                'socket': socket,
                'msg_type': msg_type,
                'content': content,
                'parent': parent,
            }
        )


class FakeKernel:
    def __init__(self):
        self.shell = FakeShell()
        self.session = FakeSession()
        self.iopub_socket = object()
        self._parent = {'msg_id': 'parent-1'}

    def get_parent(self, channel):
        return self._parent


def _install_kernel(monkeypatch, kernel):
    from IPython import get_ipython

    shell = type('Shell', (), {})() if kernel is None else kernel.shell
    if kernel is not None:
        shell.kernel = kernel
    monkeypatch.setattr('IPython.get_ipython', lambda: shell)
    return kernel


def _experiment(tmp_path, kernel, **kwargs):
    exp = Experiment(string=SCRIPT, pool_folder=str(tmp_path), **kwargs)
    exp.init_random()
    exp._clock = None
    exp._log = None
    return exp


def test_sync_workspace_without_a_kernel_is_a_noop(monkeypatch, tmp_path):
    _install_kernel(monkeypatch, None)
    exp = _experiment(tmp_path, None)
    exp.python_workspace.init_globals()
    # Nothing to assert other than that this does not raise
    assert exp.sync_workspace() is None
    assert exp.init_heartbeat() is None
    assert exp.heartbeat is None


def test_sync_workspace_copies_variables_but_skips_private_and_hidden(
    monkeypatch, tmp_path
):
    kernel = _install_kernel(monkeypatch, FakeKernel())
    exp = _experiment(tmp_path, kernel)
    exp.python_workspace.init_globals()
    exp.python_workspace.run_file(str(_write_script(tmp_path)))
    exp.sync_workspace()
    ns = kernel.shell.user_ns
    # Variables defined by the inline script are in the user namespace, by
    # reference
    assert ns['word'] == 'hello'
    assert ns['number'] == 42
    assert ns['word'] is exp.python_workspace['word']
    # Private names are skipped, as are IPython's own names ...
    assert '_private' not in ns
    assert ns['In'] == ['', '']  # not overwritten by the experiment
    assert ns['_'] == 1
    # ... and the API helpers of the workspace (Canvas, Keyboard, ...) are
    # copied too, by reference: they are useful in the console afterwards.
    assert ns['Canvas'] is exp.python_workspace['Canvas']
    assert ns['pool'] is exp.pool
    # The preview table was published on iopub, as JSON under the custom
    # mime type, with a type and a preview per name
    (message,) = kernel.session.sent
    assert message['msg_type'] == 'display_data'
    assert message['parent'] == {'msg_id': 'parent-1'}
    payload = json.loads(
        message['content']['data']['application/x-opensesame-workspace']
    )
    assert payload['final'] is False
    assert payload['table']['word'] == {'type': 'str', 'preview': "'hello'"}
    assert payload['table']['number'] == {'type': 'int', 'preview': '42'}
    assert '_private' not in payload['table']
    # Long values are truncated, like the console's own previews are
    expected_wide = repr('x' * 100)[:47] + '...'
    assert payload['table']['wide'] == {'type': 'str', 'preview': expected_wide}
    assert len(_preview('x' * 100)) == 50


def test_final_sync_marks_the_table_as_final(monkeypatch, tmp_path):
    kernel = _install_kernel(monkeypatch, FakeKernel())
    exp = _experiment(tmp_path, kernel)
    exp.python_workspace.init_globals()
    exp.sync_workspace(final=True)
    payload = json.loads(
        kernel.session.sent[-1]['content']['data']['application/x-opensesame-workspace']
    )
    assert payload['final'] is True


def test_publish_workspace_survives_a_failing_preview(monkeypatch, tmp_path):
    kernel = _install_kernel(monkeypatch, FakeKernel())
    exp = _experiment(tmp_path, kernel)

    # A DataMatrix preview reads .shape, i.e. it runs user code, which may
    # fail. The sync must survive that and still publish the other names.
    class Broken:
        @property
        def shape(self):
            raise RuntimeError('broken')

    exp.python_workspace['broken'] = Broken()
    exp.python_workspace['broken'].__class__.__name__ = 'DataMatrix'
    exp.python_workspace['intact'] = 1
    exp.sync_workspace()
    payload = json.loads(
        kernel.session.sent[-1]['content']['data']['application/x-opensesame-workspace']
    )
    assert payload['table']['broken'] == {
        'type': 'DataMatrix',
        'preview': '<Error: broken>',
    }
    assert payload['table']['intact'] == {'type': 'int', 'preview': '1'}


def test_heartbeat_syncs_while_running_and_stops_afterwards(monkeypatch, tmp_path):
    kernel = _install_kernel(monkeypatch, FakeKernel())
    exp = _experiment(tmp_path, kernel)
    exp.python_workspace.init_globals()
    exp.running = True
    heartbeat = Heartbeat(exp, interval=0.01)
    heartbeat.start()
    # To make sure the heartbeats tick, we wait until we have enough ticks.
    try:
        deadline = time.monotonic() + 2
        while len(kernel.session.sent) < 2 and time.monotonic() < deadline:
            time.sleep(0.005)

        assert len(kernel.session.sent) >= 2
        assert kernel.shell.user_ns['exp'] is exp
    finally:
        exp.running = False
        heartbeat.stop()

    assert not heartbeat.is_alive()
    # The beats copied the variables into the user namespace ...
    assert kernel.shell.user_ns['exp'] is exp
    # ... and published tables, more than one
    assert len(kernel.session.sent) >= 2
    # No further syncs happen once the experiment has stopped
    n = len(kernel.session.sent)
    time.sleep(0.05)
    assert len(kernel.session.sent) == n
    assert HEARTBEAT_INTERVAL == 1


def _write_script(tmp_path):
    path = tmp_path / 'inline.py'
    path.write_text(
        "word = 'hello'\nnumber = 42\n_private = 'hidden'\nwide = 'x' * 100\n"
    )
    return path
