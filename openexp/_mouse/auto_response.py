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

from openexp._mouse.mouse import Mouse
from openexp._keyboard.auto_response import AutoResponse as AutoResponseKeyboard


class AutoResponse(Mouse):
    """A mouse backend that emulates mouse clicks instead of waiting for
    them. It is the mouse counterpart of the `auto_response` keyboard
    backend, and is used for the same purpose: test runs of an experiment,
    where nobody is sitting behind the screen.

    The backend is not a regular backend: it is not listed in
    `backend_info.yaml` and cannot be selected in the GUI. It is selected by
    setting the experiment variable `mouse_backend` to `auto_response`.

    A click is emulated like a key press (see the keyboard backend), with
    one difference: the position of the click is drawn at random from the
    whole display, so that every pixel is clicked with equal probability.
    """

    @classmethod
    def _draw_response_time(cls, timeout):
        """See the keyboard backend."""
        return AutoResponseKeyboard._draw_response_time(timeout)

    @classmethod
    def _times_out(cls, timeout):
        """See the keyboard backend."""
        return AutoResponseKeyboard._times_out(timeout)

    @classmethod
    def _draw_button(cls, buttonlist):
        """Draws a mouse button.

        Parameters
        ----------
        buttonlist : list, NoneType
            The accepted buttons, or None for any button.

        Returns
        -------
        int
            A button number.
        """
        import random

        if not buttonlist:
            buttonlist = [1, 2, 3]
        return random.choice(buttonlist)

    @classmethod
    def _draw_position(cls, experiment):
        """Draws a position that lies within the display.

        Parameters
        ----------
        experiment : experiment
            The experiment.

        Returns
        -------
        tuple
            An (x, y) tuple.
        """
        import random

        width, height = experiment.resolution()
        # The center of the display is (0, 0) and the coordinates are
        # relative to the center, unless uniform coordinates are off (see
        # openexp._coordinates).
        return (
            random.uniform(-width / 2, width / 2),
            random.uniform(-height / 2, height / 2),
        )

    def get_click(self, **resp_args):

        timeout = resp_args.get('timeout', self.timeout)
        buttonlist = resp_args.get('buttonlist', self.buttonlist)
        self.experiment.clock.sleep(self._draw_response_time(timeout))
        time = self.experiment.clock.time()
        if self._times_out(timeout):
            return None, None, time
        return (
            self._draw_button(buttonlist),
            self._draw_position(self.experiment),
            time,
        )

    def get_click_release(self, **resp_args):

        return self.get_click(**resp_args)

    def get_pos(self):

        return (0, 0), self.experiment.clock.time()

    def get_pressed(self):

        return (False, False, False)

    def flush(self):

        return False


# Non PEP-8 alias for backwards compatibility. Required: the backend is
# looked up by its lowercase name (see openexp.backend.get_backend_class).
auto_response = AutoResponse
