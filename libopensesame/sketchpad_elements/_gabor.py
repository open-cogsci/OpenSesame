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
from libopensesame.sketchpad_elements._base_element import BaseElement


class Gabor(BaseElement):

    """A gabor-patch element for the sketchpad."""
    def __init__(self, sketchpad, string):
        """Constructor.

        Parameters
        ----------
        sketchpad
            A sketchpad object.
        string
            A definition string.
        """
        defaults = [
            ('x',		None),
            ('y',		None),
            ('orient',	0),
            ('freq',	.1),
            ('env',	'gaussian'),
            ('size', 	96),
            ('stdev',	12),
            ('phase',	0),
            ('color1',	'white'),
            ('color2', 'black'),
            ('bgmode',	'avg')
        ]
        super().__init__(sketchpad, string, defaults=defaults)

    def draw(self):
        """Draws the element to the canvas of the sketchpad."""
        properties = self.eval_properties()
        return self.canvas.gabor(properties['x'], properties['y'],
                                 properties['orient'], properties['freq'],
                                 env=properties['env'], size=properties['size'],
                                 stdev=properties['stdev'], phase=properties['phase'],
                                 col1=properties['color1'], col2=properties['color2'],
                                 bgmode=properties['bgmode'])


# Alias for backwards compatibility
gabor = Gabor
