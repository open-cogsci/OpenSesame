# -*- coding:utf-8 -*-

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
from libopensesame.py3compat import *
from libqtopensesame.sketchpad_elements._base_line_arrow import BaseLineArrow
from libopensesame.sketchpad_elements import Arrow as ArrowRuntime
from libqtopensesame.widgets.sketchpad_inspector import Property
from libqtopensesame.misc.translate import translation_context
_ = translation_context(u'sketchpad', category=u'item')


class Arrow(BaseLineArrow, ArrowRuntime):

    EDITABLE_PROPERTIES = [
        Property(u'name', _(u'Name'), str),
        Property(u'show_if', _(u'Show if'), str,
                 widget=u'condition'),
        Property(u'x1', _(u'X start'), int, suffix=u' px'),
        Property(u'y1', _(u'Y start'), int, suffix=u' px'),
        Property(u'x2', _(u'X end'), int, suffix=u' px'),
        Property(u'y2', _(u'Y end'), int, suffix=u' px'),
        Property(u'arrow_head_width', _(u'Head width'), int, min=1, suffix=u' px'),
        Property(u'arrow_body_width', _(u'Body width'), float, min=0, max=1, suffix=u' prop'),
        Property(u'arrow_body_length', _(u'Body length'), float, min=0, max=1, suffix=u' prop'),
        Property(u'color', _(u'Color'), str,
                 widget=u'color'),
        Property(u'penwidth', _(u'Penwidth'), int, min=1,
                 suffix=u' px'),
        Property(u'fill', _(u'Fill'), bool),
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
            u'x1':					cls.pos_start[0],
            u'y1':					cls.pos_start[1],
            u'x2':					pos[0],
            u'y2':					pos[1],
            u'color': 				sketchpad.current_color(),
            u'penwidth': 			sketchpad.current_penwidth(),
            u'arrow_head_width':	sketchpad.current_arrow_head_width(),
            u'arrow_body_width':	sketchpad.current_arrow_body_width(),
            u'arrow_body_length':	sketchpad.current_arrow_body_length(),
            u'fill':				sketchpad.current_fill(),
            u'show_if':				sketchpad.current_show_if()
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
