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
from libopensesame.exceptions import OSException


class QuestNotInitialized(OSException):
    """This exception is raised when a Quest staircase hasn't been initialized."""

    pass


class QuestStaircaseNext(Item):
    reference_doc = """# Reference for quest_staircase_next (unindented body, without `define`).
# Call after a response to update the named QUEST staircase and next test value.
set description "Updates the Quest test value based on a response"
# Variable containing 1 for correct and 0 for incorrect. Non-numeric values
# are ignored. Usually this is the `correct` variable from a response item.
set response_var "correct"
# Must match the quest_name of an earlier quest_staircase_init item.
set quest_name "default"
# The update uses the current global quest_test_value and then writes the next
# value to that variable and to var_test_value configured during initialization.
# Place stimulus presentation between init and next so each response is evaluated
# at the intensity that was actually presented.
"""

    def reset(self):
        self.var.response_var = 'correct'
        self.var.quest_name = 'default'

    def run(self):
        resp = self.var.get(self.var.response_var)
        try:
            resp = int(resp)
        except (ValueError, TypeError):
            # Don't process non-float responses
            return
        if (
            not hasattr(self.experiment, 'quest')
            or self.var.quest_name not in self.experiment.quest
        ):
            raise QuestNotInitialized(
                f'quest staircase {self.var.quest_name} has not been initialized with a quest_staircase_init'
            )
        self.experiment.quest[self.var.quest_name].update(
            self.var.quest_test_value, resp
        )
        self.experiment.quest_set_next_test_value[self.var.quest_name]()
