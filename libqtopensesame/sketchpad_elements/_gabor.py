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
from libopensesame.sketchpad_elements import Gabor as GaborRuntime
from libqtopensesame.widgets.sketchpad_inspector import (
    Property, ENV_OPTIONS, BG_OPTIONS
)
from libqtopensesame.misc.translate import translation_context
_ = translation_context(u'sketchpad', category=u'item')


class Gabor(BaseElement, GaborRuntime):

    EDITABLE_PROPERTIES = [
        Property(u'name', _(u'Name'), str),
        Property(u'show_if', _(u'Show if'), str,
                 widget=u'condition'),
        Property(u'x', _(u'X'), int, suffix=u' px'),
        Property(u'y', _(u'Y'), int, suffix=u' px'),
        Property(u'orient', _(u'Orientation'), float,
                 suffix=u'°'),
        Property(u'freq', _(u'Frequency'), float),
        Property(u'env', _(u'Envelope'), str,
                 widget=u'choice', options=ENV_OPTIONS),
        Property(u'size', _(u'Size'), int, min=1,
                 suffix=u' px'),
        Property(u'stdev', _(u'Standard deviation'), float),
        Property(u'phase', _(u'Phase'), float),
        Property(u'color1', _(u'Color 1'), str,
                 widget=u'color'),
        Property(u'color2', _(u'Color 2'), str,
                 widget=u'color'),
        Property(u'bgmode', _(u'Background'), str,
                 widget=u'choice', options=BG_OPTIONS),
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
