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
import json
import os
import tempfile
import unittest

from libopensesame.diagnostics import report, sysinfo
from libopensesame.diagnostics.__main__ import build_plans, parse_args
from libopensesame.diagnostics.model import Kind, Result, Status

# A canned result set that exercises every status and both report sections.
RESULTS = [
    Result.backend_result('legacy', Status.PASSED, message='initialized',
                          duration_s=0.4),
    Result.item_result('keyboard_response', Status.PASSED, 'legacy',
                       duration_s=0.1),
    Result.item_result('sampler', Status.PASSED, 'legacy', duration_s=0.15,
                       note='Dummy mode: nothing was exercised.'),
    Result.item_result('sketchpad', Status.EXCEPTION, 'psycho',
                       message='OSException: boom',
                       traceback='Traceback (most recent call last):\n'
                                 '  File "x.py", line 1, in <module>\n'
                                 'OSException: boom',
                       exception={'type': 'OSException', 'msg': 'boom'}),
    Result.item_result('logger', Status.CRASHED, 'xpyriment',
                       message='The process ended (exit code 1).',
                       details={'exit_code': 1,
                                'log_tail': 'pygame-ce 2.5.8\nsegfault'}),
    Result.item_result('joystick', Status.TIMEOUT, 'legacy',
                       message='did not finish within 20 s',
                       details={'log_tail': 'Timeout (0:00:02)!'} ),
    Result.item_result('srbox', Status.SKIPPED, 'legacy',
                       message='missing dependency: serial'),
    Result.item_result('notepad', Status.UNAVAILABLE, 'psycho',
                       message='not run: backend failed to initialize'),
    Result.item_result('repeat_cycle', Status.ABORTED, 'legacy'),
    Result.display_result('legacy', Status.PASSED,
                          message='Inconclusive.',
                          details={'flip': 'INCONCLUSIVE', 'refresh_hz': 3872.2,
                                   'show_ratio': 0.99, 'verdict': 'warning',
                                   'n_frames': 601,
                                   'tearing_answer': None}),
]
INFO = {
    'opensesame_version': '5.0.0a1',
    'opensesame_codename': 'Test',
    'python_version': '3.15.2',
    'python_implementation': 'CPython',
    'os': 'Linux (Test OS)',
    'architecture': 'x86_64',
    'session_type': 'wayland',
    'packages': {'pygame': '2.5.8', 'psychopy': 'not installed'},
    'environment': {'SDL_VIDEODRIVER': 'dummy'},
}


class CheckReport(unittest.TestCase):

    """
    desc:
        Checks the three report formats against a canned result set.
    """

    def test_json_roundtrip(self):
        """The JSON report has the schema, the system info and every
        result, and every result can be rebuilt."""
        d = json.loads(report.to_json(RESULTS, INFO))
        self.assertEqual(d['schema'], 1)
        self.assertEqual(d['system']['opensesame_version'], '5.0.0a1')
        self.assertEqual(len(d['results']), len(RESULTS))
        for result in d['results']:
            rebuilt = Result.from_dict(result)
            self.assertEqual(rebuilt.status.value, result['status'])
        self.assertEqual(d['summary']['passed'], 2)
        self.assertEqual(d['summary']['failed'], 4)
        self.assertEqual(d['summary']['skipped'], 1)
        self.assertEqual(d['summary']['aborted'], 1)

    def test_markdown_structure(self):
        """The Markdown report has the summary, the system info, the matrix
        with a symbol per cell, the display section and the details."""
        md = report.to_markdown(RESULTS, INFO)
        self.assertIn('# OpenSesame system diagnostics', md)
        self.assertIn('2 passed, 4 failed, 1 skipped, 1 aborted', md)
        self.assertIn('OpenSesame 5.0.0a1 (Test)', md)
        self.assertIn('Linux (Test OS), x86_64', md)
        self.assertIn('Session type: wayland', md)
        # Matrix: every item row and every backend column
        self.assertIn('| Item | legacy | psycho | xpyriment |', md)
        self.assertIn('| `keyboard_response` | ✅ |  |  |', md)
        self.assertIn('| `sketchpad` |  | ❌ |  |', md)
        self.assertIn('| `logger` |  |  | 💀 |', md)
        self.assertIn('| `joystick` | ⏱️ |  |  |', md)
        self.assertIn('| `srbox` | ⏭️ |  |  |', md)
        self.assertIn('| `notepad` |  | ⚠️ |  |', md)
        self.assertIn('| `repeat_cycle` | 🛑 |  |  |', md)
        self.assertIn('Legend:', md)
        # Display verdict
        self.assertIn('## Display', md)
        self.assertIn('**legacy**: ⚠️ Inconclusive.', md)
        self.assertIn('flip=INCONCLUSIVE', md)
        # Details of every non-pass
        self.assertIn('## Details', md)
        self.assertIn('OSException', md)
        self.assertIn('<details>', md)
        # A passing item with a note is in the details (the note qualifies
        # the pass), a plain pass is not
        self.assertIn('Dummy mode: nothing was exercised.', md)
        self.assertNotIn('keyboard_response', md.split('## Details')[1])
        # Log tails are truncated
        self.assertLess(len(md), 20000)

    def test_text_structure(self):
        """The plain-text report has the same structure, with ASCII labels
        when asked for."""
        text = report.to_text(RESULTS, INFO, ascii_only=True)
        self.assertIn('OpenSesame system diagnostics', text)
        self.assertIn('2 passed, 4 failed, 1 skipped, 1 aborted', text)
        self.assertIn('OK', text)
        self.assertIn('FAIL', text)
        self.assertIn('CRASH', text)
        self.assertIn('display legacy: WARN', text)
        self.assertIn('Legend: OK passed', text)
        # No symbol leaks into the ASCII report
        for symbol in report.SYMBOLS.values():
            self.assertNotIn(symbol, text)

    def test_text_symbols(self):
        """With symbols, the text report uses them."""
        text = report.to_text(RESULTS, INFO, ascii_only=False)
        self.assertIn('✅', text)
        self.assertIn('💀', text)

    def test_ascii_only_detection(self):
        """AsciiOnly.needed() is True for a stream that cannot encode the
        symbols, and False for one that can."""

        class FakeStream:
            def __init__(self, encoding):
                self.encoding = encoding

        self.assertTrue(report.AsciiOnly.needed(FakeStream('ascii')))
        self.assertTrue(report.AsciiOnly.needed(FakeStream('cp1252')))
        self.assertFalse(report.AsciiOnly.needed(FakeStream('utf-8')))

    def test_empty_results(self):
        """An empty result set gives a valid, non-crashing report."""
        for text in (report.to_markdown([], INFO), report.to_text([], INFO),
                     report.to_json([], INFO)):
            self.assertTrue(text)

    def test_system_info_is_collected_when_omitted(self):
        """Without system info, it is collected from this machine."""
        d = json.loads(report.to_json([]))
        self.assertIn('opensesame_version', d['system'])

    def test_summary_counts_display_separately(self):
        """Display results are not counted as items."""
        s = report.summary(RESULTS)
        self.assertEqual(len(s['display']), 1)
        self.assertEqual(s['display'][0][0], 'legacy')
        self.assertEqual(s['display'][0][1], 'warning')


class CheckCli(unittest.TestCase):

    """
    desc:
        Checks argument parsing and plan building.
    """

    def test_defaults(self):
        args = parse_args([])
        self.assertEqual(args.what, 'all')
        self.assertFalse(args.stream)
        self.assertFalse(args.no_interactive)
        self.assertEqual(args.item_timeout, 20.0)
        self.assertEqual(args.init_timeout, 120.0)

    def test_what_choices(self):
        for what in ('items', 'display', 'all'):
            self.assertEqual(parse_args([what]).what, what)
        with self.assertRaises(SystemExit):
            parse_args(['bogus'])

    def test_build_plans_items_only(self):
        plans = build_plans(parse_args(['items', '--backends', 'legacy']))
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0].backend, 'legacy')
        self.assertIsNone(plans[0].items)
        self.assertTrue(plans[0].harness.endswith('item_harness'))

    def test_build_plans_display_only(self):
        args = parse_args(['display', '--backends', 'legacy,psycho',
                           '--no-interactive'])
        plans = build_plans(args)
        self.assertEqual([p.backend for p in plans], ['legacy', 'psycho'])
        self.assertTrue(all(p.harness.endswith('display_harness')
                            for p in plans))
        self.assertFalse(plans[0].interactive)

    def test_build_plans_all(self):
        plans = build_plans(parse_args(['all', '--backends', 'legacy']))
        self.assertEqual(len(plans), 2)
        self.assertEqual(sorted(p.harness.split('.')[-1] for p in plans),
                         ['display_harness', 'item_harness'])

    def test_build_plans_item_types(self):
        args = parse_args(['items', '--backends', 'legacy',
                           '--item-types', 'notepad,logger'])
        self.assertEqual(build_plans(args)[0].items, ['notepad', 'logger'])


if __name__ == '__main__':
    unittest.main()
