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

from collections import OrderedDict
from libopensesame.oslogging import oslogger
from libopensesame.exceptions import OSException, InvalidValue
from openexp.backend import configurable
from openexp._canvas.canvas import Canvas
from openexp._coordinates.psycho import Psycho as PsychoCoordinates
from openexp.color import Color
from openexp.canvas_elements import Rect
from psychopy import visual, event, core, logging, plugins

# Store the experiment as a singleton, to be used in the _time() function
_experiment = None
# Store the old display gamma value
_old_gamma = None


class Psycho(Canvas, PsychoCoordinates):
    """This is a canvas backend built on top of PsychoPy (with Pyglet). For
    function specifications and docstrings, see `openexp._canvas.canvas`.
    """

    # The settings variable is used by the GUI to provide a list of back-end
    # settings
    settings = {
        'psychopy_waitblanking': {
            'name': 'Wait for blanking',
            'description': 'Block until the display has been shown',
            'default': 'yes',
        },
        'psychopy_monitor': {
            'name': 'Monitor',
            'description': 'Virtual monitor',
            'default': 'testMonitor',
        },
        'psychopy_screen': {
            'name': 'Screen',
            'description': 'The physical screen that is used',
            'default': 0,
        },
        'psychopy_gamma': {
            'name': 'Gamma',
            'description': 'Display gamma value display',
            'default': 'unchanged',
        },
        'psychopy_suppress_warnings': {
            'name': 'Suppress warnings',
            'description': 'Set PsychoPy logging level to "critical"',
            'default': 'yes',
        },
    }

    def __init__(self, experiment, auto_prepare=True, **style_args):

        Canvas.__init__(self, experiment, auto_prepare=auto_prepare, **style_args)
        PsychoCoordinates.__init__(self)
        self.clear()

    @configurable
    def clear(self):

        self._elements = OrderedDict()
        self._set_background()

    def set_config(self, **cfg):

        Canvas.set_config(self, **cfg)
        if 'background_color' in cfg and hasattr(self, '_elements'):
            self._set_background()

    def lower_to_bottom(self, element):

        Canvas.lower_to_bottom(self, element)
        Canvas.lower_to_bottom(self, '__background__')

    def show(self):

        t0 = self.experiment.clock.time()
        for e in self._elements.values():
            e.show()
        self.experiment.window.flip(clearBuffer=True)
        t1 = self.experiment.clock.time()
        if t1 - t0 > self.MAX_SHOW_DT:
            oslogger.warning('Canvas.show() took {0} ms'.format(t1 - t0))
        return t1

    def _set_background(self):

        if '__background__' in self:
            del self['__background__']
        self['__background__'] = Rect(
            self.left,
            self.top,
            self.width,
            self.height,
            color=self.background_color.colorspec,
            fill=True,
        )
        Canvas.lower_to_bottom(self, '__background__')

    def __iter__(self):

        for name, stim in self._elements.items():
            if name == '__background__':
                continue
            yield name, stim

    def __len__(self):

        return len(self._elements) - 1

    @staticmethod
    def init_display(experiment):

        global _experiment, _old_gamma
        # Load all PsychoPy plugins
        oslogger.info('scanning psychopy plugins')
        plugins.scanPlugins()
        for plugin in plugins.listPlugins():
            oslogger.info(f'loading psychopy plugin: {plugin}')
            plugins.loadPlugin(plugin)

        _experiment = experiment
        # Set the PsychoPy monitor, default to testMonitor
        monitor = experiment.var.get('psychopy_monitor', 'testMonitor')
        waitblanking = (
            experiment.var.get('psychopy_waitblanking', 'yes', ['yes', 'no']) == 'yes'
        )
        screen = experiment.var.get('psychopy_screen', 0)
        # Print some information to the debug window
        oslogger.info('waitblanking = %s' % waitblanking)
        oslogger.info('monitor = %s' % monitor)
        oslogger.info('screen = %s' % screen)
        # Initialize the PsychoPy window and set various functions
        experiment.window = visual.Window(
            experiment.resolution(),
            screen=screen,
            waitBlanking=waitblanking,
            fullscr=experiment.var.fullscreen == 'yes',
            monitor=monitor,
            units='pix',
            color=Color(experiment, experiment.var.background).backend_color,
            winType='pyglet',
            allowStencil=True,
        )
        event.Mouse(visible=False, win=experiment.window)
        experiment.window.winHandle.set_caption('OpenSesame (PsychoPy backend)')
        # Set Gamma value if specified
        gamma = experiment.var.get('psychopy_gamma', 'unchanged')
        if type(gamma) in (int, float) and gamma > 0:
            _old_gamma = experiment.window.gamma
            experiment.window.setGamma(gamma)
        elif gamma != 'unchanged':
            raise InvalidValue(
                'Gamma should be a positive numeric value or "unchanged"'
            )
        core.quit = _psychopy_clean_quit
        # Optionally change the logging level to avoid a lot of warnings in the
        # debug window
        if experiment.var.get('psychopy_suppress_warnings', 'yes'):
            logging.console.setLevel(logging.CRITICAL)

    @staticmethod
    def close_display(experiment):

        global _old_gamma
        # Restore display gamma if necessary
        if _old_gamma is not None:
            experiment.window.setGamma(_old_gamma)
        # This causes a (harmless) exception in some cases, so we catch it to
        # prevent confusion
        try:
            experiment.window.close()
        except:
            oslogger.error(
                'An error occurred while closing the PsychoPy window.',
            )


def _psychopy_clean_quit():
    """When PsychoPy encounters an error, it does a sys.exit() which is not
    what we want, because it closes OpenSesame altogether. Instead, we nicely
    inform the user that PsychoPy has signalled an error.
    """
    raise OSException(
        'PsychoPy encountered an error and aborted the program. See the debug window for PsychoPy error messages.'
    )


# Non PEP-8 alias for backwards compatibility
psycho = Psycho
