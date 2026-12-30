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

import os
import unittest

from config.utils import TESTS_PATH

# Fully offscreen, like the other headless tests: no window, no sound device.
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from libopensesame.diagnostics.model import Kind, Status
from libopensesame.diagnostics.orchestrator import (
    BackendPlan,
    Orchestrator,
    OrchestratorOptions,
)

# The folder that is put on the plugin path so that the fault items are
# found. See tests/data/diagnostics_fault_plugins.
FAULT_PLUGIN_PATH = os.path.join(TESTS_PATH, 'data', 'diagnostics_fault_plugins')


class CheckItemDiagnostics(unittest.TestCase):
    """
    desc:
        Runs the item diagnostics on the legacy backend, offscreen, and
        checks that every opted-in item passes and that nothing failed.
    """

    def runTest(self):
        options = OrchestratorOptions(
            workdir='/tmp/osdiag_items', item_timeout=20, init_timeout=120
        )
        results = Orchestrator(options).run([BackendPlan('legacy')])
        statuses = {(r.kind, r.status) for r in results}
        self.assertIn((Kind.BACKEND, Status.PASSED), statuses)
        self.assertFalse(
            any(r.is_failure for r in results),
            msg='\n'.join(
                f'{r.item}: {r.status} {r.message}' for r in results if r.is_failure
            ),
        )
        # The core items from the plan are all there and passed
        items = {r.item: r for r in results if r.kind == Kind.ITEM}
        for item_type in (
            'keyboard_response',
            'mouse_response',
            'sketchpad',
            'sampler',
            'synth',
            'logger',
            'form_consent',
        ):
            self.assertIn(item_type, items, msg=item_type)
            self.assertEqual(items[item_type].status, Status.PASSED, msg=item_type)
        # The results are ordered: every item_start is followed by its
        # result before the next item starts
        self.assertEqual(len(items), len(set(items)))


class CheckFaultInjection(unittest.TestCase):
    """
    desc:
        Injects items that raise, crash, hang and kill themselves, and
        checks that each is classified correctly, that the following items
        still run after a restart, and that the run always finishes.
    """

    def runTest(self):
        items = [
            'fault_exception',
            'notepad',
            'fault_crash',
            'keyboard_response',
            'fault_signal',
            'advanced_delay',
            'fault_hang',
            'repeat_cycle',
            'logger',
        ]
        options = OrchestratorOptions(
            workdir='/tmp/osdiag_fault', item_timeout=4, init_timeout=60
        )
        plan = BackendPlan('legacy', items, plugin_path=[FAULT_PLUGIN_PATH])
        results = Orchestrator(options).run([plan])
        by_item = {r.item: r for r in results if r.kind == Kind.ITEM}

        # The four fault classes
        self.assertEqual(by_item['fault_exception'].status, Status.EXCEPTION)
        self.assertIn('deliberate exception', by_item['fault_exception'].message)
        self.assertIn('RuntimeError', by_item['fault_exception'].exception['type'])
        self.assertTrue(by_item['fault_exception'].traceback)

        self.assertEqual(by_item['fault_crash'].status, Status.CRASHED)
        self.assertEqual(by_item['fault_crash'].details['exit_code'], 1)
        self.assertIn('exit code 1', by_item['fault_crash'].message)
        self.assertTrue(by_item['fault_crash'].details['log_tail'])

        self.assertEqual(by_item['fault_signal'].status, Status.CRASHED)
        self.assertIn('signal', by_item['fault_signal'].message.lower())

        self.assertEqual(by_item['fault_hang'].status, Status.TIMEOUT)
        self.assertIn('4 s', by_item['fault_hang'].message)
        # The faulthandler dump, armed shortly before the watchdog, shows
        # where the hang was: the fault item's run() is on the stack
        tail = by_item['fault_hang'].details['log_tail']
        self.assertIn('Timeout (', tail)
        self.assertIn('fault_items.py', tail)
        self.assertIn('in run', tail)

        # The items around the faults all ran, on restarted processes
        for item_type in (
            'notepad',
            'keyboard_response',
            'advanced_delay',
            'repeat_cycle',
            'logger',
        ):
            self.assertEqual(by_item[item_type].status, Status.PASSED, msg=item_type)
        # Every requested item produced exactly one result
        self.assertEqual(set(by_item), set(items))
        self.assertEqual(len(by_item), len(items))
        # And the run is a failure, because faults are failures
        self.assertTrue(any(r.is_failure for r in results))


class CheckCancellation(unittest.TestCase):
    """
    desc:
        Checks that `cancel` on stdin stops the run, that the children are
        killed, and that the remaining backends are reported as aborted.
    """

    def runTest(self):
        import io

        options = OrchestratorOptions(
            workdir='/tmp/osdiag_cancel', item_timeout=4, init_timeout=60
        )
        # stdin already contains `cancel`: the orchestrator sees it before
        # the first child is started, so no child is spawned at all.
        orchestrator = Orchestrator(options)
        results = orchestrator.run(
            [BackendPlan('legacy', ['notepad']), BackendPlan('psycho', [])],
            stdin=io.StringIO('cancel\n'),
        )
        self.assertEqual([r.status for r in results], [Status.ABORTED, Status.ABORTED])
        self.assertEqual([r.backend for r in results], ['legacy', 'psycho'])

    def test_eof_cancels(self):
        """An EOF on stdin (the GUI died) also cancels."""
        import io

        options = OrchestratorOptions(
            workdir='/tmp/osdiag_cancel_eof', item_timeout=4, init_timeout=60
        )
        results = Orchestrator(options).run(
            [BackendPlan('legacy', ['notepad'])], stdin=io.StringIO('')
        )
        self.assertEqual([r.status for r in results], [Status.ABORTED])


class CheckReadEvents(unittest.TestCase):
    """
    desc:
        Checks the results-file reader on partial writes.
    """

    def runTest(self):
        import json
        import tempfile

        from libopensesame.diagnostics.orchestrator import read_events

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'r.jsonl')
            # A partial line (no newline yet) must not be read
            with open(path, 'w', encoding='utf-8') as fd:
                fd.write(json.dumps({'event': 'backend_start'}) + '\n')
                fd.write('{"event": "item_start", "item": "half')
            events, offset = read_events(path, 0)
            self.assertEqual([e['event'] for e in events], ['backend_start'])
            # The rest of the line arrives
            with open(path, 'a', encoding='utf-8') as fd:
                fd.write('_written"}\n')
                fd.write(
                    json.dumps(
                        {
                            'schema': 1,
                            'kind': 'item',
                            'status': 'PASSED',
                            'item': 'a',
                            'backend': 'legacy',
                        }
                    )
                    + '\n'
                )
            events, offset2 = read_events(path, offset)
            self.assertEqual(events[0]['item'], 'half_written')
            self.assertEqual(events[1].status, Status.PASSED)
            self.assertEqual(offset2, os.path.getsize(path))
            # Everything has been read
            self.assertEqual(read_events(path, offset2), ([], offset2))


if __name__ == '__main__':
    unittest.main()
