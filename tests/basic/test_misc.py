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

import unittest
from libopensesame.misc import yes_no_to_bool


class CheckYesNoToBool(unittest.TestCase):
    """
    desc: |
        Checks whether yes/no experiment variables are correctly converted
        to booleans, including legacy Python booleans (True/False) that were
        incorrectly saved by the General tab.
    """

    def runTest(self):
        """
        desc:
            Checks various yes/no variable values.
        """
        for val, expected in [
            ('yes', True),
            ('no', False),
            ('Yes', True),
            ('NO', False),
            ('true', True),
            ('false', False),
            (True, True),
            (False, False),
            ('True', True),
            ('False', False),
            ('1', False),
            ('0', False),
            (None, False),
            ('', False),
        ]:
            self.assertEqual(
                yes_no_to_bool(val),
                expected,
                msg='%r should convert to %s' % (val, expected),
            )
