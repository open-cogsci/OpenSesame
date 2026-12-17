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
from libopensesame.sketchpad_elements import Image as ImageRuntime
from libqtopensesame.widgets.sketchpad_inspector import Property
from libqtopensesame.misc.translate import translation_context
_ = translation_context(u'sketchpad', category=u'item')


class Image(BaseElement, ImageRuntime):

    EDITABLE_PROPERTIES = [
        Property(u'name', _(u'Name'), str),
        Property(u'show_if', _(u'Show if'), str,
                 widget=u'condition'),
        Property(u'x', _(u'X'), int, suffix=u' px'),
        Property(u'y', _(u'Y'), int, suffix=u' px'),
        Property(u'scale', _(u'Scale'), float, min=.01,
                 suffix=u' x'),
        Property(u'rotation', _(u'Rotation'), int,
                 min=-360, max=360, suffix=u'°'),
        Property(u'center', _(u'Center'), bool),
        Property(u'file', _(u'File'), str, widget=u'file'),
    ]


    r"""An image element.
    See base_element for docstrings and function
    descriptions.
    """
    @classmethod
    def mouse_press(cls, sketchpad, pos):

        from libqtopensesame.widgets import pool_widget
        _file = pool_widget.select_from_pool(sketchpad.main_window,
                                             parent=sketchpad._edit_widget)
        if _file == u'':
            return None
        properties = {
            u'x': pos[0],
            u'y': pos[1],
            u'file': _file,
            u'scale': sketchpad.current_scale(),
            u'rotation': sketchpad.current_rotation(),
            u'center': sketchpad.current_center(),
            u'show_if': sketchpad.current_show_if()
        }
        e = Image(sketchpad, properties=properties)
        return e

    @staticmethod
    def requires_center():
        return True

    @staticmethod
    def requires_scale():
        return True

    @staticmethod
    def requires_rotation():
        return True


# Alias for backwards compatibility
image = Image
