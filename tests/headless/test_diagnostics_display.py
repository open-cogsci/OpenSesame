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

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from libopensesame.diagnostics.model import Kind, Status
from libopensesame.diagnostics.orchestrator import (
    BackendPlan,
    Orchestrator,
    OrchestratorOptions,
)

# A short measurement, so that the test is fast. The orchestrator passes
# --item-timeout to the item harness; the display harness takes its own
# constants from the module, so this is only a watchdog.
DISPLAY_HARNESS = 'libopensesame.diagnostics.display_harness'


class CheckDisplayDiagnostics(unittest.TestCase):
    """
    desc:
        Runs the display diagnostics on the legacy backend, offscreen and
        non-interactively, and checks that a timing result comes out.
    """

    def runTest(self):
        options = OrchestratorOptions(
            workdir='/tmp/osdiag_display', item_timeout=60, init_timeout=120
        )
        plan = BackendPlan('legacy', harness=DISPLAY_HARNESS, interactive=False)
        results = Orchestrator(options).run([plan])
        display = [r for r in results if r.kind == Kind.DISPLAY]
        self.assertEqual(len(display), 1)
        result = display[0]
        self.assertIn(
            result.status, (Status.PASSED, Status.EXCEPTION), msg=result.message
        )
        self.assertEqual(result.status, Status.PASSED, msg=result.message)
        # The timing statistics are there, with the keys from the plan
        for key in (
            'flip',
            'refresh_hz',
            'median_interval_ms',
            'show_ratio',
            'fraction_regular',
            'fraction_dropped',
            'n_frames',
            'requested_size',
        ):
            self.assertIn(key, result.details, msg=key)
        self.assertGreater(result.details['n_frames'], 100)
        # On a dummy driver, no conclusion is possible; on a real display
        # the verdict is whatever it is. Either way it is one of the three.
        self.assertIn(
            result.details['flip'], ('BLOCKING', 'NON_BLOCKING', 'INCONCLUSIVE')
        )
        self.assertIn(result.details['verdict'], ('ok', 'warning', 'error'))
        # Non-interactive: the tearing question was not asked
        self.assertIsNone(result.details['tearing_answer'])


if __name__ == '__main__':
    unittest.main()
