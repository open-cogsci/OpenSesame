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
import os
from libqtopensesame.sketchpad_elements._base_element import BaseElement
from libopensesame.sketchpad_elements import Textline as TextlineRuntime
from libqtopensesame.widgets.sketchpad_inspector import Property
from libqtopensesame.dialogs.text_input import TextInput
from qtpy import QtCore, QtWidgets
from libqtopensesame.misc.translate import translation_context
_ = translation_context('sketchpad', category='item')


class Textline(BaseElement, TextlineRuntime):

    EDITABLE_PROPERTIES = [
        Property('name', _('Name'), str),
        Property('show_if', _('Show if'), str,
                 widget='condition'),
        Property('x', _('X'), int, suffix=' px'),
        Property('y', _('Y'), int, suffix=' px'),
        Property('text', _('Text'), str, widget='text'),
        Property('font_family', _('Font'), str,
                 widget='font'),
        Property('html', _('Parse HTML'), bool),
        Property('color', _('Color'), str,
                 widget='color'),
        Property('center', _('Center'), bool),
    ]


    r"""A textline element.
    See base_element for docstrings and function
    descriptions.
    """
    @classmethod
    def mouse_press(cls, sketchpad, pos):
        properties = {
            'x':			pos[0],
            'y':			pos[1],
            'text':		cls.clean_text(_('Text'), escape=True),
            'color': 		sketchpad.current_color(),
            'center': 		sketchpad.current_center(),
            'font_family': sketchpad.current_font_family(),
            'font_size': 	sketchpad.current_font_size(),
            'font_bold': 	sketchpad.current_font_bold(),
            'font_italic': sketchpad.current_font_italic(),
            'html':		sketchpad.current_html(),
            'show_if': 	sketchpad.current_show_if()
        }
        # The text is edited in place right after the element has been placed
        # (see SketchpadEditor._add_element), so no dialog is needed here.
        return Textline(sketchpad, properties=properties)

    @staticmethod
    def clean_text(text, escape=False):
        """Cleans text by removing quotes and converting newlines to <br />
        tags.

        Parameters
        ----------
        text
            The text to clean.
        typeescape, optional
            Indicates whether slashes should be escaped.
        type, optional
            bool

        Returns
        -------
        unicode
            Clean text.
        """
        text = str(text)
        text = text.replace(os.linesep, '<br />')
        text = text.replace('\n', '<br />')
        text = text.replace('"', '')
        if escape:
            text = text.replace('\\', '\\\\')
        return text

    @staticmethod
    def requires_text():
        return True

    @staticmethod
    def requires_color():
        return True

    @staticmethod
    def requires_center():
        return True


# Alias for backwards compatibility
textline = Textline
