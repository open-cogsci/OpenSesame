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

from qtpy import QtGui, QtCore, QtWidgets
from libqtopensesame.misc.config import cfg
from libqtopensesame.misc import drag_and_drop
from libqtopensesame.misc.shortcut import Shortcut
from libqtopensesame.misc.base_subcomponent import BaseSubcomponent
from libqtopensesame.misc.base_draggable import BaseDraggable
from libqtopensesame.misc.run_if_delegate import RunIfDelegate
from libqtopensesame.misc.item_name_delegate import ItemNameDelegate
from libqtopensesame.widgets.tree_append_button import TreeAppendButton
from libqtopensesame._input.popup_menu import PopupMenu
from libqtopensesame.items.qtstructure_item import QtStructureItem
from libopensesame.oslogging import oslogger
from libopensesame.sequence import Sequence
from libqtopensesame.misc.translate import translation_context
from libqtopensesame.widgets.tree_item_item import TreeItemItem

_ = translation_context('tree_overview', category='core')


class TreeOverview(BaseSubcomponent, BaseDraggable, QtWidgets.QTreeWidget):
    """The tree widget that is used for the overview area.

    The overview area shows the full structure of the experiment. A subclass,
    SequenceTree, is used for the tree that is shown inside the tab of a
    sequence item. The two differ in a few respects, which are captured by
    the hooks below:

    - SequenceTree shows a second column with run-if statements, which can be
      edited.
    - SequenceTree has a button for appending items.
    - In the overview area, interacting with an item (pressing it, navigating
      to it with the keyboard, or dropping an item onto it) opens the item's
      tab. In a sequence tree, it does not, because the tab is already open.
    """

    structure_change = QtCore.Signal()
    text_change = QtCore.Signal()

    NAVIGATION_KEYS = [
        QtCore.Qt.Key_Up,
        QtCore.Qt.Key_Down,
        QtCore.Qt.Key_PageUp,
        QtCore.Qt.Key_PageDown,
        QtCore.Qt.Key_Home,
        QtCore.Qt.Key_End,
        QtCore.Qt.Key_Return,
    ]

    def __init__(self, parent):
        """Constructor.

        Parameters
        ----------
        parent : qtopensesame
            The main window object.
        """
        super().__init__(parent)
        self.locked = False
        self.append_button = None
        self.setAcceptDrops(True)
        # Dragging is implemented manually (see mouseMoveEvent), because the
        # decision whether a drag is allowed depends on which item was
        # pressed. Qt's default drag handling is therefore disabled.
        self.setDragEnabled(False)
        self.setItemDelegateForColumn(0, ItemNameDelegate(self))
        self._init_ui()
        self.setAlternatingRowColors(True)
        self.itemChanged.connect(self.text_edited)
        self.inhibit_drag = False
        if self.append_button is not None:
            self.append_button = TreeAppendButton(self)
        Shortcut(self, cfg.shortcut_context_menu, self.show_context_menu)
        Shortcut(self, cfg.shortcut_rename, self.start_rename)
        Shortcut(self, cfg.shortcut_copy_clipboard_unlinked, self.copy_item_unlinked)
        Shortcut(self, cfg.shortcut_copy_clipboard_linked, self.copy_item_linked)
        Shortcut(self, cfg.shortcut_paste_clipboard, self.paste_item)
        Shortcut(self, cfg.shortcut_delete, self.delete_item)
        Shortcut(self, cfg.shortcut_permanently_delete, self.permanently_delete_item)
        self.drop_indicator = None
        self.drop_indicator_pen = QtGui.QPen(
            QtGui.QBrush(QtGui.QColor('#73d216')), 2, QtCore.Qt.SolidLine
        )
        self.set_supported_drop_types(['item-snippet', 'item-existing', 'url-local'])

    # --- Hooks that distinguish the overview area from a sequence tree ---

    # Indicates whether this tree is the overview area (True) or a sequence
    # tree (False). Kept for backwards compatibility; the behavioral
    # difference is captured by opens_tabs_on_interaction.
    overview_mode = True

    def _init_ui(self):
        """Initializes the headers and delegates. Overridden by SequenceTree
        to show a second column with run-if statements."""
        self.setHeaderHidden(True)

    @property
    def opens_tabs_on_interaction(self):
        """Indicates whether interacting with an item (pressing it, navigating
        to it, or dropping an item onto it) opens the item's tab. This is the
        case for the overview area, but not for a sequence tree."""
        return True

    def items(self):

        l = []
        for i in range(self.topLevelItemCount()):
            item = self.topLevelItem(i)
            l += [item] + item.children()
        return l

    def default_fold_state(self):

        self.topLevelItem(0).expand()
        if self.topLevelItemCount() > 0:
            self.topLevelItem(1).collapse()

    def _iter_all_items(self):
        """Yields all items in the tree, depth-first.

        Yields
        ------
        TreeBaseItem
            Every item in the tree, including nested children.
        """

        def _walk(item):
            yield item
            for i in range(item.childCount()):
                yield from _walk(item.child(i))

        for i in range(self.topLevelItemCount()):
            yield from _walk(self.topLevelItem(i))

    @staticmethod
    def _fold_key(item):
        """Returns a unique key for an item, based on its ancestry rather than
        its name path.

        Ancestry keys distinguish between linked copies of the same item, which
        share a name but occur at different positions in the tree. Name-based
        paths collide for linked copies, and change when an unrelated item is
        renamed, which is why they are not used as fold-state keys.

        Parameters
        ----------
        item : TreeBaseItem
            A tree item.

        Returns
        -------
        str
            A unique key.
        """
        ancestry = item.ancestry()
        if isinstance(ancestry, tuple) and len(ancestry) == 2:
            return ancestry[1]
        return item.path()

    def get_fold_state(self):
        """Captures the fold state of every item in the tree.

        Returns
        -------
        dict
            A dict with ancestry keys (see _fold_key) and bool values, where
            True indicates that an item is expanded.
        """
        fold_state = {}
        for item in self._iter_all_items():
            fold_state[self._fold_key(item)] = item.isExpanded()
        return fold_state

    def set_fold_state(self, fold_state):
        """Restores a fold state captured by get_fold_state().

        Items without a key in the fold state are expanded, so that newly
        created items are visible.

        Parameters
        ----------
        fold_state : dict
            A fold-state dict, as returned by get_fold_state().
        """
        for item in self._iter_all_items():
            key = self._fold_key(item)
            if key in fold_state:
                item.setExpanded(fold_state[key])
            else:
                item.expand()

    def capture_selection(self):
        """Captures the currently selected items.

        Returns
        -------
        list
            A list of ancestry keys (see _fold_key) of the selected items.
        """
        return [self._fold_key(item) for item in self.selectedItems()]

    def restore_selection(self, keys):
        """Restores a selection captured by capture_selection(). Items that no
        longer exist are silently skipped.

        Parameters
        ----------
        keys : list
            A list of ancestry keys.
        """
        if not keys:
            return
        key_set = set(keys)
        self.clearSelection()
        for item in self._iter_all_items():
            if self._fold_key(item) in key_set:
                item.setSelected(True)

    def show_context_menu(self):

        item = self.currentItem()
        if item is None:
            return
        index = self.indexFromItem(item)
        rect = self.visualRect(index)
        item.show_context_menu(self.mapToGlobal(rect.topLeft()))

    def copy_item_unlinked(self):
        """Copies the currently selected treeitem to the clipboard (if
        supported by the treeitem) as an unlinked copy.
        """
        target_treeitem = self.currentItem()
        if target_treeitem is not None:
            target_treeitem.copy_unlinked()

    def copy_item_linked(self):
        """Copies the currently selected treeitem to the clipboard (if
        supported by the treeitem) as a linked copy.
        """
        target_treeitem = self.currentItem()
        if target_treeitem is not None:
            target_treeitem.copy_linked()

    def copy_item_shallow(self):
        """Copies the currently selected treeitem to the clipboard (if
        supported by the treeitem) as a shallow copy.
        """
        target_treeitem = self.currentItem()
        if target_treeitem is not None:
            target_treeitem.copy_shallow()

    def paste_item(self):
        """Pastes the clipboard onto the currently selected treeitem (if
        supported by the treeitem).
        """
        target_treeitem = self.currentItem()
        if target_treeitem is not None:
            target_treeitem.paste()

    def delete_item(self):
        """Deletes the currently selected treeitem (if supported by the
        treeitem).
        """
        target_treeitem = self.currentItem()
        if target_treeitem is not None:
            target_treeitem.delete()

    def permanently_delete_item(self):
        """Permanently deletes the currently selected treeitem (if supported
        by the treeitem).
        """
        target_treeitem = self.currentItem()
        if target_treeitem is not None:
            target_treeitem.permanently_delete()

    def select_item(self, name, open_tab=True):
        """Selects all items that match the specified name.

        Parameters
        ----------
        name
            The name to select.
        """
        self.clearSelection()
        l = self.findItems(
            name, QtCore.Qt.MatchFixedString | QtCore.Qt.MatchRecursive, 0
        )
        if len(l) == 0:
            return
        for _l in l:
            _l.setSelected(True)
        if open_tab:
            self.experiment.items[name].open_tab(select_in_tree=False)

    def text_edited(self, treeitem, col):
        """Processes edits to the item names and run-if statements.

        Parameters
        ----------
        treeitem : QTreeWidgetItem
            A tree item
        col : int
            The column that was edited.
        """
        if col == 0:
            if hasattr(treeitem, 'name'):
                from_name = treeitem.name
                with self.experiment.suppress_rebuild():
                    to_name = self.experiment.items.rename(from_name, treeitem.text(0))
                if to_name is None:
                    self.itemChanged.disconnect()
                    treeitem.setText(0, from_name)
                    self.itemChanged.connect(self.text_edited)
                    to_name = from_name
                if from_name != to_name:
                    self.itemChanged.disconnect()
                    treeitem.setText(0, to_name)
                    self.itemChanged.connect(self.text_edited)
                treeitem.name = to_name
                self.text_change.emit()
        elif col == 1:
            # Don't allow editing the run-if statement of the top-level
            # sequence if we are in non-overview mode.
            if treeitem.parent() is None:
                self.itemChanged.disconnect()
                treeitem.setText(1, '')
                self.itemChanged.connect(self.text_edited)
                return
            if hasattr(treeitem, 'ancestry'):
                parent_item_name, ancestry = treeitem.ancestry()
                parent_item_name, index = self.parent_from_ancestry(ancestry)
                parent_item = self.experiment.items[parent_item_name]
                if parent_item.item_type == 'sequence':
                    self.itemChanged.disconnect()
                    cond = treeitem.set_extra_info(treeitem.text(1).strip())
                    parent_item.set_run_if(index, cond)
                    self.itemChanged.connect(self.text_edited)
                self.text_change.emit()

    def mousePressEvent(self, e):
        """Opens the tab of the item that was clicked, and remembers it as the
        source of a potential drag.

        Parameters
        ----------
        e : QMouseEvent
            A mouse event.
        """
        super().mousePressEvent(e)
        if e.buttons() != QtCore.Qt.LeftButton:
            return
        # Get item and open tab.
        target_treeitem = self.itemAt(e.pos())
        self._pending_drag_data = None
        self._press_pos = e.pos()
        if target_treeitem is None:
            return
        # When opening a tab takes a while, a drag may be inadvertently
        # started. For that reason, items can set the inhibit_drag flag to
        # True so that a drag is inhibited, but only once.
        self.inhibit_drag = False
        if self.opens_tabs_on_interaction:
            target_treeitem.open_tab()
        # Only start drags for draggable tree items.
        if self.inhibit_drag or not self.draggable(target_treeitem):
            e.ignore()
            return
        # Get the target item
        target_item_name, target_item_ancestry = target_treeitem.ancestry()
        # Automated bug reports suggest that target_item_name can sometimes be
        # an empty string. How this is possible is unclear, but this should
        # avoid these mysterious crashes.
        if not target_item_name:
            e.ignore()
            return
        target_item = self.experiment.items[target_item_name]
        self._pending_drag_data = {
            'type': 'item-existing',
            'move': True,
            'item-name': target_item.name,
            'item-type': target_item.item_type,
            'structure-item': isinstance(target_item, QtStructureItem),
            'ancestry': target_item_ancestry,
            'script': target_item.to_string(),
            'application-id': self.main_window._id(),
        }

    def startDrag(self, supported_actions):
        """Is not used, because dragging is implemented manually through
        mouseMoveEvent(). Qt never calls this function, because dragEnabled is
        False.

        Parameters
        ----------
        supported_actions : Qt.DropActions
            The supported drop actions.
        """
        pass

    def end_drag(self):
        """Ends a drag operation."""
        self.drop_indicator = None
        self.viewport().update()

    def mouseReleaseEvent(self, e):
        """Forgets a pending drag when the mouse is released, so that a
        click without movement never starts a drag.

        Parameters
        ----------
        e : QMouseEvent
            A mouse event.
        """
        self._pending_drag_data = None
        super().mouseReleaseEvent(e)

    def mouseMoveEvent(self, e):
        """Starts a drag when the mouse is moved while a draggable item is
        pressed, and the mouse has been moved beyond the system drag
        threshold.

        Parameters
        ----------
        e : QMouseEvent
            A mouse event.
        """
        if (
            e.buttons() & QtCore.Qt.LeftButton
            and getattr(self, '_pending_drag_data', None) is not None
            and (e.pos() - self._press_pos).manhattanLength()
            >= QtWidgets.QApplication.startDragDistance()
        ):
            data, self._pending_drag_data = self._pending_drag_data, None
            drag_and_drop.send(self, data)
            self.end_drag()
            return
        super().mouseMoveEvent(e)

    def parent_from_ancestry(self, ancestry):
        """Gets the parent item, and the index of the item in the parent,
        based on an item's ancestry, as returned by ancestry_from_treeitem.

        Parameters
        ----------
        ancestry : unicode
            An ancestry string.

        Returns
        -------
        tuple
            A (parent item name, index) tuple.
        """
        l = ancestry.split('.')
        if len(l) == 1:
            return None, None
        parent_item_name = l[1].split(':')[0]
        index = int(l[0].split(':')[1])
        return parent_item_name, index

    def droppable(self, treeitem, data):
        """Determines if a tree item is able to accept drops.

        Parameters
        ----------
        treeitem : QTreeWidgetItem
            A tree item.
        data : dict
            Drag-and-drop data.

        Returns
        -------
        bool
            A bool indicating if the tree item is droppable.
        """
        return treeitem is not None and treeitem.droppable(data)

    def draggable(self, treeitem):
        """Determines if a tree item can be dragged.

        Parameters
        ----------
        treeitem : QTreeWidgetItem
            A tree item.

        Returns
        -------
        bool
            A bool indicating if the tree item is draggable.
        """
        return treeitem is not None and treeitem.draggable()

    @staticmethod
    def _event_pos(e):
        """Returns the position of a mouse, drag, or drop event.

        PyQt6 has not implemented pos() for several event types, whereas
        PySide6 and older PyQt versions do. The position is therefore derived
        from position() where necessary.

        Parameters
        ----------
        e : QMouseEvent, QDragMoveEvent or QDropEvent
            An event.

        Returns
        -------
        QPoint
            The event position.
        """
        try:
            return e.pos()
        except AttributeError:
            return e.position().toPoint()

    def _find_treeitem(self, name):
        """Finds all tree items that correspond to an item name.

        Parameters
        ----------
        name : str
            An item name.

        Returns
        -------
        list
            A list of TreeBaseItem objects.
        """
        return [
            item
            for item in self._iter_all_items()
            if getattr(item, 'name', None) == name
        ]

    # --- Drop handling ------------------------------------------------------
    #
    # Drops are handled in two phases: the destination is fully resolved
    # first (_drop_* helpers), and only then is the experiment structure
    # modified. Resolving everything up-front means that nothing needs to be
    # rolled back if the drop turns out to be impossible or is cancelled by
    # the user, and that positions can be derived from the item model rather
    # than from the tree, which may be stale.

    def _drop_target_treeitem(self, data, e, target_treeitem):
        """Determines the tree item that is dropped onto, either from an
        explicitly specified tree item or from the position of the drop
        event.

        Parameters
        ----------
        data : dict
            A drop-data dictionary.
        e : QDropEvent or None
            A drop event, or None if a target tree item is provided.
        target_treeitem : TreeBaseItem or None
            A target tree item, or None to use the drop event position.

        Returns
        -------
        TreeBaseItem, None
            The target tree item, or None if there is none.
        """
        if target_treeitem is not None:
            return target_treeitem
        if e is None:
            return None
        return self.itemAt(self._event_pos(e))

    def _drop_rejection(self, data, target_treeitem):
        """Determines why a drop should be rejected, if at all.

        Parameters
        ----------
        data : dict
            A drop-data dictionary.
        target_treeitem : TreeBaseItem or None
            The tree item that is dropped onto.

        Returns
        -------
        str, None
            A reason for rejecting the drop, or None if the drop is
            acceptable.
        """
        if not drag_and_drop.matches(data, ['item-snippet', 'item-existing']):
            return 'unsupported drop type'
        if not self.droppable(target_treeitem, data):
            return 'target not droppable'
        # Only accept existing-item drops (moves and linked copies) from this
        # application
        if (
            data['type'] == 'item-existing'
            and data['application-id'] != self.main_window._id()
        ):
            self.notify(
                _(
                    'Cannot copy linked copies between windows. '
                    'Use unlinked copy instead.'
                )
            )
            return 'from different instance'
        # A linked copy of a non-existent item cannot be made. This can occur
        # if the user copies an item, permanently deletes it, and then pastes
        # the linked copy.
        if (
            data['type'] == 'item-existing'
            and data['item-name'] not in self.experiment.items
        ):
            self.notify(
                _(
                    'Cannot create linked copy of "%s". Has '
                    'the item been permanently deleted?'
                )
                % data['item-name']
            )
            return 'item does not exist'
        # Don't drop on the same position that the dragged item was dragged
        # from. The position is identified by its ancestry, which is unique
        # for each position in the tree, also for linked copies.
        if (
            data.get('ancestry') is not None
            and data['ancestry'] == target_treeitem.ancestry()[1]
        ):
            return 'dropping on self'
        # Check for recursion when dropping structure items (sequences and
        # loops) into or after another item.
        if data.get('structure-item', False) and self._drop_creates_recursion(
            data, target_treeitem
        ):
            return 'recursion prevented'
        return None

    def _drop_creates_recursion(self, data, target_treeitem):
        """Determines whether dropping a structure item (a sequence or loop)
        onto a target would make the item part of its own ancestry.

        The target may occur multiple times in the experiment (as linked
        copies), so this must hold for all of them.

        Parameters
        ----------
        data : dict
            A drop-data dictionary for a structure item.
        target_treeitem : TreeBaseItem
            The tree item that is dropped onto.

        Returns
        -------
        bool
            True if the drop would create recursion.
        """
        item_name = data['item-name']
        for linked_target_treeitem in self._find_treeitem(target_treeitem.name):
            _name, target_ancestry = linked_target_treeitem.ancestry()
            if (
                target_ancestry.startswith('%s:' % item_name)
                or '.%s:' % item_name in target_ancestry
            ):
                return True
        # If the dropped item is in the unused items bin, then the target may
        # not be one of its children.
        return (
            item_name in self.unused_items()
            and target_treeitem.name in self.experiment.items[item_name].children()
        )

    def _drop_is_unused_bin(self, target_treeitem):
        """Determines whether the target is the unused-items bin or an item in
        the bin.

        Parameters
        ----------
        target_treeitem : TreeBaseItem
            The tree item that is dropped onto.
        """
        if target_treeitem.name == '__unused__':
            return True
        parent = target_treeitem.parent()
        return parent is not None and parent.name == '__unused__'

    def _drop_delete(self, data):
        """Handles a drop of an existing item onto the unused-items bin, which
        deletes the item from the position it was dragged from, in the same
        way as Delete (see TreeItemItem.delete).

        Items are unused when they are not referenced by any sequence, so the
        item automatically moves to the bin once it has been detached; the
        bin itself does not need to be modified. The item is not permanently
        deleted, and other linked copies of the item are left untouched.

        Parameters
        ----------
        data : dict
            A drop-data dictionary for an existing item.

        Returns
        -------
        bool
            True if the item was deleted, False otherwise.
        """
        item_name = data['item-name']
        # The entry point of the experiment cannot be deleted.
        if item_name == self.experiment.var.start:
            self.notify(_('You cannot delete the entry point of the experiment!'))
            return False
        parent_item_name, index = self.parent_from_ancestry(data['ancestry'])
        if parent_item_name not in self.experiment.items:
            oslogger.debug("Don't know how to remove item from %s" % parent_item_name)
            return False
        parent_item = self.experiment.items[parent_item_name]
        self._drop_remove(data)
        # Like Delete, refresh the parent item as well (e.g. its script view),
        # which is not covered by rebuilding the overview area.
        parent_item.update()
        return True

    def _drop_item(self, data):
        """Returns the item to be inserted, and the names of all items that
        were created for the drop (which is only the case for unlinked
        copies).

        Parameters
        ----------
        data : dict
            A drop-data dictionary.

        Returns
        -------
        tuple
            An (item, new_item_names) tuple.
        """
        if data['type'] == 'item-existing':
            return self.experiment.items[data['item-name']], []
        return self.drop_get_item_snippet(data)

    def _drop_mode(self, target_item, target_treeitem):
        """Asks the user whether an item should be inserted into a structure
        item or after it, where applicable.

        Parameters
        ----------
        target_item : qtitem
            The item that is dropped onto.
        target_treeitem : TreeBaseItem
            The tree item that is dropped onto.

        Returns
        -------
        str, None
            'into', 'after', or None if the choice was cancelled.
        """
        # The experiment starting point and top-level items are always
        # inserted into directly; a choice is only offered for structure items
        # that are not the starting point.
        if (
            target_treeitem.parent() is None
            or target_item.name == self.experiment.var.start
        ):
            return 'into'
        if not isinstance(target_item, QtStructureItem):
            return 'after'
        self.main_window.set_busy(False)
        resp = PopupMenu(
            self,
            [
                (0, _('Insert into %s') % target_item.name, 'go-next'),
                (1, _('Insert after %s') % target_item.name, 'go-down'),
            ],
        ).show()
        return {0: 'into', 1: 'after'}.get(resp)

    def _drop_parent(self, target_item, target_treeitem):
        """Determines the sequence in which an item is inserted after the
        target, and the target's name. The parent is the nearest ancestor
        that is a sequence.

        Parameters
        ----------
        target_item : qtitem
            The item that is dropped onto.
        target_treeitem : TreeBaseItem
            The tree item that is dropped onto.

        Returns
        -------
        tuple
            A (parent_item, target_name) tuple, where parent_item is None if
            there is no suitable parent.
        """
        treeitem = target_treeitem
        while True:
            parent_treeitem = treeitem.parent()
            if parent_treeitem is None:
                return None, None
            parent_item = self.experiment.items[str(parent_treeitem.text(0))]
            if isinstance(parent_item, Sequence):
                return parent_item, str(treeitem.text(0))
            treeitem = parent_treeitem

    def _drop_index(self, parent_item, target_name):
        """Determines the position at which an item is inserted into a
        sequence, namely directly after the target item.

        The position is derived from the item model (parent_item) rather than
        from the tree. The model is authoritative and already reflects that a
        moved item was removed from its parent, whereas the tree is stale at
        this point. Deriving the position from the tree requires error-prone
        corrections for moves within the same sequence.

        Parameters
        ----------
        parent_item : qtitem
            The sequence in which the item is inserted.
        target_name : str
            The name of the item after which the item is inserted.

        Returns
        -------
        int
            The position in the sequence.
        """
        children = parent_item.direct_children()
        if target_name in children:
            return children.index(target_name) + 1
        return len(children)

    @staticmethod
    def _set_drop_event(e, accepted):
        """Accepts or ignores a drop event, if any. A drop event is None when a
        drop is performed programmatically (e.g. by pasting) rather than by
        the user.

        Parameters
        ----------
        e : QDropEvent or None
            A drop event.
        accepted : bool
            Indicates whether the drop is accepted.
        """
        if e is None:
            return
        if accepted:
            e.accept()
        else:
            e.ignore()

    def drop(self, data, e=None, target_treeitem=None):
        """Handles all drops of items onto the overview area or a sequence
        tree: moves, linked copies, and unlinked copies (new items).

        The destination is fully resolved before the experiment structure is
        modified, so that nothing needs to be undone when a drop is rejected
        or cancelled by the user.

        Parameters
        ----------
        data : dict
            A drop-data dictionary.
        e : QDropEvent or None, optional
            A drop event, or None if a target tree item is provided.
        target_treeitem : TreeBaseItem or None, optional
            A target tree item, or None if a drop event is provided.

        Returns
        -------
        bool
            True if the drop was successful, False otherwise.
        """
        self.main_window.set_busy(True)
        try:
            target_treeitem = self._drop_target_treeitem(data, e, target_treeitem)
            reason = self._drop_rejection(data, target_treeitem)
            if reason is not None:
                oslogger.debug('Drop ignored: %s' % reason)
                self._set_drop_event(e, False)
                return False
            # A drop of an existing item onto the unused-items bin deletes the
            # item from the position it was dragged from, like Delete. Other
            # drop types (new items, linked copies) have nothing to detach and
            # are therefore rejected, so that the drop is not silently
            # ignored.
            if self._drop_is_unused_bin(target_treeitem):
                deleted = (
                    data['type'] == 'item-existing'
                    and data['move']
                    and self._drop_delete(data)
                )
                self._set_drop_event(e, deleted)
                self.structure_change.emit()
                return deleted
            target_item_name = str(target_treeitem.text(0))
            if target_item_name not in self.experiment.items:
                oslogger.debug('Drop ignored: unknown target %s' % target_item_name)
                self._set_drop_event(e, False)
                self.structure_change.emit()
                return False
            target_item = self.experiment.items[target_item_name]
            # Determine where the item goes before changing anything.
            mode = self._drop_mode(target_item, target_treeitem)
            if mode is None:
                # The user cancelled the insert-into/after choice.
                self._set_drop_event(e, True)
                return False
            # Get the item to be inserted. For unlinked copies, this creates
            # new items, which are removed again if the drop fails.
            item, new_item_names = self._drop_item(data)
            self._drop_insert(
                data, mode, item, target_item, target_treeitem, new_item_names
            )
            self._set_drop_event(e, True)
            self.structure_change.emit()
            if self.opens_tabs_on_interaction:
                item.open_tab()
            return True
        finally:
            self.main_window.set_busy(False)
            self.end_drag()

    def _drop_insert(
        self, data, mode, item, target_item, target_treeitem, new_item_names
    ):
        """Inserts an item into the experiment at the position indicated by
        the drop mode. A moved item is first detached from its current parent;
        if the insertion then fails, it is put back and any newly created
        items are removed.

        Parameters
        ----------
        data : dict
            A drop-data dictionary.
        mode : str
            'into' to insert into target_item, or 'after' to insert it
            directly after the target.
        item : qtitem
            The item to insert.
        target_item : qtitem
            The item that is dropped onto.
        target_treeitem : TreeBaseItem
            The tree item that is dropped onto.
        new_item_names : list
            The names of items that were created for this drop, and that must
            be removed again if the drop fails.
        """
        is_move = data['type'] == 'item-existing' and data['move']
        try:
            if is_move:
                self._drop_remove(data)
            if mode == 'into':
                target_item.insert_child_item(item.name)
            else:
                parent_item, target_name = self._drop_parent(
                    target_item, target_treeitem
                )
                if parent_item is None:
                    raise ValueError('no parent sequence for target')
                parent_item.insert_child_item(
                    item.name, index=self._drop_index(parent_item, target_name)
                )
        except Exception:
            if is_move:
                self._drop_restore(data)
            for name in new_item_names:
                del self.experiment.items[name]
            raise

    def _drop_remove(self, data):
        """Removes a moved item from its current parent, so that it can be
        re-inserted elsewhere. The overview area is not rebuilt until the item
        has been inserted again.

        Parameters
        ----------
        data : dict
            A drop-data dictionary for an existing item.
        """
        parent_item_name, index = self.parent_from_ancestry(data['ancestry'])
        if parent_item_name not in self.experiment.items:
            oslogger.debug("Don't know how to remove item from %s" % parent_item_name)
            return
        with self.experiment.suppress_rebuild():
            self.experiment.items[parent_item_name].remove_child_item(
                data['item-name'], index
            )

    def _drop_restore(self, data):
        """Puts an item back into its original position, after a failed move.

        Parameters
        ----------
        data : dict
            A drop-data dictionary for an existing item.
        """
        parent_item_name, index = self.parent_from_ancestry(data['ancestry'])
        if parent_item_name in self.experiment.items:
            self.experiment.items[parent_item_name].insert_child_item(
                data['item-name'], index
            )
            self.experiment.build_item_tree()

    # --- Backwards-compatible wrappers ---------------------------------------

    def drop_event_item_existing(self, data, e=None, target_treeitem=None):
        """Handles drop events for item moves and linked copies. Kept for
        backwards compatibility; see drop().

        Parameters
        ----------
        data: dict
            A drop-data dictionary
        e: QDropEvent, optional
            A drop event, or None if a target treeitem is provided.
        target_treeitem: TreeItemItem, optional
            A target tree item.
        """
        if not drag_and_drop.matches(data, ['item-existing']):
            if e is not None:
                e.ignore()
            return
        item_name = data['item-name']
        event_action = 'move_item' if data['move'] else 'linked_copy'
        self.extension_manager.fire(f'prepare_{event_action}', name=item_name)
        self.drop(data, e, target_treeitem=target_treeitem)
        self.extension_manager.fire(event_action, name=item_name)

    def drop_event_item_new(self, data, e=None, target_treeitem=None):
        """Handles drop events for item creation (unlinked copies). Kept for
        backwards compatibility; see drop().

        Like drop_event_item_existing(), the drop is bracketed by a
        prepare_ event and a terminating event (new_items_created), so that
        extensions can treat the creation of items as a single operation,
        irrespective of how many change_item and new_item events it fires
        internally.

        Parameters
        ----------
        data : dict
            A drop-data dictionary.
        e : QDropEvent or None, optional
            A drop event or None if a target treeitem is provided.
        target_treeitem : TreeBaseItem or None, optional
            A target tree item or None if a drop event is specified.

        Returns
        -------
        bool
            True if the drop was successful, False otherwise.
        """
        self.extension_manager.fire('prepare_new_item')
        try:
            return self.drop(data, e, target_treeitem=target_treeitem)
        finally:
            self.extension_manager.fire('new_items_created')

    def drop_get_item_snippet(self, data):
        """Gets the item and list of newly created items for item-snippet
        drops.

        Parameters
        ----------
        data : dict
            The drop data.

        Returns
        -------
        tuple
            An (name, new_items) tuple.
        """
        for item_dict in data['items']:
            if not self.experiment.items.valid_type(item_dict['item-type']):
                raise TypeError(_('Unknown item type: %s') % item_dict['item-type'])
        rename = []
        new_items = []
        main_item = None
        # Loop through all to-be-created items and instantiate them based on
        # the type, name, and script. The script is empty for newly created
        # items, but not for unlinked copies. The name functions as a
        # suggestion, which will be ignored if the suggested name is already
        # taken. In that case, we remember all the renamings and inform all
        # newly created items of this at the very end.
        for item_dict in data['items']:
            item = self.experiment.items.new(
                item_dict['item-type'], item_dict['item-name'], item_dict['script']
            )
            if item_dict['item-name'] == data['main-item-name']:
                main_item = item
            # If the item didn't get the suggested name
            if item.name != item_dict['item-name']:
                rename.append((item_dict['item-name'], item.name))
            new_items.append(item)
            self.extension_manager.fire(
                'new_item', name=item.name, _type=item.item_type
            )
        # Inform all newly created items of any renames that occurred
        for old_name, new_name in rename:
            for item in new_items:
                item.rename(old_name, new_name)
        return main_item, [item.name for item in new_items]

    def drop_get_item_existing(self, data):
        """Gets the item and list of newly created items for existing-item
        drops.

        Parameters
        ----------
        data : dict
            The drop data.

        Returns
        -------
        tuple
            An (name, new_items) tuple, where new_items is always empty for
            existing-item drops.
        """
        if data['item-name'] not in self.experiment.items:
            raise NameError('Unknown item: %s' % data['item-name'])
        return self.experiment.items[data['item-name']], []

    def dropEvent(self, e):
        """Accept drops.

        Parameters
        ----------
        e : QDragLeaveEvent
            A drop event.
        """
        # The focusOutEvent arrives too late, so here we explicitly give the
        # currently opened item the opportunity to get ready
        item_name = self.tabwidget.current_item()
        if item_name is not None:
            self.item_store[item_name].get_ready()
        data = drag_and_drop.receive(e)
        if data['type'] == 'item-snippet':
            self.drop_event_item_new(data, e)
        elif data['type'] == 'item-existing':
            self.drop_event_item_existing(data, e)
        elif data['type'] == 'url-local':
            self.main_window.open_file(path=data['url'])
            e.accept()
        else:
            e.ignore()
        self.end_drag()

    def dragLeaveEvent(self, e):
        """Cancels the drop indicator when a drag leaves.

        Parameters
        ----------
        e : QDragLeaveEvent
            A drag-move event.
        """
        self.end_drag()

    def dragMoveEvent(self, e):
        """Handles drag-move events to see if the item tree can handle
        incoming drops.

        Parameters
        ----------
        e : QDragMoveEvent
            A drag-move event.
        """
        data = drag_and_drop.receive(e)
        self.drop_indicator = None
        if drag_and_drop.matches(data, ['url-local']):
            e.accept()
            self.end_drag()
            return
        if not drag_and_drop.matches(data, ['item-snippet', 'item-existing']):
            e.accept()
            self.end_drag()
            return
        try:
            pos = e.pos()
        except AttributeError:
            # This seems to be a backwards-incompatibility bug in PyQt6,
            # which has not implemented the pos() function
            pos = e.position().toPoint()
        target = self.itemAt(pos)
        if not self.droppable(target, data):
            self.end_drag()
            e.ignore()
            return
        e.accept()
        # Update the drop indicator
        index = self.indexFromItem(target)
        rect = self.visualRect(index)
        if target.name == '__unused__' or (
            target.item.name in self.experiment.items.used()
            and isinstance(target.item, QtStructureItem)
            and target.item.name != self.experiment.var.start
            and target.parent() is not None
        ):
            self.drop_indicator = rect
        else:
            self.drop_indicator = QtCore.QRect(
                rect.left(), rect.bottom(), rect.width(), 0
            )
        self.viewport().update()

    def paintEvent(self, e):
        """A custom pain event for the drop_indicator.

        Parameters
        ----------
        e : QPaintEvent
        """
        painter = QtGui.QPainter(self.viewport())
        self.drawTree(painter, e.region())
        if self.drop_indicator is not None:
            painter.setPen(self.drop_indicator_pen)
            if self.drop_indicator.height() == 0:
                painter.drawLine(
                    self.drop_indicator.topLeft(), self.drop_indicator.topRight()
                )
            else:
                painter.drawRect(self.drop_indicator)

    def contextMenuEvent(self, e):
        """Asks a tree item to show a context menu.

        Parameters
        ----------
        e : QContextMenuEvent
        """
        item = self.itemAt(e.pos())
        if item is not None:
            item.show_context_menu(e.globalPos())

    def keyPressEvent(self, e):
        """
        Capture key presses to auto-activate selected items

        Arguments:
        e -- a QKeyEvent
        """
        super().keyPressEvent(e)
        current_item = self.currentItem()
        if current_item is None:
            return
        if self.opens_tabs_on_interaction:
            # In the overview area, navigating through the items causes tabs
            # to be opened
            if e.key() in self.NAVIGATION_KEYS:
                current_item.open_tab()
            return
        # In a sequence tree, the run-if statements can be changed using
        # Control+Plus (always) and Control+Minus (never)
        self._edit_runif_key(current_item, e)

    def _edit_runif_key(self, treeitem, e):
        """Handles key presses that change the run-if statement of an item.
        Not applicable in the overview area.

        Parameters
        ----------
        treeitem : TreeBaseItem
            The current tree item.
        e : QKeyEvent
            A key event.
        """
        pass

    def recursive_children(self, item):
        """
        Get a list of unused items from the itemtree

        Returns:
        A list of items (strings) that are children of the parent item
        """
        children = []
        for i in range(item.childCount()):
            child = item.child(i)
            children.append(str(child.text(0)))
            children += self.recursive_children(child)
        return children

    def unused_items(self):
        """
        Get a list of unused items

        Returns:
        A list of unused items (names as strings)
        """
        return self.main_window.ui.itemtree.recursive_children(
            self.main_window.ui.itemtree.topLevelItem(
                self.main_window.ui.itemtree.topLevelItemCount() - 1
            )
        )

    def rename(self, from_name, to_name):
        """Renames an item.

        Parameters
        ----------
        from_name : unicode
            The old name.
        to_name : unicode
            The new name.
        """
        self.itemChanged.disconnect()
        for i in range(self.topLevelItemCount()):
            self.topLevelItem(i).rename(from_name, to_name)
        self.itemChanged.connect(self.text_edited)

    def set_icon(self, name, icon):
        """Changes an item's icon.

        Parameters
        ----------
        name : unicode
            The item name.
        icon : unicode
            The icon name.
        """
        self.itemChanged.disconnect()
        for i in range(self.topLevelItemCount()):
            self.topLevelItem(i).set_icon(name, icon)
        self.itemChanged.connect(self.text_edited)

    def start_edit_runif(self):
        """Edits the run-if statement. This is not applicable in the overview
        area.
        """
        target_treeitem = self.currentItem()
        if target_treeitem is None:
            return
        if target_treeitem.parent() is None:
            # The top-level item is the sequence itself, which doesn't have a
            # run-if statement.
            return
        self.editItem(target_treeitem, 1)

    def start_rename(self):
        """Edits the item name."""
        target_treeitem = self.currentItem()
        if (
            target_treeitem is not None
            and target_treeitem.flags() & QtCore.Qt.ItemIsEditable
        ):
            self.editItem(target_treeitem, 0)

    def setup(self, main_window):
        """This function needs to be overridden so that the append button is
        also set up.
        """
        super().setup(main_window)
        if self.append_button is not None:
            self.append_button.setup(main_window)

    def clear(self):
        """If the tree is cleared, we need to unset the target tree item in
        the append menu (if any).
        """
        super().clear()
        if self.append_button is None:
            return
        self.append_button.append_menu.target_treeitem = None

    def focusInEvent(self, e):
        """Select the general tab if no item is currently selected."""
        super().focusInEvent(e)
        if len(self.selectedItems()) == 0:
            self.setCurrentItem(self.topLevelItem(0))


class SequenceTree(TreeOverview):
    """The tree widget that is shown inside the tab of a sequence item. Shows
    run-if statements in a second column, which can be edited, and has a
    button for appending items."""

    def _init_ui(self):
        """Shows a second column with run-if statements."""
        self.setItemDelegateForColumn(1, RunIfDelegate(self))
        self.setHeaderHidden(False)
        self.setHeaderLabels([_('Item name'), _('Run if')])
        self.append_button = True  # created by the constructor
        Shortcut(self, cfg.shortcut_edit_runif, self.start_edit_runif)

    overview_mode = False

    @property
    def opens_tabs_on_interaction(self):
        return False

    def _edit_runif_key(self, treeitem, e):
        """Changes the run-if statement of an item to always (Control+Plus)
        or never (Control+Minus)."""
        if not QtCore.Qt.ControlModifier & e.modifiers():
            return
        if e.key() == QtCore.Qt.Key_Minus:
            treeitem.setText(1, 'never')
        elif e.key() in [QtCore.Qt.Key_Plus, QtCore.Qt.Key_Equal]:
            treeitem.setText(1, 'always')


# Alias for backwards compatibility
tree_overview = TreeOverview
sequence_tree = SequenceTree
