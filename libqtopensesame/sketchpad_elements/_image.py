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
from libopensesame.sketchpad_elements import Image as ImageRuntime
from libqtopensesame.widgets.sketchpad_inspector import Property
from libqtopensesame.misc.translate import translation_context
_ = translation_context('sketchpad', category='item')


class Image(BaseElement, ImageRuntime):

    EDITABLE_PROPERTIES = [
        Property('name', _('Name'), str),
        Property('show_if', _('Show if'), str,
                 widget='condition'),
        Property('x', _('X'), int, suffix=' px'),
        Property('y', _('Y'), int, suffix=' px'),
        Property('scale', _('Scale'), float, min=.01,
                 suffix=' x'),
        Property('rotation', _('Rotation'), int,
                 min=-360, max=360, suffix='°'),
        Property('center', _('Center'), bool),
        Property('file', _('File'), str, widget='file'),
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
        if _file == '':
            return None
        properties = {
            'x': pos[0],
            'y': pos[1],
            'file': _file,
            'scale': sketchpad.current_scale(),
            'rotation': sketchpad.current_rotation(),
            'center': sketchpad.current_center(),
            'show_if': sketchpad.current_show_if()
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
