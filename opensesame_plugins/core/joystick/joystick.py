"""
This file is part of OpenSesame.

OpenSesame is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

OpenSesame is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with OpenSesame. If not, see <http://www.gnu.org/licenses/>.
"""
from libopensesame.encoding import safe_decode
from libopensesame.base_response_item import BaseResponseItem
from openexp.keyboard import Keyboard


class Joystick(BaseResponseItem):

    reference_doc = '''# Reference for joystick (unindented item body, without `define`).
# Collects a button from a joystick/gamepad, or numeric keys in dummy mode.
set description "Collects input from a joystick or gamepad"
# Milliseconds or infinite.
set timeout infinite
# Semicolon-separated button numbers; empty accepts the device defaults.
set allowed_responses "1;2;3"
# Optional expected button number(s), used to compute `correct`.
set correct_response "1"
# Device index when multiple joysticks are connected.
set _device 0
# yes uses numeric keyboard input and requires no joystick hardware.
set _dummy no
# Responses update response, response_time, correct, acc, and avg_rt.
# The joystick object also supports axes, balls, and hats through inline_script.
'''

    process_feedback = True
    # Included in the system diagnostics in dummy mode, which uses the
    # keyboard backend and therefore needs a timeout. No joystick hardware is
    # exercised. See libopensesame.diagnostics.discovery.
    auto_diagnostics = {'_dummy': 'yes', 'timeout': 100}
    auto_diagnostics_note = (
        'Dummy mode: no joystick hardware was exercised.'
    )

    def reset(self):
        self.var.timeout = 'infinite'
        self.var.allowed_responses = ''
        self.var._dummy = 'no'
        self.var._device = 0

    def validate_response(self, response):
        try:
            response = int(response)
        except ValueError:
            return False
        return response >= 0 or response <= 255

    def _get_button_press(self):
        """Calls libjoystick.get_button_press() with the correct arguments."""
        return self.experiment.joystick.get_joybutton(
            joybuttonlist=self._allowed_responses,
            timeout=self._timeout
        )

    def prepare_response_func(self):
        self._keyboard = Keyboard(
            self.experiment,
            keylist=(
                self._allowed_responses if self._allowed_responses
                else list(range(0, 10))  # Only numeric keys
            ),
            timeout=self._timeout
        )
        if self.var._dummy == 'yes':
            return self._keyboard.get_key
        # Dynamically load a joystick instance
        if not hasattr(self.experiment, 'joystick'):
            from .libjoystick import LibJoystick
            self.experiment.joystick = LibJoystick(self.experiment, 
                                                   device=self.var._device)
            self.python_workspace['joystick'] = self.experiment.joystick
        if self._allowed_responses is not None:
            self._allowed_responses = [int(r) for r in self._allowed_responses]
        return self._get_button_press

    def response_matches(self, test, ref):
        return safe_decode(test) in ref

    def coroutine(self):
        if self.var._dummy == 'yes':
            self._keyboard.timeout = 0
        else:
            self._timeout = 0
        alive = True
        yield
        self._t0 = self.set_item_onset()
        while alive:
            button, time = self._collect_response()
            if button is not None:
                break
            alive = yield
        self.process_response((button, time))
