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
from libopensesame.exceptions import InvalidValue
from openexp.sampler import Sampler as OpenExpSampler
from libopensesame.item import Item
from libopensesame.base_response_item import BaseResponseItem
from libopensesame.keyboard_response import KeyboardResponseMixin
from libopensesame.mouse_response import MouseResponseMixin


class Sampler(BaseResponseItem, KeyboardResponseMixin, MouseResponseMixin):
    """An item for sound-file playback."""

    description = 'Plays a sound file in .wav or .ogg format'
    is_oneshot_coroutine = True
    # Included in the system diagnostics. The harness puts a short sound file
    # named diagnostics.wav in the file pool. See
    # libopensesame.diagnostics.discovery.
    auto_diagnostics = {'sample': 'diagnostics.wav'}

    def reset(self):
        """See item."""
        self.var.sample = ''
        self.var.pan = 0
        self.var.pitch = 1
        self.var.fade_in = 0
        self.var.stop_after = 0
        self.var.volume = 1.0
        self.var.duration = 'sound'

    def process_response(self, response_args):
        """See base_response_item."""
        if self.var.duration == 'mouseclick':
            MouseResponseMixin.process_response(self, response_args)
            return
        super().process_response(response_args)

    def prepare_response_func(self):
        """See base_response_item."""
        if isinstance(self.var.duration, (int, float)):
            return self._prepare_sleep_func(self.var.duration)
        if self.var.duration == 'keypress':
            return KeyboardResponseMixin.prepare_response_func(self)
        if self.var.duration == 'mouseclick':
            return MouseResponseMixin.prepare_response_func(self)
        if self.var.duration == 'sound':
            return lambda: None
        raise InvalidValue(f'Invalid duration: {self.var.duration}')

    def prepare(self):
        """See item."""
        super().prepare()
        if safe_decode(self.var.sample).strip() == '':
            raise InvalidValue('No sample has been specified')
        sample = self.experiment.pool[self.var.sample]
        self.sampler = OpenExpSampler(self.experiment, sample)
        pan = self.var.pan
        if pan == -20:
            pan = 'left'
        elif pan == 20:
            pan = 'right'
        self.sampler.pan = pan
        self.sampler.volume = self.var.volume
        self.sampler.pitch = self.var.pitch
        self.sampler.fade_in = self.var.fade_in
        self.sampler.duration = self.var.stop_after
        self.sampler.block = self.var.duration == 'sound'

    def run(self):
        """See item."""
        self._t0 = self.set_item_onset()
        self.sampler.play()
        super().run()

    def coroutine(self):
        """See coroutines plug-in."""
        self.sampler.block = False
        yield
        self.set_item_onset()
        self.sampler.play()

    def var_info(self):
        """See item."""
        if self.var.get('duration', _eval=False, default='') in [
            'keypress',
            'mouseclick',
        ]:
            return super().var_info()
        return Item.var_info(self)


# Alias for backwards compatibility
sampler = Sampler
