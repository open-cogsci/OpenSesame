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

from threading import Thread
import time
from libopensesame.oslogging import oslogger

# The heartbeat interval in seconds. At 1 s, the iopub traffic of the
# preview table is negligible, and the workspace explorer still feels live.
HEARTBEAT_INTERVAL = 1


class Heartbeat(Thread):
    """A thread that copies the experiment workspace into the IPython user
    namespace and publishes a preview table of it on the kernel's iopub
    channel, at a fixed interval, while the experiment runs. This is what
    makes the workspace observable in the Jupyter console (Sigmund Analyst,
    OpenSesame) during a run. It does nothing when the experiment does not
    run inside an IPython kernel (e.g. when the experiment is run from the
    Jupyter console): the sync and publish functions are no-ops then.

    See:

    - libopensesame.experiment.Experiment.sync_workspace
    - libopensesame.experiment.Experiment.publish_workspace
    """

    def __init__(self, exp, interval=HEARTBEAT_INTERVAL, daemon=True):
        """Constructor.

        Parameters
        ----------
        exp : experiment
            The experiment object.
        interval : float, int, optional
            The heartbeat interval in seconds.
        daemon : bool, optional
            Whether the thread is a daemon thread, so that it never keeps
            the process alive.
        """
        super().__init__(daemon=daemon)
        self.exp = exp
        self.interval = interval

    def run(self):
        """Runs the heartbeat loop. Stops when the experiment is no longer
        running. The final sync is done by the experiment thread (see
        Experiment.end), so a beat that fires late cannot overwrite it.
        """
        while self.exp.running:
            time.sleep(self.interval)
            if not self.exp.running:
                break
            self.beat()

    def stop(self, timeout=None):
        """Stops the heartbeat thread and waits for it to end. Called from
        the experiment thread (see Experiment.end), before the final sync,
        so that no late beat can overwrite the final state.

        The experiment is marked as no longer running here, and not only by
        Experiment.end(): stop() must also work when the experiment did not
        end normally (an exception, or a keyboard interrupt from the GUI).
        end() never ran in that case, so the heartbeat would otherwise keep
        beating while the experiment thread waits for it to stop. With
        running set to False here, the loop ends after at most one more
        interval.

        Parameters
        ----------
        timeout : float, NoneType, optional
            How long to wait at most. A beat takes only milliseconds, so
            the default (no limit) never hangs in practice.
        """
        self.exp.running = False
        if self.is_alive():
            self.join(timeout=timeout)

    def beat(self):
        """Sends a single heartbeat: sync the workspace into the user
        namespace and publish a preview table.
        """
        try:
            self.exp.sync_workspace()
        except Exception:
            oslogger.warning('heartbeat failed', exc_info=True)
