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
from qtpy import QtCore, QtGui, QtWidgets
from libqtopensesame.misc.base_subcomponent import BaseSubcomponent
from libqtopensesame.misc import drag_and_drop
from libqtopensesame.misc.translate import translation_context
_ = translation_context('toolbar_items_item', category='core')


class ToolbarItemsItem(BaseSubcomponent, QtWidgets.QLabel):

    """A draggable toolbar icon."""
    def __init__(self, parent, item, pixmap=None):
        """Constructor.

        Parameters
        ----------
        parent : QWidget
            The parent.
        item : qtitem
            An item.
        pixmap : QPixmap
            A pixmap for the icon.
        """
        super().__init__(parent)
        self.setup(parent)
        self.item = item
        if pixmap is None:
            self.pixmap = self.theme.qpixmap(item)
        else:
            self.pixmap = pixmap
        # self.setMargin(6)
        self.setToolTip(_("Drag this <b>%s</b> item to the intended location in the overview area or into the item list of a sequence tab")
                        % self.item)
        self.setCursor(QtGui.QCursor(QtCore.Qt.OpenHandCursor))
        self.setPixmap(self.pixmap)

    def mousePressEvent(self, e):
        """Initiates a drag event after a mouse press.

        Parameters
        ----------
        e : QMouseEvent
            A mouse event.
        """
        if e.buttons() != QtCore.Qt.LeftButton:
            return
        name = 'new_%s' % self.item
        data = {
            'type': 'item-snippet',
            'main-item-name': name,
            'items': [{
                'item-type': self.item,
                'item-name': name,
                'script': ''
            }]
        }
        self.item_toolbar.collapse()
        drag_and_drop.send(self, data)


# Alias for backwards compatibility
toolbar_items_item = ToolbarItemsItem
