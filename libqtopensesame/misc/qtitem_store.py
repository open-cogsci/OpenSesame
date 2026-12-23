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
from libopensesame.item_store import ItemStore
from libopensesame.cistr import CIStr
from libqtopensesame.misc.translate import translation_context
from libqtopensesame.misc.config import cfg
from libopensesame.oslogging import oslogger
from libopensesame.exceptions import ItemTypeDoesNotExist
_ = translation_context('qtitem_store', category='core')


class QtItemStore(ItemStore):
    """The GUI counterpart of the item store, which also distributes item
    changes etc.
    """
    @property
    def main_window(self):
        return self.experiment.main_window

    @property
    def itemtree(self):
        return self.experiment.main_window.itemtree

    @property
    def extension_manager(self):
        return self.main_window.extension_manager
    
    @property
    def plugin_manager(self):
        return self.experiment._plugin_manager

    @property
    def tabwidget(self):
        return self.main_window.tabwidget

    def __delitem__(self, name):
        """Deletes an item, and notifies other items of the deletion.

        Parameters
        ----------
        name : str, unicode
            The name of the item to be deleted.
        """
        self.extension_manager.fire('prepare_delete_item', name=name)
        # Rebuilding the overview area once, after the item has been removed
        # from all parents, is sufficient. During the removal itself, the
        # rebuild is suppressed to avoid recursively rebuilding the tree
        # (which is slow for large experiments).
        with self.experiment.suppress_rebuild():
            # Item names are case-insensitive, and the store is keyed by CIStr
            # objects. A plain str key would miss (see also ItemStore), so the
            # name is converted first.
            del self.__items__[CIStr(name)]
            for _name in self:
                self[_name].remove_child_item(name, index=-1)
        self.experiment.build_item_tree()
        self.extension_manager.fire('delete_item', name=name)

    def new(self, _type, name=None, script=None, allow_rename=True):
        try:
            item = super(qtitem_store, self).new(
                _type=_type,
                name=name,
                script=script,
                allow_rename=allow_rename)
        except ModuleNotFoundError:
            item = super(qtitem_store, self).new(
                _type='missing_item',
                name=name,
                script=script,
                allow_rename=allow_rename)
        self.main_window.set_unsaved(True)
        return item

    def rename(self, from_name, to_name):
        """Renames an item and updates the interface. This function may show a
        notification dialog.

        Parameters
        ----------
        from_name : unicode
            The old item name.
        to_name : unicode
            The desired new item name.

        Returns
        -------
        NoneType, unicode
            The new name of the item, if renaming was successful, None
            otherwise.
        """
        if from_name not in self:
            self.main_window.notify(_('Item "%s" doesn\'t exist' % from_name))
            return None
        if from_name == to_name:
            return None
        to_name = self.valid_name(
            self[from_name].item_type, suggestion=to_name)
        if to_name in self:
            self.main_window.notify(
                _('An item with that name already exists.'))
            return None
        if to_name == '':
            self.main_window.notify(_('An item name cannot be empty.'))
            return None
        self.extension_manager.fire('prepare_rename_item',
                                    from_name=from_name, to_name=to_name)
        # Copy the item in the __items__dictionary. The store is keyed by
        # CIStr objects (case-insensitive), so the names are converted first;
        # a plain str key would miss.
        from_name, to_name = CIStr(from_name), CIStr(to_name)
        self.__items__[to_name] = self.__items__[from_name]
        del self.__items__[from_name]
        # Give all items a chance to update
        for item in self.values():
            item.rename(from_name, to_name)
        self.experiment.rename(from_name, to_name)
        self.itemtree.rename(from_name, to_name)
        self.main_window.set_unsaved(True)
        self.extension_manager.fire('rename_item', from_name=from_name,
                                    to_name=to_name)
        return to_name

    def set_icon(self, name, icon):
        """Changes an item's icon.

        Parameters
        ----------
        name : unicode
            The item name.
        icon : unicode
            The icon name.
        """
        self.itemtree.set_icon(name, icon)

    def used(self):
        """
        returns:
            desc: A list of used item names.
            type: list
        """
        if self.experiment.var.start not in self:
            return []
        return [self.experiment.var.start] + \
                self[self.experiment.var.start].children()

    def unused(self):
        """
        returns:
            desc: A list of unused item names.
            type: list
        """
        _used = self.used()
        return list(filter(lambda item: item not in _used,
                           self.__items__.keys()))

    def valid_type(self, _type):
        """
        arguments:
            _type:
                desc: The item type to check.
                type: str

        returns:
            desc: True if _type is a valid type, False otherwise.
            type: bool
        """
        return _type in self.built_in_types or _type in self.plugin_manager

    def clear_cache(self):
        """Clears the cache, currently only the cache with children for each
        item.
        """
        for item in self.values():
            item._children = None

    def is_supported(self, _type):
        supported = self.extension_manager.provide(
            'item_supported', experiment=self.experiment, item_type=_type)
        if supported is not None:
            return supported
        if _type in self.plugin_manager:
            return self.plugin_manager[_type].supports(self.experiment)
        return True

    def available_item_types(self, check_supported=True):
        """Returns the item types that can be created in this experiment.

        Core items retain their toolbar order. Plugins follow in their
        priority order, filtered by mode and the plugin-enabled settings. If
        check_supported is True, the same support checks as the item menus are
        applied. It can be disabled during early GUI startup, before the
        extension manager exists.
        """
        item_types = list(self.experiment.core_items)
        item_types += [
            plugin.name for plugin in self.plugin_manager.filter(
                modes=self.main_window.mode)
            if not (
                f'plugin_enabled_{plugin.name}' in cfg and
                not cfg[f'plugin_enabled_{plugin.name}']
            )
        ]
        # Plugin aliases must not result in duplicate entries.
        return list(dict.fromkeys(
            item_type for item_type in item_types
            if not check_supported or self.is_supported(item_type)
        ))

    def reference_doc(self, _type):
        """Returns the reference document for an item type, or None.

        The class is loaded without creating an item or changing the item
        store. This also works for item types that are not used in the current
        experiment. Availability is deliberately not checked: reference
        documentation can be useful when an item is unsupported in this mode.
        """
        try:
            item_class = self.item_class(_type)
        except ItemTypeDoesNotExist:
            # Deprecated old-style plugins have no class-loading API, but are
            # still valid item types. They simply have no reference document.
            if self.valid_type(_type):
                return None
            raise
        return getattr(item_class, 'reference_doc', None)

# Alias for backwards compatibility
qtitem_store = QtItemStore
