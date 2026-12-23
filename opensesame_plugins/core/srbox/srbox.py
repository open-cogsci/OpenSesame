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
from libopensesame.oslogging import oslogger
from libopensesame.base_response_item import BaseResponseItem
from openexp.keyboard import Keyboard
from .libsrbox import LibSrbox


class Srbox(BaseResponseItem):

    reference_doc = '''# Reference for srbox (unindented item body, without `define`).
# Collects buttons from a serial response box or compatible device.
set description "Collects input from a serial response box"
# Milliseconds or infinite.
set timeout infinite
# Semicolon-separated allowed button numbers; empty accepts all buttons.
set allowed_responses "1;2;3;4;5"
set correct_response "1"
# yes ignores buttons that were already pressed at response onset.
set require_state_change no
# Serial device name, or autodetect. Explicit names avoid autodetect freezes.
# Examples: /dev/ttyUSB0 or COM4.
set dev "autodetect"
# Semicolon-separated light numbers to encode during preparation. For direct
# light control, use srbox.send() from inline_script on compatible devices.
set lights "1;3"
# yes uses keyboard input and requires no serial hardware.
set _dummy no
# The first srbox item determines the shared device and dummy mode for
# subsequent srbox items.
'''

    process_feedback = True
    # Included in the system diagnostics in dummy mode, which uses the
    # keyboard backend and therefore needs a timeout. No serial-port
    # hardware is exercised. See libopensesame.diagnostics.discovery.
    auto_diagnostics = {'_dummy': 'yes', 'timeout': 100}
    auto_diagnostics_note = (
        'Dummy mode: no serial response box was exercised.'
    )

    def reset(self):
        self.var.timeout = 'infinite'
        self.var.lights = ''
        self.var.dev = 'autodetect'
        self.var._dummy = 'no'
        self.var.require_state_change = 'no'

    def validate_response(self, response):
        try:
            response = int(response)
        except (ValueError, TypeError):
            return False
        return 0 <= response <= 255

    def process_response(self, response_args):
        response, t1 = response_args
        if isinstance(response, list):
            response = response[0]
        super().process_response((safe_decode(response), t1))

    def _get_button_press(self):
        """Calls srbox.get_button_press() with the correct arguments."""
        return self.experiment.srbox.get_button_press(
            allowed_buttons=self._allowed_responses,
            timeout=self._timeout,
            require_state_change=self._require_state_change
        )

    def prepare_response_func(self):
        self._keyboard = Keyboard(self.experiment,
                                  keylist=self._allowed_responses,
                                  timeout=self._timeout)
        if self.var._dummy == 'yes':
            return self._keyboard.get_key
        # Prepare the device string
        dev = self.var.dev
        if dev == "autodetect":
            dev = None
        # Dynamically create an srbox instance
        if not hasattr(self.experiment, "srbox"):
            self.experiment.srbox = LibSrbox(self.experiment, dev)
            self.experiment.cleanup_functions.append(self.close)
            self.python_workspace['srbox'] = self.experiment.srbox
        # Prepare the light byte
        s = "010"  # Control string
        for i in range(5):
            if str(5 - i) in str(self.var.lights):
                s += "1"
            else:
                s += "0"
        self._lights = chr(int(s, 2))
        oslogger.debug("lights string set to %s (%s)" % (s, self.var.lights))
        if self._allowed_responses is not None:
            self._allowed_responses = [int(r) for r in self._allowed_responses]
        self._require_state_change = self.var.require_state_change == 'yes'
        return self._get_button_press

    def run(self):
        """See item."""
        self._keyboard.flush()
        if self.var._dummy != 'yes':
            self.experiment.srbox.start()
        super().run()
        if self.var._dummy != 'yes':
            self.experiment.srbox.stop()

    def close(self):
        """Neatly close the connection to the srbox."""
        if (
                not hasattr(self.experiment, "srbox") or
                self.experiment.srbox is None
        ):
            oslogger.debug("no active srbox")
            return
        try:
            self.experiment.srbox.close()
            self.experiment.srbox = None
            oslogger.debug("srbox closed")
        except Exception as e:
            oslogger.error("failed to close srbox")
