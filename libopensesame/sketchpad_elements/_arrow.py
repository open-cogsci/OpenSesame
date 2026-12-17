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


class Arrow(BaseElement):

    """An arrow element for the sketchpad."""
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
            ('x1', None),
            ('y1', None),
            ('x2', None),
            ('y2', None),
            ('arrow_head_width', 30),
            ('arrow_body_width', 0.5),
            ('arrow_body_length', 0.8),
            ('color', sketchpad.var.foreground),
            ('penwidth', 1),
            ('fill', True),
        ]
        super().__init__(sketchpad, string, defaults=defaults)

    def draw(self):
        """Draws the element to the canvas of the sketchpad."""
        properties = self.eval_properties()
        return self.canvas.arrow(properties['x1'], properties['y1'],
                                 properties['x2'], properties['y2'],
                                 color=properties['color'],
                                 penwidth=properties['penwidth'],
                                 head_width=properties['arrow_head_width'],
                                 body_width=properties['arrow_body_width'],
                                 body_length=properties['arrow_body_length'],
                                 fill=properties['fill'])


# Alias for backwards compatibility
arrow = Arrow
