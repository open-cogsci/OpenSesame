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

from openexp.canvas import Canvas
from ..form_base.form_base import FormBase

default_script = """
__form_text__
You are about to participate in an experiment.

This experiment poses no known risks to your health and your name will not be associated with the findings.

Upon completion of your participation in this study you will be provided with a brief explanation of the question this study addresses.

If you have any questions not addressed by this consent form, please do not hesitate to ask.

You can stop at any time during experiment if you feel uncomfortable.
__end__
set form_title 'Consent form'
set checkbox_text 'I have read and understood the information shown above'
set accept_text 'Participate!'
set decline_text 'Do not participate'
set decline_message 'You need to accept the consent form to participate!'
set rows 1;4;1;1
widget 0 0 2 1 label text={form_title}
widget 0 1 2 1 label text={form_text} center=no
widget 0 2 2 1 checkbox text={checkbox_text} var=checkbox_status
widget 0 3 1 1 button text={accept_text} var=accept_status
widget 1 3 1 1 button text={decline_text}
"""


class FormConsent(FormBase):
    reference_doc = """# Reference for form_consent (unindented item body, without `define`).
# Repeats until the consent checkbox is checked and the accept button is clicked.
set description "A simple consent form"
set form_title "Consent form"
__form_text__
You are about to participate in an experiment.
You can stop at any time if you feel uncomfortable.
__end__
set checkbox_text "I have read and understood the information above"
set accept_text "Participate!"
set decline_text "Do not participate"
# Shown for five seconds whenever consent is not accepted.
set decline_message "You need to accept the consent form to participate!"
set rows "1;4;1;1"
set cols "1;1"
widget 0 0 2 1 label text="{form_title}"
widget 0 1 2 1 label text="{form_text}" center=no
widget 0 2 2 1 checkbox text="{checkbox_text}" var=checkbox_status
widget 0 3 1 1 button text="{accept_text}" var=accept_status
widget 1 3 1 1 button text="{decline_text}"
# Acceptance requires checkbox_status == checkbox_text and accept_status == yes.
# The form inherits the grid, spacing, margins, theme, and timeout settings of
# form_base; a timeout alone does not bypass the consent loop.
"""

    initial_view = 'controls'
    # Included in the system diagnostics. A timeout alone is not enough: the
    # run() loop repeats until the checkbox is ticked and accepted, so the
    # response variables are preset to make the first (timed-out) pass the
    # last one. See libopensesame.diagnostics.discovery.
    auto_diagnostics = {
        'timeout': 100,
        'checkbox_text': 'ok',
        'checkbox_status': 'ok',
        'accept_status': 'yes',
    }

    def __init__(self, name, experiment, string=None):
        if string is None or string.strip() == '':
            string = default_script
        super().__init__(name, experiment, string)

    def run(self):
        while True:
            super().run()
            if (
                self.var.get('checkbox_status') == self.var.get('checkbox_text')
                and self.var.get('accept_status') == 'yes'
            ):
                break
            c = Canvas(self.experiment)
            c.text(self.var.get('decline_message'))
            c.show()
            self.clock.sleep(5000)
