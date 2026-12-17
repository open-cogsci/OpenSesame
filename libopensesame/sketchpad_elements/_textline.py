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
from libopensesame.misc import yes_no_to_bool
from libopensesame.sketchpad_elements._base_element import BaseElement


class Textline(BaseElement):

    """A text element for the sketchpad."""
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
            ('text', None),
            ('center', 1),
            ('color', sketchpad.var.get('foreground')),
            ('font_family', sketchpad.var.get('font_family')),
            ('font_size', sketchpad.var.get('font_size')),
            ('font_bold', sketchpad.var.get('font_bold')),
            ('font_italic', sketchpad.var.get('font_italic')),
            ('html', 'yes'),
        ]
        super().__init__(sketchpad, string, defaults=defaults)

    def draw(self):
        """Draws the element to the canvas of the sketchpad."""
        properties = self.eval_properties()
        return self.canvas.text(properties['text'],
                                center=properties['center'] == 1,
                                x=properties['x'], y=properties['y'],
                                color=properties['color'],
                                html=properties['html'] == 'yes',
                                font_family=properties['font_family'],
                                font_size=properties['font_size'],
                                font_italic=yes_no_to_bool(properties['font_italic']),
                                font_bold=yes_no_to_bool(properties['font_bold']))


# Alias for backwards compatibility
textline = Textline
