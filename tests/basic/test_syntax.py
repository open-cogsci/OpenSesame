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
from libopensesame.experiment import experiment
from libopensesame.exceptions import OSException

class check_syntax(unittest.TestCase):

    """
    desc:
        Checks whether OpenSesame syntax is correctly parsed
    """
    def checkCmd(self, s, cmd, arglist, kwdict):

        print('Checking: %s' % s)
        _cmd, _arglist, _kwdict = self.exp.syntax.parse_cmd(s)
        print(_cmd, _arglist, _kwdict)
        self.assertEqual(cmd, _cmd)
        self.assertEqual(arglist, _arglist)
        self.assertEqual(kwdict, _kwdict)
        self.assertEqual(
            s,
            self.exp.syntax.create_cmd(_cmd, _arglist, _kwdict)
        )

    def checkEvalText(self, sIn, sOut):

        print('Checking: %s -> %s' % (sIn, sOut))
        self.assertEqual(self.exp.syntax.eval_text(sIn), sOut)

    def checkCnd(self, sIn, sOut):

        print('Checking: %s -> %s' % (sIn, sOut))
        self.assertEqual(
            self.exp.syntax.compile_cond(sIn, bytecode=False),
            sOut
        )

    def runTest(self):

        """
        desc:
            Walk through the test
        """
        self.exp = experiment()
        self.checkCmd('widget 0 0 1 1 label text="Tést 123"',
            'widget', [0, 0, 1, 1, 'label'],
            {'text' : 'Tést 123'})
        self.checkCmd('test', 'test',	[], {})
        self.checkCmd('set test "c:\\\\" x="d:\\\\"',
            'set', ['test', 'c:\\'], {'x' : 'd:\\'})
        self.checkCmd('test "\\"quoted\\""',
            'test', ['\"quoted\"'], {})
        self.checkCmd('test test="\\"quoted\\""', 'test', [],
            {'test' : '\"quoted\"'},)
        self.checkCmd(
            'draw textline text=1',
            'draw',
            ['textline'],
            {'text': 1}
        )
        with self.assertRaises(OSException):
            print('Testing exception ...')
            self.checkCmd('widget 0 0 1 1 label text="Tést 123',
                'widget', [0, 0, 1, 1, 'label'],
                {'text' : 'Tést 123'})
        self.checkEvalText(r'\\[width] = \[width] = [width]',
            r'\1024 = [width] = 1024')
        self.checkEvalText('[no var]', '[no var]')
        self.checkEvalText('[nóvar]', '[nóvar]')
        self.checkEvalText('\[width]', '[width]')
        self.checkEvalText(r'\\[width]', r'\1024')
        self.checkEvalText('[width] x [height]', '1024 x 768')
        self.checkEvalText('[=10*10]', '100')
        self.checkEvalText(r'\[=10*10]', '[=10*10]')
        self.checkEvalText(r'\\[=10*10]', r'\100')
        self.checkEvalText('[=u"tést"]', 'tést')
        self.checkEvalText('[="\[test\]"]', '[test]')
        self.checkCnd('[width] > 100', 'var.width > 100')
        self.checkCnd('[width] >= 100', 'var.width >= 100')
        self.checkCnd('[width] <= 100', 'var.width <= 100')
        self.checkCnd('always', 'True')
        self.checkCnd('ALWAYS', 'True')
        self.checkCnd('never', 'False')
        self.checkCnd('NEVER', 'False')
        self.checkCnd('[width] = 1024', 'var.width == 1024')
        self.checkCnd('[width] = 1024 and [height] == 768',
            'var.width == 1024 and var.height == 768')
        self.checkCnd('=var.width > 100', 'var.width > 100')
        # As of OpenSesame 4.0, conditional expressions that don't contain
        # variable references, always, or never, are no longer compiled and
        # thus quotes are no longer added.
        # self.checkCnd(u'"yes" = yes', u'"yes" == "yes"')
        # self.checkCnd(u'yes = \'yes\'', u'"yes" == \'yes\'')
        # self.checkCnd(u'"y\'es" = \'y"es\'', u'"y\'es" == \'y"es\'')
        self.checkCnd('("a b c" = abc) or (x != 10) and ([width] == 100)',
            '("a b c" == "abc") or ("x" != 10) and (var.width == 100)')
        self.checkCnd(
            '[text] = has_underscore',
            'var.text == "has_underscore"'
        )

if __name__ == '__main__':
    unittest.main()
