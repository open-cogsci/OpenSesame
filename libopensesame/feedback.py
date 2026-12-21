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
from libopensesame.sketchpad import Sketchpad


class Feedback(Sketchpad):

    description = 'Provides feedback to the participant'
    # Set explicitly (not inherited from Sketchpad), so that a change to
    # Sketchpad's diagnostics does not silently change Feedback's. See
    # libopensesame.diagnostics.discovery.
    auto_diagnostics = {'timeout': 100}

    def reset(self):
        """See item."""
        super().reset()
        self.var.reset_variables = 'yes'

    def prepare(self):
        """Prepares the item."""
        pass

    def run(self):
        """Runs the item."""
        super().prepare()
        super().run()
        if self.var.reset_variables == 'yes':
            self.experiment.reset_feedback()

    def coroutine(self):
        """See coroutines plug-in."""
        super().prepare()
        yield
        self.set_item_onset(self.canvas.show())


# Alias for backwards compatibility
feedback = Feedback
