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

from libopensesame.logger import Logger as LoggerRuntime
from libqtopensesame.items.qtitem import QtItem
from libqtopensesame.widgets.logger_widget import LoggerWidget
from libqtopensesame.misc.translate import translation_context

_ = translation_context('logger', category='item')


class Logger(LoggerRuntime, QtItem):
    """GUI controls for the logger item."""

    reference_doc = """# Reference for the body of a logger item (without `define`).
set description "Logs experimental data"
# Automatically log all detected variables: yes or no.
set auto_log yes
# Explicitly include variables, especially when auto_log is no or a variable
# was not detected automatically. Syntax: log variable_name
log condition
log response_time
log response
log correct
# Exclude variables or shell-style patterns when auto_log is yes.
# Syntax: exclude variable_name_or_pattern
exclude "*_backend"
exclude "count_*"
exclude "time_*"
# Use one linked logger item at multiple locations, not multiple unlinked loggers.
"""

    description = _('Logs experimental data')
    help_url = 'manual/logging'
    lazy_init = True

    def __init__(self, name, experiment, string=None):
        LoggerRuntime.__init__(self, name, experiment, string)
        QtItem.__init__(self)

    def init_edit_widget(self):
        super().init_edit_widget(stretch=False)
        self.logger_widget = LoggerWidget(self)
        self.add_widget(self.logger_widget)
        self.auto_add_widget(self.logger_widget.ui.checkbox_auto_log, 'auto_log')
        # To avoid recursion, we connect to the parent function which doesn't
        # update the text edits
        self.logger_widget.update()
        self.logger_widget.ui.textedit_include.textChanged.connect(self._update_logvars)
        self.logger_widget.ui.textedit_exclude.textChanged.connect(self._update_logvars)

    def _extract_variables(self, script):
        variables = []
        for var in script.splitlines():
            var = var.strip()
            if var:
                variables.append(var)
        return variables

    def _update_logvars(self):
        self.logvars = self._extract_variables(
            self.logger_widget.ui.textedit_include.toPlainText()
        )
        self.exclude_patterns = self._extract_variables(
            self.logger_widget.ui.textedit_exclude.toPlainText()
        )
        self.update_script()

    def edit_widget(self):
        super().edit_widget()
        for item in self.experiment.items.values():
            if item.item_type == self.item_type and item is not self:
                self.extension_manager.fire(
                    'notify',
                    message=_(
                        'You have multiple unlinked loggers. This can lead to messy log files.'
                    ),
                    category='warning',
                )
                break
        self.logger_widget.update()

    def apply_edit_changes(self):
        super().apply_edit_changes()
        self.logger_widget.update()


# Alias for backwards compatibility
logger = Logger
