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
import random
import unittest
from unittest.mock import patch

# The backends are selected through the experiment variables, so no display
# is needed for these tests; but the keyboard backend is imported through
# the legacy pygame machinery, which needs the dummy SDL drivers.
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

from libopensesame.experiment import Experiment  # noqa: E402
from openexp.backend import backend_guess, get_backend_class  # noqa: E402
from openexp._keyboard.auto_response import AutoResponse as AutoKeyboard  # noqa: E402
from openexp._mouse.auto_response import AutoResponse as AutoMouse  # noqa: E402


def _experiment():
    exp = Experiment(string=None)
    exp.var.canvas_backend = 'legacy'
    exp.var.keyboard_backend = 'auto_response'
    exp.var.mouse_backend = 'auto_response'
    return exp


class _Clock:

    """A clock that records sleeps and advances by the slept time, so that
    the response times that the backends report can be checked without a
    real display.
    """

    def __init__(self):
        self._time = 0.0
        self.sleeps = []

    def time(self):
        return self._time

    def sleep(self, ms):
        self.sleeps.append(ms)
        self._time += ms


class CheckSelection(unittest.TestCase):

    """
    desc:
        The backends are selected through the experiment variables, like any
        other backend, and are not part of the regular backend combinations.
    """

    def runTest(self):
        from openexp.backend import backend_info, backend_match

        exp = _experiment()
        self.assertEqual(backend_guess(exp, 'keyboard'), 'auto_response')
        self.assertEqual(backend_guess(exp, 'mouse'), 'auto_response')
        self.assertIs(get_backend_class(exp, 'keyboard'), AutoKeyboard)
        self.assertIs(get_backend_class(exp, 'mouse'), AutoMouse)
        # Not a selectable backend combination: a run with the emulated
        # backends does not match any of them.
        for info in backend_info().values():
            self.assertNotEqual(info['keyboard'], 'auto_response')
            self.assertNotEqual(info['mouse'], 'auto_response')
        self.assertEqual(backend_match(exp), 'custom')
        # A regular experiment is left alone.
        exp = Experiment(string=None)
        self.assertNotIn('keyboard_backend', exp.var)
        self.assertNotEqual(backend_guess(exp, 'keyboard'), 'auto_response')


class CheckKeyboardLogic(unittest.TestCase):

    """
    desc:
        Checks the emulated key presses: the response times, the keylist,
        the escape key and the timeout.
    """

    def draw_many(self, timeout=None, keylist=None, n=2000):
        """Draws n key presses. Returns the results, the response times (the
        time that the clock advanced per call, which is what an item
        computes as the response time) and the keys.
        """
        exp = _experiment()
        clock = _Clock()
        exp._clock = clock
        kb = AutoKeyboard(exp, timeout=timeout, keylist=keylist)
        results = [kb.get_key() for _ in range(n)]
        rts = [b - a for a, b in zip([0] + clock.sleeps, clock.sleeps)]
        return results, rts, clock.sleeps

    def runTest(self):
        # Without a timeout: a response time between 10 and 50 ms, and
        # never a timeout. (The timestamp of a key is the time on the
        # experiment clock when it was given, so the response time of a
        # key is the difference with the previous timestamp.)
        results, rts, sleeps = self.draw_many(timeout=None)
        self.assertTrue(all(key is not None for key, _ in results))
        self.assertEqual(len(sleeps), len(results))
        self.assertGreaterEqual(min(sleeps), 10)
        self.assertLessEqual(max(sleeps), 50)
        # With a timeout: a response time between 10 ms and a tenth of the
        # timeout, and a timeout in about 10% of the calls.
        results, rts, sleeps = self.draw_many(timeout=1000)
        self.assertGreaterEqual(min(sleeps), 10)
        self.assertLessEqual(max(sleeps), 100)
        n_timeouts = sum(1 for key, _ in results if key is None)
        self.assertGreater(n_timeouts, 0)
        self.assertLess(abs(n_timeouts / len(results) - 0.1), 0.05)
        # A short timeout cannot produce a response time below 10 ms.
        results, rts, sleeps = self.draw_many(timeout=20)
        self.assertGreaterEqual(min(sleeps), 10)
        self.assertLessEqual(max(sleeps), 20)
        # The key comes from the keylist, and escape is never returned.
        results, _, _ = self.draw_many(keylist=['z', 'x', 'escape'])
        keys = {key for key, _ in results if key is not None}
        self.assertTrue(keys.issubset({'z', 'x', 'Z', 'X'}))
        self.assertNotIn('escape', keys)
        self.assertEqual(keys, {'z', 'x', 'Z', 'X'})
        # Without a keylist, a common key is returned.
        results, _, _ = self.draw_many(keylist=None)
        keys = {key for key, _ in results if key is not None}
        self.assertTrue(keys.issubset(set(AutoKeyboard.DEFAULT_KEYLIST)))
        self.assertNotIn('escape', keys)
        # Response keywords of the call override the defaults of the object.
        exp = _experiment()
        exp._clock = _Clock()
        kb = AutoKeyboard(exp, timeout=None, keylist=['z'])
        key, _ = kb.get_key(timeout=1000, keylist=['q'])
        self.assertIn(key, ('q', 'Q', None))
        # The emulated response time is spent on the experiment clock, so
        # that an item computes a consistent response time from it.
        results, rts, sleeps = self.draw_many(timeout=None, n=1)
        self.assertEqual(len(sleeps), 1)
        self.assertGreaterEqual(sleeps[0], 10)
        self.assertLessEqual(sleeps[0], 50)
        self.assertEqual(results[0][1], sleeps[0])
        # A key release is emulated like a key press.
        key, _ = kb.get_key_release(keylist=['q'])
        self.assertIn(key, ('q', 'Q', None))
        # Input flushing and modifiers are inert.
        self.assertFalse(kb.flush())
        self.assertEqual(kb.get_mods(), [])
        self.assertNotIn('escape', kb.valid_keys())


class CheckMouseLogic(unittest.TestCase):

    """
    desc:
        Checks the emulated mouse clicks: the response times, the button
        list, the position within the display, and the timeout.
    """

    def draw_many(self, timeout=None, buttonlist=None, n=2000):
        """Draws n clicks. Returns (results, sleeps), where sleeps are the
        response times: the time that the clock advanced per call.
        """
        exp = _experiment()
        clock = _Clock()
        exp._clock = clock
        ms = AutoMouse(exp, timeout=timeout, buttonlist=buttonlist)
        results = [ms.get_click() for _ in range(n)]
        return results, clock.sleeps

    def runTest(self):
        exp = _experiment()
        width, height = exp.resolution()
        # Without a timeout, a click never times out; with a timeout, about
        # 10% of the clicks do.
        results, _ = self.draw_many(timeout=None)
        self.assertTrue(all(button is not None for button, _, _ in results))
        results, sleeps = self.draw_many(timeout=1000)
        n_timeouts = sum(1 for button, _, _ in results if button is None)
        self.assertGreater(n_timeouts, 0)
        self.assertLess(abs(n_timeouts / len(results) - 0.1), 0.05)
        self.assertGreaterEqual(min(sleeps), 10)
        self.assertLessEqual(max(sleeps), 100)
        # The button comes from the buttonlist, and the position lies within
        # the display (in uniform coordinates, where (0, 0) is the center).
        results, _ = self.draw_many(timeout=None, buttonlist=[1, 3])
        buttons = {button for button, _, _ in results}
        self.assertEqual(buttons, {1, 3})
        xs = [pos[0] for _, pos, _ in results]
        ys = [pos[1] for _, pos, _ in results]
        self.assertGreaterEqual(min(xs), -width / 2)
        self.assertLessEqual(max(xs), width / 2)
        self.assertGreaterEqual(min(ys), -height / 2)
        self.assertLessEqual(max(ys), height / 2)
        # Without a buttonlist, one of the three mouse buttons is returned.
        results, _ = self.draw_many(timeout=None, buttonlist=None)
        self.assertTrue({button for button, _, _ in results} <= {1, 2, 3})
        # Response keywords of the call override the defaults of the object.
        exp._clock = _Clock()
        ms = AutoMouse(exp, timeout=None, buttonlist=[1])
        button, _, _ = ms.get_click(timeout=1000, buttonlist=[3])
        self.assertIn(button, (3, None))
        # A click release is emulated like a click.
        button, pos, _ = ms.get_click_release()
        self.assertIn(button, (1, None))
        # Position queries and input flushing are inert.
        self.assertEqual(ms.get_pos()[0], (0, 0))
        self.assertEqual(ms.get_pressed(), (False, False, False))
        self.assertFalse(ms.flush())


class CheckPause(unittest.TestCase):

    """
    desc:
        A test run cannot show a pause screen, because nobody can dismiss it.
    """

    def runTest(self):
        from libopensesame.exceptions import UserAborted

        exp = Experiment(string=None)
        self.assertFalse(exp.auto_response)
        exp.auto_response = True
        with self.assertRaises(UserAborted):
            exp.pause()


if __name__ == '__main__':
    unittest.main()
