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

from qtpy import QtWidgets
from libqtopensesame.misc.base_subcomponent import BaseSubcomponent
from libqtopensesame.misc.translate import translation_context

_ = translation_context('unused_widget', category='core')


class UnusedItemsContextMenu(BaseSubcomponent, QtWidgets.QMenu):
    """Provides a context menu for the unused items bin."""

    def __init__(self, main_window, treeitem):
        """Constructor.

        Parameters
        ----------
        main_window : qtopensesame
            The main-window object.
        treeitem : tree_item_item
            The tree item.
        """
        super().__init__(main_window)
        self.setup(main_window)
        a = self.addAction(
            self.theme.qicon('purge'),
            _('Permanently delete unused items'),
            self.purge_unused,
        )
        a.setDisabled(not self.experiment.items.unused())

    def purge_unused(self):
        """Purges unused items."""
        self.tabwidget.open_unused()
        w = self.tabwidget.get_widget('__unused__')
        w.purge_unused()
        w.on_activate()


# Alias for backwards compatibility
unused_items_context_menu = UnusedItemsContextMenu
