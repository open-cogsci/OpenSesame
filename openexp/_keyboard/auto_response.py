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

from openexp._keyboard.keyboard import Keyboard


class AutoResponse(Keyboard):
    """A keyboard backend that emulates key presses instead of waiting for
    them. It is used for test runs of an experiment, where nobody is sitting
    behind the keyboard, and where every response item must finish on its
    own.

    The backend is not a regular backend: it is not listed in
    `backend_info.yaml` and cannot be selected in the GUI. It is selected by
    setting the experiment variable `keyboard_backend` to `auto_response`,
    which the test-run setup of the Jupyter console extension does (see
    `dev_docs/test_run_mcp_tool_plan.md`).

    A key press is never a real key press, so an emulated response is
    returned almost immediately:

    - If the call has no timeout, the response time is drawn from a uniform
      distribution between 10 and 50 ms.
    - If the call has a timeout, the timeout is pretended to be ten times
      shorter: the response time is drawn from a uniform distribution between
      10 ms and a tenth of the timeout. In 10% of the calls, the call times
      out, so that the timeout path of an item is also tested.
    - The key is drawn at random from the keylist of the call, or, when the
      call has no keylist, from a set of common keys. The escape key is never
      returned, because it would pause the experiment.

    The emulated response time is spent with `experiment.clock.sleep()`, so
    that the experiment clock advances and the response time that an item
    computes from it is consistent with a real response.
    """

    # The probability that a call with a timeout times out.
    TIMEOUT_PROBABILITY = 0.1
    # The range of the emulated response time when there is no timeout, in
    # milliseconds.
    NO_TIMEOUT_RANGE = (10, 50)
    # The minimum emulated response time, in milliseconds.
    MIN_RESPONSE_TIME = 10
    # A timeout is divided by this factor to get the maximum emulated
    # response time.
    TIMEOUT_DIVISOR = 10
    # The keys that are returned when a call has no keylist.
    DEFAULT_KEYLIST = [
        'space',
        'left',
        'right',
        'up',
        'down',
        'z',
        'x',
        'return',
        'a',
        'b',
    ]
    # This key pauses the experiment and is never returned.
    FORBIDDEN_KEYS = ['escape', 'ESCAPE']

    @classmethod
    def _draw_response_time(cls, timeout):
        """Draws an emulated response time for a timeout.

        Parameters
        ----------
        timeout : float, int, NoneType
            The timeout of the call, in milliseconds, or None.

        Returns
        -------
        float
            An emulated response time in milliseconds.
        """
        import random

        if timeout is None:
            return random.uniform(*cls.NO_TIMEOUT_RANGE)
        return random.uniform(
            cls.MIN_RESPONSE_TIME,
            max(cls.MIN_RESPONSE_TIME, timeout / cls.TIMEOUT_DIVISOR),
        )

    @classmethod
    def _draw_key(cls, keylist):
        """Draws a key from a keylist.

        Parameters
        ----------
        keylist : list, NoneType
            The accepted keys, or None for any key.

        Returns
        -------
        str
            A key name.
        """
        import random

        if not keylist:
            keylist = cls.DEFAULT_KEYLIST
        keylist = [key for key in keylist if key not in cls.FORBIDDEN_KEYS]
        if not keylist:
            keylist = cls.DEFAULT_KEYLIST
        return random.choice(keylist)

    @classmethod
    def _times_out(cls, timeout):
        """Whether a call with the given timeout should time out.

        Parameters
        ----------
        timeout : float, int, NoneType
            The timeout of the call, in milliseconds, or None.

        Returns
        -------
        bool
        """
        import random

        if timeout is None:
            return False
        return random.random() < cls.TIMEOUT_PROBABILITY

    def get_key(self, **resp_args):

        timeout = resp_args.get('timeout', self.timeout)
        keylist = resp_args.get('keylist', self.keylist)
        self.experiment.clock.sleep(self._draw_response_time(timeout))
        time = self.experiment.clock.time()
        if self._times_out(timeout):
            return None, time
        return self._draw_key(keylist), time

    def get_key_release(self, **resp_args):

        return self.get_key(**resp_args)

    def get_mods(self):

        return []

    def flush(self):

        return False

    def valid_keys(self):

        return list(self.DEFAULT_KEYLIST)

    def synonyms(self, key):
        """See keyboard. A key is a synonym of itself and of its upper- and
        lowercase variants, so that a keylist with 'z' also accepts 'Z', as
        it does with a real keyboard. The response that is returned is drawn
        from the keylist itself, so it is always a key that the item asked
        for.
        """
        synonyms = {key}
        if isinstance(key, str):
            synonyms.update((key.lower(), key.upper()))
        return list(synonyms)


# Non PEP-8 alias for backwards compatibility. Required: the backend is
# looked up by its lowercase name (see openexp.backend.get_backend_class).
auto_response = AutoResponse
