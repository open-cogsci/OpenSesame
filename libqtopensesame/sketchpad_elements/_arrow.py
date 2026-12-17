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
from libopensesame.sketchpad_elements import Arrow as ArrowRuntime
from libqtopensesame.widgets.sketchpad_inspector import Property
from libqtopensesame.misc.translate import translation_context
_ = translation_context('sketchpad', category='item')


class Arrow(BaseLineArrow, ArrowRuntime):

    EDITABLE_PROPERTIES = [
        Property('name', _('Name'), str),
        Property('show_if', _('Show if'), str,
                 widget='condition'),
        Property('x1', _('X start'), int, suffix=' px'),
        Property('y1', _('Y start'), int, suffix=' px'),
        Property('x2', _('X end'), int, suffix=' px'),
        Property('y2', _('Y end'), int, suffix=' px'),
        Property('arrow_head_width', _('Head width'), int, min=1, suffix=' px'),
        Property('arrow_body_width', _('Body width'), float, min=0, max=1, suffix=' prop'),
        Property('arrow_body_length', _('Body length'), float, min=0, max=1, suffix=' prop'),
        Property('color', _('Color'), str,
                 widget='color'),
        Property('penwidth', _('Penwidth'), int, min=1,
                 suffix=' px'),
        Property('fill', _('Fill'), bool),
    ]


    r"""An arrow element.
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
            'x1':					cls.pos_start[0],
            'y1':					cls.pos_start[1],
            'x2':					pos[0],
            'y2':					pos[1],
            'color': 				sketchpad.current_color(),
            'penwidth': 			sketchpad.current_penwidth(),
            'arrow_head_width':	sketchpad.current_arrow_head_width(),
            'arrow_body_width':	sketchpad.current_arrow_body_width(),
            'arrow_body_length':	sketchpad.current_arrow_body_length(),
            'fill':				sketchpad.current_fill(),
            'show_if':				sketchpad.current_show_if()
        }
        e = Arrow(sketchpad, properties=properties)
        cls.pos_start = None
        sketchpad.canvas.removeItem(cls.preview)
        return e

    @staticmethod
    def requires_arrow_head_width():
        return True

    @staticmethod
    def requires_arrow_body_width():
        return True

    @staticmethod
    def requires_arrow_body_length():
        return True

    @staticmethod
    def requires_fill():
        return True


# Alias for backwards compatibility
arrow = Arrow
