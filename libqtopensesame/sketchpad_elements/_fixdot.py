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
from libopensesame.sketchpad_elements import Fixdot as FixdotRuntime
from libqtopensesame.widgets.sketchpad_inspector import Property
from libqtopensesame.misc.translate import translation_context
_ = translation_context('sketchpad', category='item')


class Fixdot(BaseElement, FixdotRuntime):

    EDITABLE_PROPERTIES = [
        Property('name', _('Name'), str),
        Property('show_if', _('Show if'), str,
                 widget='condition'),
        Property('x', _('X'), int, suffix=' px'),
        Property('y', _('Y'), int, suffix=' px'),
        Property('color', _('Color'), str,
                 widget='color'),
        Property('style', _('Style'), str,
                 widget='choice',
                 options=[(_('Open medium (default)'), 'default'),
                          (_('Open large'), 'open-large'),
                          (_('Open medium'), 'open-medium'),
                          (_('Open small'), 'open-small'),
                          (_('Filled large'), 'filled-large'),
                          (_('Filled medium'), 'filled-medium'),
                          (_('Filled small'), 'filled-small'),
                          (_('Cross large'), 'cross-large'),
                          (_('Cross medium'), 'cross-medium'),
                          (_('Cross small'), 'cross-small')]),
    ]


    r"""A fixdot element.
    See base_element for docstrings and function
    descriptions.
    """
    @classmethod
    def mouse_press(cls, sketchpad, pos):

        properties = {
            'x':		pos[0],
            'y':		pos[1],
            'color': 	sketchpad.current_color(),
            'show_if': sketchpad.current_show_if()
        }
        e = Fixdot(sketchpad, properties=properties)
        return e

    @staticmethod
    def requires_color():
        return True


# Alias for backwards compatibility
fixdot = Fixdot
