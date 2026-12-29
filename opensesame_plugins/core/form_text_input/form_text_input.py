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

from ..form_base.form_base import FormBase

default_script = """
set form_question 'Your question'
set form_title Title
set form_var response
set rows 1;1;6
set cols 1
widget 0 0 1 1 label text={form_title}
widget 0 1 1 1 label text={form_question} center=no
widget 0 2 1 1 text_input return_accepts=yes focus=yes var={form_var} stub=""
"""


class FormTextInput(FormBase):
    reference_doc = """# Reference for the body of a form_text_input item (without `define`).
set description "A simple text input form"
set timeout infinite
set cols "1"
set rows "1;1;1"
set form_var response
set form_title "Open question"
__form_question__
{question_text}
__end__
# Syntax: widget column row colspan rowspan type [options]
widget 0 0 1 1 label text="{form_title}"
widget 0 1 1 1 label center=no text="{form_question}"
widget 0 2 1 1 text_input focus=yes return_accepts=yes stub="" var="{form_var}"
"""

    initial_view = 'controls'
    # Included in the system diagnostics; the timeout avoids waiting for
    # input. See libopensesame.diagnostics.discovery.
    auto_diagnostics = {'timeout': 100}

    def __init__(self, name, experiment, string=None):
        if string is None or string.strip() == '':
            string = default_script
        super().__init__(name, experiment, string)
