"""
This file is part of openexp.

openexp is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

openexp is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with openexp.  If not, see <http://www.gnu.org/licenses/>.
"""
from libqtopensesame.sketchpad_elements._base_element import BaseElement
from libopensesame.sketchpad_elements import Gabor as GaborRuntime
from libqtopensesame.widgets.sketchpad_inspector import (
    Property, ENV_OPTIONS, BG_OPTIONS
)
from libqtopensesame.misc.translate import translation_context
_ = translation_context('sketchpad', category='item')


class Gabor(BaseElement, GaborRuntime):

    EDITABLE_PROPERTIES = [
        Property('name', _('Name'), str),
        Property('show_if', _('Show if'), str,
                 widget='condition'),
        Property('x', _('X'), int, suffix=' px'),
        Property('y', _('Y'), int, suffix=' px'),
        Property('orient', _('Orientation'), float,
                 suffix='°'),
        Property('freq', _('Frequency'), float),
        Property('env', _('Envelope'), str,
                 widget='choice', options=ENV_OPTIONS),
        Property('size', _('Size'), int, min=1,
                 suffix=' px'),
        Property('stdev', _('Standard deviation'), float),
        Property('phase', _('Phase'), float),
        Property('color1', _('Color 1'), str,
                 widget='color'),
        Property('color2', _('Color 2'), str,
                 widget='color'),
        Property('bgmode', _('Background'), str,
                 widget='choice', options=BG_OPTIONS),
    ]

    @classmethod
    def mouse_press(cls, sketchpad, pos):
        properties = {
            'x': pos[0],
            'y': pos[1],
            'show_if': 	sketchpad.current_show_if()
        }
        return Gabor(sketchpad, properties=properties)


# Alias for backwards compatibility
gabor = Gabor
