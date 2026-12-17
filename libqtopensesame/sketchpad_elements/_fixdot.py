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
from libqtopensesame.sketchpad_elements._base_element import BaseElement
from libopensesame.sketchpad_elements import Fixdot as FixdotRuntime
from libqtopensesame.widgets.sketchpad_inspector import Property
from libqtopensesame.misc.translate import translation_context
_ = translation_context(u'sketchpad', category=u'item')


class Fixdot(BaseElement, FixdotRuntime):

    EDITABLE_PROPERTIES = [
        Property(u'name', _(u'Name'), str),
        Property(u'show_if', _(u'Show if'), str,
                 widget=u'condition'),
        Property(u'x', _(u'X'), int, suffix=u' px'),
        Property(u'y', _(u'Y'), int, suffix=u' px'),
        Property(u'color', _(u'Color'), str,
                 widget=u'color'),
        Property(u'style', _(u'Style'), str,
                 widget=u'choice',
                 options=[(_(u'Open medium (default)'), u'default'),
                          (_(u'Open large'), u'open-large'),
                          (_(u'Open medium'), u'open-medium'),
                          (_(u'Open small'), u'open-small'),
                          (_(u'Filled large'), u'filled-large'),
                          (_(u'Filled medium'), u'filled-medium'),
                          (_(u'Filled small'), u'filled-small'),
                          (_(u'Cross large'), u'cross-large'),
                          (_(u'Cross medium'), u'cross-medium'),
                          (_(u'Cross small'), u'cross-small')]),
    ]


    r"""A fixdot element.
    See base_element for docstrings and function
    descriptions.
    """
    @classmethod
    def mouse_press(cls, sketchpad, pos):

        properties = {
            u'x':		pos[0],
            u'y':		pos[1],
            u'color': 	sketchpad.current_color(),
            u'show_if': sketchpad.current_show_if()
        }
        e = Fixdot(sketchpad, properties=properties)
        return e

    @staticmethod
    def requires_color():
        return True


# Alias for backwards compatibility
fixdot = Fixdot
