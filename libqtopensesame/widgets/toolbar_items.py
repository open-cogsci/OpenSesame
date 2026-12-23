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
from qtpy import QtCore, QtWidgets
from collections import OrderedDict
from libopensesame.oslogging import oslogger
from libqtopensesame.misc.base_subcomponent import BaseSubcomponent
from libqtopensesame.widgets.toolbar_items_label import ToolbarItemsLabel
from libqtopensesame.widgets.toolbar_items_item import ToolbarItemsItem
from libqtopensesame.misc.translate import translation_context
_ = translation_context('toolbar_items', category='core')


class ToolbarItems(BaseSubcomponent, QtWidgets.QToolBar):
    """The item toolbar, which allows you to insert items into the experiment
    through drag and drop.
    
    Parameters
    ----------
    parent : QWidget
        The parent.
    """
    def __init__(self, parent):
        super().__init__(parent)
        self.setup(parent)
        self.orientationChanged.connect(self.build)
        self._items = []
        for child in self.children():
            if isinstance(child, QtWidgets.QToolButton):
                self._expand_button = child
                break

    def add_content(self, content):
        """Add double rows of content to the toolbar.

        Parameters
        ----------
        content : list
            A list of content widgets.
        """
        if not content:
            return
        self._items += content
        w = None
        for i, c in enumerate(content):
            if not i % 2:
                if i > 0:
                    self.addWidget(w)
                if self.orientation() == QtCore.Qt.Horizontal:
                    l = QtWidgets.QVBoxLayout()
                    l.setContentsMargins(6, 6, 6, 6)
                else:
                    l = QtWidgets.QHBoxLayout()
                    l.setContentsMargins(6, 6, 6, 6)
                l.setSpacing(12)
                w = QtWidgets.QWidget()
                w.setLayout(l)
            l.addWidget(c)
        if not i % 2:
            l.addStretch()
        self.addWidget(w)

    def build(self):
        """Populates the toolbar with items."""
        # This function is called first when no experiment has been loaded yet.
        try:
            self.experiment
        except:
            return
        self.clear()
        self._items = []
        if self.orientation() == QtCore.Qt.Vertical:
            self.addWidget(ToolbarItemsLabel(self, _('Commonly used')))
        # During startup, build() can be called before the extension manager
        # exists. The startup event triggers a complete filtered rebuild.
        available = self.experiment.items.available_item_types(
            check_supported=hasattr(self.main_window, 'extension_manager'))
        # Add the core items
        core_items = [item for item in self.experiment.core_items
                      if item in available]
        self.add_content([ToolbarItemsItem(self, item) for item in core_items])
        # Create a dictionary of plugins by category. We also maintain a list
        # to preserve the order of the categories.
        cat_dict = OrderedDict()
        for item_type in available:
            if item_type in self.experiment.core_items:
                continue
            plugin = self.plugin_manager[item_type]
            cat = plugin['category']
            if cat not in cat_dict:
                cat_dict[cat] = []
            cat_dict[cat].append(plugin)
        # Add the plugins
        for cat, cat_plugins in cat_dict.items():
            self.addSeparator()
            if self.orientation() == QtCore.Qt.Vertical:
                self.addWidget(ToolbarItemsLabel(self, cat))
            content = []
            for plugin in cat_plugins:
                oslogger.debug("adding plugin '%s'" % plugin)
                pixmap = self.theme.qpixmap(plugin.icon_large)
                content.append(ToolbarItemsItem(self, plugin.name, pixmap))
            self.add_content(content)

    def collapse(self):
        """Collapses the item toolbar if is was expanded."""
        if self._expand_button.isChecked():
            self._expand_button.click()
            
    def _refresh_enabled(self):
        # Availability can change with the experiment, so rebuild rather than
        # only changing the enabled state of the existing buttons.
        self.build()

    def event_change_experiment(self): self._refresh_enabled()
    def event_open_experiment(self, path): self._refresh_enabled()
    def event_startup(self): self._refresh_enabled()


# Alias for backwards compatibility
toolbar_items = ToolbarItems
