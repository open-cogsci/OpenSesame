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
from libopensesame.encoding import safe_decode
from libopensesame.exceptions import InvalidValue, InvalidFormScript
from libopensesame.item import Item
from libopensesame import widgets
from libqtopensesame.items.qtautoplugin import QtAutoPlugin


class FormMultipleChoice(Item):
    reference_doc = '''# Reference for the body of a form_multiple_choice item (without `define`).
set description "A simple multiple choice item"
set timeout infinite
set spacing 10
__question__
{question_text}
__end__
# One response option per line; variables in braces are allowed.
__options__
{question_option1}
{question_option2}
{question_option3}
__end__
set allow_multiple no
# When allow_multiple is no: yes advances on selection; no requires Ok.
set advance_immediately yes
# Selected options are stored as a semicolon-separated list in this variable.
set form_var response
set form_title "Multiple-choice question"
set button_text Ok
'''

    lazy_init = False
    # Included in the system diagnostics; the timeout avoids waiting for a
    # choice. See libopensesame.diagnostics.discovery.
    auto_diagnostics = {'timeout': 100}

    def reset(self):
        self.var.options = 'Yes\nNo\nMaybe'
        self.var.question = 'Your question'
        self.var.form_title = 'Form title'
        self.var.form_var = 'response'
        self.var.advance_immediately = 'yes'
        self.var.allow_multiple = 'yes'
        self.var.button_text = 'Ok'
        self.var.timeout = 'infinite'
        self.var.spacing = 10
        self.var.margins = '50;50;50;50'
        self.var._theme = 'gray'

    def run(self):
        # Parse the option list
        option_list = self.var.options.split('\n')  # split by return
        # Filter out empty options
        option_list = list(filter(lambda option: option != '', option_list))
        if not option_list:
            raise InvalidFormScript(
                'You must specify at least one response option')
        # Determine whether a button is shown and determine the number of rows
        rows = len(option_list) + 2
        if (
                self.var.advance_immediately == 'no' or
                self.var.allow_multiple == 'yes'
        ):
            show_button = True
            click_accepts = False
            rows += 1
        else:
            show_button = False
            click_accepts = True
        # Determine the group for the checkboxes
        if self.var.allow_multiple == 'no':
            group = 'response_group'
        else:
            group = None
        # The variable in which the response is stored
        var = self.var.form_var
        # Build the form
        try:
            margins = [
                float(i) for i in safe_decode(self.var.margins).split(';')
            ]
        except (ValueError, TypeError):
            raise InvalidValue(
                'margins should be numeric values separated by a semi-colon')
        if self.var.timeout == 'infinite':
            timeout = None
        else:
            timeout = self.var.timeout
        form = widgets.form(
            self.experiment,
            cols=1,
            rows=rows,
            spacing=self.var.spacing,
            margins=margins,
            theme=self.var._theme,
            item=self,
            timeout=timeout,
            clicks=self.var.form_clicks == 'yes'
        )
        form.set_widget(widgets.label(form, self.var.form_title), (0, 0))
        form.set_widget(widgets.label(form, self.var.question), (0, 1))
        i = 2
        for option in option_list:
            form.set_widget(
                widgets.checkbox(
                    form,
                    option,
                    group=group,
                    click_accepts=click_accepts,
                    var=var
                ),
                (0, i)
            )
            i += 1
        if show_button:
            form.set_widget(widgets.button(form, self.var.button_text), (0, i))
        form._exec()

    def var_info(self):
        return (super().var_info() + 
                [(self.var.form_var, '[Depends on response]')])


class QtFormMultipleChoice(FormMultipleChoice, QtAutoPlugin):

    def __init__(self, name, experiment, string=None):
        FormMultipleChoice.__init__(self, name, experiment, string)
        QtAutoPlugin.__init__(self, __file__)
        self.custom_interactions()

    def apply_edit_changes(self):
        if not super().apply_edit_changes() or self.lock:
            return False
        self.custom_interactions()
        return True

    def auto_edit_widget(self):
        super().auto_edit_widget()
        self.custom_interactions()

    def custom_interactions(self):
        """
        The advance_immediately option is not applicable if multiple items can
        be selected.
        """
        self.checkbox_advance_immediately.setEnabled(
            self.var.get('allow_multiple') == 'no')
        self.line_edit_button_text.setEnabled(
            self.var.get('allow_multiple') == 'yes' or
            self.var.get('advance_immediately') == 'no')
