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

from libopensesame.diagnostics.model import (
    SCHEMA_VERSION,
    Kind,
    Result,
    Status,
    read_jsonl,
    summarize,
    write_jsonl,
)


class CheckResultModel(unittest.TestCase):
    """
    desc:
        Checks the result model and its JSON Lines (de)serialization.
    """

    def test_status_semantics(self):
        """Failures are the statuses that make the CLI exit non-zero."""
        for status in Status:
            expected = status in (
                Status.EXCEPTION,
                Status.CRASHED,
                Status.TIMEOUT,
                Status.UNAVAILABLE,
            )
            self.assertEqual(status.is_failure, expected, msg=status.name)
        # Skips and aborts are not failures
        self.assertFalse(Status.SKIPPED.is_failure)
        self.assertFalse(Status.ABORTED.is_failure)
        self.assertFalse(Status.PASSED.is_failure)

    def test_convenience_constructors(self):
        """The constructors set kind, backend and item consistently."""
        r = Result.item_result('sampler', Status.PASSED, 'legacy', duration_s=0.1)
        self.assertEqual(r.kind, Kind.ITEM)
        self.assertEqual(r.item, 'sampler')
        self.assertEqual(r.backend, 'legacy')
        self.assertEqual(r.duration_s, 0.1)
        r = Result.backend_result('psycho', Status.UNAVAILABLE, message='no display')
        self.assertEqual(r.kind, Kind.BACKEND)
        self.assertIsNone(r.item)
        r = Result.display_result('legacy', Status.ABORTED, details={'a': 1})
        self.assertEqual(r.kind, Kind.DISPLAY)
        self.assertEqual(r.details, {'a': 1})

    def test_defaults_are_not_shared(self):
        """The mutable defaults (warnings, details) are per result."""
        a = Result(Kind.ITEM, Status.PASSED)
        b = Result(Kind.ITEM, Status.PASSED)
        a.warnings.append('w')
        a.details['k'] = 'v'
        self.assertEqual(b.warnings, [])
        self.assertEqual(b.details, {})

    def test_json_roundtrip(self):
        """A result survives a trip through JSON with every field intact."""
        r = Result(
            kind=Kind.ITEM,
            status=Status.EXCEPTION,
            backend='xpyriment',
            item='sketchpad',
            message='boom',
            traceback='Traceback ...',
            duration_s=1.25,
            warnings=['Canvas.show() took 20 ms'],
            note='Dummy mode',
            details={'exit_code': -11, 'log_tail': '...'},
            exception={'type': 'OSException', 'msg': 'boom'},
        )
        d = r.to_dict()
        self.assertEqual(d['schema'], SCHEMA_VERSION)
        self.assertEqual(d['kind'], 'item')
        self.assertEqual(d['status'], 'EXCEPTION')
        self.assertEqual(d['exception'], {'type': 'OSException', 'msg': 'boom'})
        # Enums never leak into the JSON
        text = r.to_jsonl()
        self.assertNotIn('Kind.', text)
        self.assertNotIn('Status.', text)
        self.assertEqual(json.loads(text), d)
        r2 = Result.from_jsonl(text)
        self.assertEqual(r2, r)

    def test_from_dict_tolerates_unknown_and_missing(self):
        """Unknown fields are ignored; missing fields take their defaults.
        Plain strings are accepted for the enums."""
        r = Result.from_dict(
            {
                'schema': 99,
                'kind': 'display',
                'status': 'PASSED',
                'backend': 'legacy',
                'a_field_from_the_future': 42,
            }
        )
        self.assertEqual(r.kind, Kind.DISPLAY)
        self.assertEqual(r.status, Status.PASSED)
        self.assertEqual(r.warnings, [])
        self.assertIsNone(r.item)

    def test_none_is_normalized(self):
        """JSON null for the list/dict fields becomes empty containers."""
        r = Result.from_dict(
            {
                'kind': 'item',
                'status': 'skipped',
                'warnings': None,
                'details': None,
                'message': None,
            }
        )
        self.assertEqual(r.warnings, [])
        self.assertEqual(r.details, {})
        self.assertEqual(r.message, '')

    def test_jsonl_file_roundtrip(self):
        """write_jsonl() and read_jsonl() are each other's inverse, and blank
        lines are skipped."""
        results = [
            Result.item_result('logger', Status.PASSED, 'legacy'),
            Result.backend_result('psycho', Status.PASSED),
            Result.display_result('legacy', Status.TIMEOUT),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'results.jsonl')
            write_jsonl(results, path)
            with open(path, encoding='utf-8') as fd:
                lines = fd.read().split('\n')
            self.assertEqual(len([l for l in lines if l]), 3)
            self.assertTrue(lines[-1] == '')
            with open(path, 'a', encoding='utf-8') as fd:
                fd.write('\n\n')
            self.assertEqual(read_jsonl(path), results)

    def test_summarize(self):
        """summarize() counts every status, including the ones with zero."""
        results = [
            Result.item_result('a', Status.PASSED, 'legacy'),
            Result.item_result('b', Status.PASSED, 'legacy'),
            Result.item_result('c', Status.SKIPPED, 'legacy'),
        ]
        counts = summarize(results)
        self.assertEqual(counts['PASSED'], 2)
        self.assertEqual(counts['SKIPPED'], 1)
        self.assertEqual(counts['CRASHED'], 0)
        self.assertEqual(set(counts), {s.name for s in Status})


if __name__ == '__main__':
    unittest.main()
