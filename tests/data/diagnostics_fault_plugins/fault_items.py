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

Fault-injection items for the system diagnostics. Test-only.

Each fault is a plugin of its own (one folder per item, as for real
plugins), whose module re-exports the item class from here.
"""
import os
import signal
import time

from libopensesame.item import Item


class FaultException(Item):

    """Raises during prepare()."""

    auto_diagnostics = True

    def prepare(self):
        raise RuntimeError('fault: deliberate exception')


class FaultCrash(Item):

    """Ends the process abruptly with os._exit(1), during run()."""

    auto_diagnostics = True

    def run(self):
        os._exit(1)


class FaultHang(Item):

    """Sleeps forever during run()."""

    auto_diagnostics = True

    def run(self):
        while True:
            time.sleep(1)


class FaultSignal(Item):

    """Sends SIGKILL to itself during run()."""

    auto_diagnostics = True

    def run(self):
        os.kill(os.getpid(), signal.SIGKILL)
