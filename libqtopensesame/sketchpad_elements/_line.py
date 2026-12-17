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
from libqtopensesame.sketchpad_elements._base_line_arrow import BaseLineArrow
from libopensesame.sketchpad_elements import Line as LineRuntime
from libqtopensesame.widgets.sketchpad_inspector import Property
from libqtopensesame.misc.translate import translation_context
_ = translation_context('sketchpad', category='item')


class Line(BaseLineArrow, LineRuntime):

    EDITABLE_PROPERTIES = [
        Property('name', _('Name'), str),
        Property('show_if', _('Show if'), str,
                 widget='condition'),
        Property('x1', _('X start'), int, suffix=' px'),
        Property('y1', _('Y start'), int, suffix=' px'),
        Property('x2', _('X end'), int, suffix=' px'),
        Property('y2', _('Y end'), int, suffix=' px'),
        Property('color', _('Color'), str,
                 widget='color'),
        Property('penwidth', _('Penwidth'), int, min=1,
                 suffix=' px'),
    ]


    r"""A line element.
    See base_element for docstrings and function
    descriptions.
    """
    @classmethod
    def mouse_release(cls, sketchpad, pos):

        if cls.pos_start is None:
            return
        dx = pos[0] - cls.pos_start[0]
        dy = pos[1] - cls.pos_start[1]
        if abs(dx) < 1 and abs(dy) < 1:
            cls.pos_start = None
            sketchpad.canvas.removeItem(cls.preview)
            return
        properties = {
            'x1':		cls.pos_start[0],
            'y1':		cls.pos_start[1],
            'x2':		pos[0],
            'y2':		pos[1],
            'color': 	sketchpad.current_color(),
            'penwidth': sketchpad.current_penwidth(),
            'show_if': sketchpad.current_show_if()
        }
        e = Line(sketchpad, properties=properties)
        cls.pos_start = None
        sketchpad.canvas.removeItem(cls.preview)
        return e


# Alias for backwards compatibility
line = Line
