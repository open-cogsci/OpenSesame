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
import itertools
import unittest

from libopensesame.exceptions import InvalidValue
from openexp.synth import key_to_freq


class CheckSynth(unittest.TestCase):

    """
    desc: |
        Checks whether synth note-to-frequency conversions are sane.
    """
    def runTest(self):

        """
        desc:
            Checks chromatic semitones, enharmonic equivalents, octaves,
            numeric passthrough, and invalid notes.
        """
        chromatic = [
            'a1', 'a#1', 'b1', 'c1', 'c#1', 'd1',
            'd#1', 'e1', 'f1', 'f#1', 'g1', 'g#1',
        ]
        freqs = [key_to_freq(note) for note in chromatic]
        for i, (note, freq) in enumerate(zip(chromatic, freqs)):
            expected = 440.0 * (2 ** (i / 12))
            self.assertAlmostEqual(
                freq, expected, delta=0.5,
                msg=f'{note} should be near {expected:.2f} Hz, got {freq:.2f} Hz'
            )
        for low, high in itertools.pairwise(freqs):
            self.assertLess(low, high)
        for sharp, flat in [
            ('a#1', 'bb1'),
            ('c#1', 'db1'),
            ('d#1', 'eb1'),
            ('f#1', 'gb1'),
            ('g#1', 'ab1'),
        ]:
            self.assertEqual(key_to_freq(sharp), key_to_freq(flat))
        self.assertEqual(key_to_freq('d#1'), 622.25)
        self.assertEqual(key_to_freq('eb1'), 622.25)
        self.assertEqual(key_to_freq('eb2'), 1244.50)
        self.assertEqual(key_to_freq('a0'), 220.0)
        for octave in range(10):
            self.assertEqual(
                key_to_freq(f'a{octave}'), 440.0 * 2 ** (octave - 1))
        self.assertEqual(key_to_freq('c3'), 4 * key_to_freq('c1'))
        self.assertEqual(key_to_freq(440), 440)
        self.assertRaises(InvalidValue, key_to_freq, 'x1')
        self.assertRaises(InvalidValue, key_to_freq, 'a')


if __name__ == '__main__':
    unittest.main()
