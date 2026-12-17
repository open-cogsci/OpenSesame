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


class Fixdot(BaseElement):

    """A fixation-dot element for the sketchpad."""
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
            ('x', None),
            ('y', None),
            ('color', sketchpad.var.get('foreground')),
            ('style', 'default'),
        ]
        super().__init__(sketchpad, string, defaults=defaults)

    def draw(self):
        """Draws the element to the canvas of the sketchpad."""
        properties = self.eval_properties()
        return self.canvas.fixdot(properties['x'], properties['y'],
                                  style=properties['style'],
                                  color=properties['color'])

# Alias for backwards compatibility
fixdot = Fixdot
