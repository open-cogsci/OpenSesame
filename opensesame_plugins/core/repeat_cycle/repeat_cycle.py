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


class RepeatCycle(Item):

    # Included in the system diagnostics. The default condition ('never')
    # makes it a no-op that still checks prepare/run.
    # See libopensesame.diagnostics.discovery.
    auto_diagnostics = True

    def reset(self):
        self.var.condition = 'never'

    def prepare(self):
        super().prepare()
        self._condition = self.syntax.compile_cond(self.var.get('condition',
                                                                _eval=False))

    def run(self):
        if self.python_workspace._eval(self._condition):
            self.experiment.var.repeat_cycle = 1
