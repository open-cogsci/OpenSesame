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

from libqtopensesame.widgets.tree_base_item import TreeBaseItem
from libqtopensesame.misc.translate import translation_context

_ = translation_context('tree_recursion_error_item', category='core')


class TreeRecursionErrorItem(TreeBaseItem):
    """A placeholder item that is shown when there is a recursion in the
    experiment that prevents the item tree from being built.
    """

    def __init__(self, main_window):
        """Constructor.

        Parameters
        ----------
        main_window : qtopensesame
            The main-window object.
        """
        super().__init__()
        self.setup(main_window)
        self.setText(0, _('Recursion detected'))
        self.setIcon(0, self.theme.qicon('dialog-error'))
        self._droppable = False
        self._draggable = False
        self.name = '__recursion_error__'

    def open_tab(self):

        self.main_window.tabwidget.open_general_script()


# Alias for backwards compatibility
tree_recursion_error_item = TreeRecursionErrorItem
