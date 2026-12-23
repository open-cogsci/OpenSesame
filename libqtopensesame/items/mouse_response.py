"""
This file is part of OpenSesame.

OpenSesame is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

OpenSesame is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with OpenSesame.  If not, see <http://www.gnu.org/licenses/>.
"""
from libopensesame.mouse_response import MouseResponse as MouseResponseRuntime
from libqtopensesame.items.qtitem import QtItem
from libqtopensesame.validators import TimeoutValidator
from libqtopensesame.misc.translate import translation_context
from libqtopensesame._input.item_combobox import ItemComboBox
from libqtopensesame.items.feedpad import Feedpad
_ = translation_context('mouse_response', category='item')


class MouseResponse(MouseResponseRuntime, QtItem):
    """mouse_response item GUI"""

    reference_doc = '''# Reference for the body of a mouse_response item (without `define`).
set description "Collects mouse responses"
set timeout infinite
set show_cursor yes
# Optional sketchpad for region-of-interest analysis. Names of elements under
# the clicked position are stored in cursor_roi.
set linked_sketchpad sketchpad_with_named_elements
# Collect on mouseclick or mouserelease.
set event_type mouseclick
# Optional expected button; otherwise the global correct_response is used.
set correct_response "{my_correct_response}"
# Semicolon-separated allowed buttons; other buttons are ignored.
set allowed_responses "left_button;right_button"
set flush yes
'''
    description = _('Collects mouse responses')
    help_url = 'manual/response/mouse'
    lazy_init = True

    def __init__(self, name, experiment, string=None):
        """Constructor

        Parameters
        ----------
        name
            The item name.
        experiment
            The experiment object.
        string, optional
            The item definition string, or None for default initialization.
        """
        MouseResponseRuntime.__init__(self, name, experiment, string)
        QtItem.__init__(self)

    def init_edit_widget(self):
        """Initialize controls."""
        super().init_edit_widget(stretch=True)
        self.add_line_edit_control(
            var='correct_response',
            label=_('Correct response'),
            info=_('Leave empty to use "correct_response"')
        )
        self.add_line_edit_control(
            var='allowed_responses',
            label=_('Allowed responses'),
            info=_('Separated by semicolons, e.g. "left_button;right_button"')
        )
        self.add_line_edit_control(
            var='timeout',
            label=_('Timeout'),
            tooltip=_('In milliseconds or "infinite"'),
            validator=TimeoutValidator(self)
        )
        self._combobox_sketchpad = ItemComboBox(
            self.main_window,
            filter_fnc=lambda item: isinstance(
                self.experiment.items[item],
                Feedpad
            )
        )
        self._combobox_sketchpad.activated.connect(self.apply_edit_changes)
        self.auto_combobox['linked_sketchpad'] = self._combobox_sketchpad
        self.add_control(
            label=_('Linked sketchpad'),
            widget=self._combobox_sketchpad,
            info=_('Elements define regions of interest')
        )
        self.add_combobox_control(
            var='event_type',
            label=_('Event type'),
            options=[
                'mouseclick',
                'mouserelease'
            ]
        )
        self.add_checkbox_control(
            var='show_cursor',
            label=_('Visible mouse cursor')
        )
        self.add_checkbox_control(
            var='flush',
            label=_('Flush pending mouse clicks')
        )

    def edit_widget(self):
        self._combobox_sketchpad.refresh()
        QtItem.edit_widget(self)

    def rename(self, from_name, to_name):
        QtItem.rename(self, from_name, to_name)
        if self.var.linked_sketchpad == from_name:
            self.var.linked_sketchpad = to_name

    def delete(self, item_name, item_parent=None, index=None):
        if self.var.linked_sketchpad == item_name:
            self.var.linked_sketchpad = ''


# Alias for backwards compatibility
mouse_response = MouseResponse
