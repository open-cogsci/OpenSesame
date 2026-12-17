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
import os
from libopensesame.py3compat import *
from libqtopensesame.sketchpad_elements._base_element import BaseElement
from libopensesame.sketchpad_elements import Textline as TextlineRuntime
from libqtopensesame.widgets.sketchpad_inspector import Property
from libqtopensesame.dialogs.text_input import TextInput
from qtpy import QtCore, QtWidgets
from libqtopensesame.misc.translate import translation_context
_ = translation_context(u'sketchpad', category=u'item')


class Textline(BaseElement, TextlineRuntime):

    EDITABLE_PROPERTIES = [
        Property(u'name', _(u'Name'), str),
        Property(u'show_if', _(u'Show if'), str,
                 widget=u'condition'),
        Property(u'x', _(u'X'), int, suffix=u' px'),
        Property(u'y', _(u'Y'), int, suffix=u' px'),
        Property(u'text', _(u'Text'), str, widget=u'text'),
        Property(u'font_family', _(u'Font'), str,
                 widget=u'font'),
        Property(u'html', _(u'Parse HTML'), bool),
        Property(u'color', _(u'Color'), str,
                 widget=u'color'),
        Property(u'center', _(u'Center'), bool),
    ]


    r"""A textline element.
    See base_element for docstrings and function
    descriptions.
    """
    @classmethod
    def mouse_press(cls, sketchpad, pos):
        properties = {
            u'x':			pos[0],
            u'y':			pos[1],
            u'text':		cls.clean_text(_(u'Text'), escape=True),
            u'color': 		sketchpad.current_color(),
            u'center': 		sketchpad.current_center(),
            u'font_family': sketchpad.current_font_family(),
            u'font_size': 	sketchpad.current_font_size(),
            u'font_bold': 	sketchpad.current_font_bold(),
            u'font_italic': sketchpad.current_font_italic(),
            u'html':		sketchpad.current_html(),
            u'show_if': 	sketchpad.current_show_if()
        }
        # The text is edited in place right after the element has been placed
        # (see SketchpadEditor._add_element), so no dialog is needed here.
        return Textline(sketchpad, properties=properties)

    @staticmethod
    def clean_text(text, escape=False):
        r"""Cleans text by removing quotes and converting newlines to <br />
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
        text = text.replace(os.linesep, u'<br />')
        text = text.replace(u'\n', u'<br />')
        text = text.replace(u'"', u'')
        if escape:
            text = text.replace(u'\\', u'\\\\')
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
