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
from pygame.locals import *
import pygame
from openexp._sampler.sampler import Sampler
from libopensesame.exceptions import SoundFileDoesNotExist, \
    UnsupportedSoundFileFormat, InvalidValue
from libopensesame.oslogging import oslogger
from libopensesame import misc
from openexp.keyboard import Keyboard
from openexp.backend import configurable
import os.path
try:
    import numpy
except:
    numpy = None
import pygame.mixer as mixer


class Legacy(Sampler):

    """This is a sampler backend built on top of PyGame. For function
    specifications and docstrings, see `openexp._sampler.sampler`.
    """
    # The settings variable is used by the GUI to provide a list of back-end
    # settings
    settings = {
        "sound_buf_size": {
            "name": "Sound buffer size",
            "description": "Size of the sound buffer (increase if playback is choppy)",
            "default": 1024
        },
        "sound_freq": {
            "name": "Sampling frequency",
            "description": "Determines the sampling rate",
            "default": 48000
        },
        "sound_sample_size": {
            "name": "Sample size",
            "description": "Determines the bith depth (negative = signed)",
            "default": -16
        },
        "sound_channels": {
            "name": "The number of sound channels",
            "description": "1 = mono, 2 = stereo",
            "default": 2
        },
    }

    def __init__(self, experiment, src, **playback_args):

        if src is not None:
            if isinstance(src, str):
                if not os.path.exists(src):
                    raise SoundFileDoesNotExist(src)
                if os.path.splitext(src)[1].lower() not in (".ogg", ".wav"):
                    raise UnsupportedSoundFileFormat(src)
            self.sound = mixer.Sound(src)
        Sampler.__init__(self, experiment, src, **playback_args)
        self.keyboard = Keyboard(experiment)
        self._channel = None

    def set_config(self, **cfg):

        if 'duration' in cfg and cfg['duration'] is None:
            cfg['duration'] = 0
        if 'fade_in' in cfg and cfg['fade_in'] is None:
            cfg['fade_in'] = 0
        Sampler.set_config(self, **cfg)
        if 'volume' in cfg:
            self.sound.set_volume(cfg['volume'])
        if 'pitch' in cfg:
            self.adjust_pitch(cfg['pitch'])
        if 'pan' in cfg:
            self.adjust_pan(cfg['pan'])

    def adjust_pitch(self, p):

        # On Android, numpy does not exist and this is not supported
        if numpy is None:
            return
        if type(p) not in (int, float) or p <= 0:
            raise InvalidValue(f'pitch should be a positive number, not {p}')
        if p == 1:
            return
        buf = pygame.sndarray.array(self.sound)
        _buf = []
        for i in range(int(float(len(buf)) / p)):
            _buf.append(buf[int(float(i) * p)])
        self.sound = pygame.sndarray.make_sound(
            numpy.array(_buf, dtype="int16"))

    def adjust_pan(self, p):

        # On Android, numpy does not exist and this is not supported
        if numpy is None:
            return
        if type(p) not in (int, float) and p not in ("left", "right"):
            raise InvalidValue(
                f'pan should be a number, "left" or "right", not {p}')
        if p == 0:
            return
        buf = pygame.sndarray.array(self.sound)
        for i in range(len(buf)):
            l = buf[i][0]
            r = buf[i][1]
            if p == "left":
                r = 0
            elif p == "right":
                l = 0
            elif p < 0:
                r = int(float(r) / abs(p))
            else:
                l = int(float(l) / p)
            buf[i][0] = l
            buf[i][1] = r
        self.sound = pygame.sndarray.make_sound(numpy.array(buf))

    @configurable
    def play(self, **playback_args):

        self._channel = self.sound.play(maxtime=self.duration,
                                        fade_ms=self.fade_in)
        if self.block:
            self.wait()

    def stop(self):

        if self._channel is None:
            return
        self._channel.stop()
        
    def pause(self):

        if self._channel is None:
            return
        self._channel.pause()

    def resume(self):

        if self._channel is None:
            return
        self._channel.unpause()

    def is_playing(self):

        if self._channel is None:
            return
        return self._channel.get_busy()

    def wait(self):

        if self._channel is None:
            return
        while self._channel.get_busy():
            self.keyboard.flush()

    @staticmethod
    def init_sound(experiment):

        oslogger.info(
            "sampling freq = %d, buffer size = %d"
            % (experiment.var.sound_freq, experiment.var.sound_buf_size)
        )
        if hasattr(mixer, 'get_init') and mixer.get_init():
            oslogger.warning('mixer already initialized, closing')
            pygame.mixer.quit()
        mixer.pre_init(experiment.var.sound_freq,
                       experiment.var.sound_sample_size,
                       experiment.var.sound_channels,
                       experiment.var.sound_buf_size)
        try:
            mixer.init()
        except pygame.error:
            oslogger.error('failed to initialize mixer')

    @staticmethod
    def close_sound(experiment):

        mixer.quit()


# Non PEP-8 alias for backwards compatibility
legacy = Legacy
