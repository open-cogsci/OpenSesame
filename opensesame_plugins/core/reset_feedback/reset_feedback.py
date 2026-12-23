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
from libopensesame.item import Item


class ResetFeedback(Item):

    reference_doc = '''# Reference for reset_feedback (unindented item body, without `define`).
# Excludes all earlier responses from subsequent accuracy/RT feedback.
# Place between blocks or after instructions to prevent old responses affecting
# acc, accuracy, avg_rt, average_response_time, and related totals.
set description "Reset feedback variables"
# This item has no other settings. It does not erase the response history.
'''

    # Included in the system diagnostics with the default variables.
    # See libopensesame.diagnostics.discovery.
    auto_diagnostics = True

    def run(self):
        self.experiment.reset_feedback()
