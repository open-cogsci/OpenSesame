# -*- coding:utf-8 -*-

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
from libopensesame.py3compat import *
from libopensesame.oslogging import oslogger
from libqtopensesame.extensions import BaseExtension
from libqtopensesame.misc.translate import translation_context
from libqtopensesame.misc.config import cfg
from .undo_stack import UndoStack
_ = translation_context('undo_manager_ng', category='extension')


class UndoManagerNg(BaseExtension):
    """An extension that implements undo/ redo.

    Every change to the experiment is recorded as a ChangeSet (see
    undo_stack.py), which stores the full script of the experiment before and
    after the change. Undo restores the `before` script, redo restores the
    `after` script, so both directions are fully symmetric.

    Recording is eager and cheap: on every change event the current script is
    serialized (a fraction of a millisecond for a typical experiment) and compared
    with the last recorded state. Only if it differs is a new entry pushed.
    Consecutive changes to the same item (for example, while dragging an
    element across a sketchpad) are coalesced into a single entry by the
    stack, using the item name as the coalesce key.

    Restoring always regenerates the experiment from the stored script (a few
    milliseconds), and then reopens the tab that was active before the restore.
    Structural operations (moves, deletions, renames, regenerations, ...) are
    bracketed by a prepare_ event and a terminating event, and recorded as a
    single entry.
    """

    def event_startup(self):
        """Initializes the extension on startup."""
        self.stack = UndoStack(
            max_size=lambda: max(int(cfg.max_undo_memory) // 2, 1))
        self._restoring = False
        self._structure_depth = 0
        self._last_script = self.experiment.to_string()
        self.undo_action = self.qaction(
            'edit-undo', _('Undo'), self.undo,
            tooltip=_('Undo most recent action'),
            shortcut='Alt+Ctrl+Z'
        )
        # This extension has two actions instead of one. This is a hacky
        # solution to insert the second action after the first one in both
        # the toolbar and menu.
        menu_pos = self.menu_pos()
        if menu_pos is not None:
            submenu_text, index, separator_before, separator_after = menu_pos
            submenu = self.get_submenu(submenu_text)
            submenu.insertAction(self.action, self.undo_action)
        if self.toolbar_pos() is not None:
            self.toolbar.insertAction(self.action, self.undo_action)
        self._update_actions()

    def activate(self):
        """Activates the redo action (undo is added as custom action in
        event_startup).
        """
        self.redo()

    # --- Events ------------------------------------------------------------

    def event_open_experiment(self, path):
        """Discards the history when a new experiment is opened."""
        self.stack.clear()
        self._structure_depth = 0
        self._last_script = self.experiment.to_string()
        self._update_actions()

    def event_change_item(self, name):
        """Records a change to an item, if the script actually changed."""
        if self._restoring or self._structure_depth:
            return
        # An item fires change_item after it has already changed, so the
        # state before the change is simply the last recorded state. The
        # same item may fire this event repeatedly while it is being edited
        # (e.g. while dragging an element across a sketchpad); the stack
        # coalesces these into a single entry.
        self._record(label=_('Edit %s') % name, coalesce_key=name)

    # Structural operations are bracketed by a prepare_ event and a
    # terminating event. All change_item events in between are ignored, so
    # that the many changes that these operations generate do not end up in
    # the undo history as separate entries.

    def event_prepare_regenerate(self):
        self._begin_structure_change()

    def event_regenerate(self):
        self._end_structure_change()

    def event_prepare_new_item(self):
        self._begin_structure_change()

    def event_new_items_created(self):
        self._end_structure_change()

    def event_prepare_delete_item(self, name):
        self._begin_structure_change()

    def event_delete_item(self, name):
        self._end_structure_change()

    def event_prepare_move_item(self, name):
        self._begin_structure_change()

    def event_move_item(self, name):
        self._end_structure_change()

    def event_prepare_linked_copy(self, name):
        self._begin_structure_change()

    def event_linked_copy(self, name):
        self._end_structure_change()

    def event_prepare_rename_item(self, from_name, to_name):
        self._begin_structure_change()

    def event_rename_item(self, from_name, to_name):
        self._end_structure_change()

    def event_prepare_purge_unused_items(self):
        self._begin_structure_change()

    def event_purge_unused_items(self):
        self._end_structure_change()

    def event_prepare_change_experiment(self):
        self._begin_structure_change()

    def event_change_experiment(self):
        self._end_structure_change()

    # --- Recording ---------------------------------------------------------

    def _begin_structure_change(self):
        """Starts a structural operation."""
        if self._restoring:
            return
        self._structure_depth += 1

    def _end_structure_change(self):
        """Ends a structural operation and records it as a single entry."""
        if self._restoring:
            return
        if not self._structure_depth:
            oslogger.debug('undo_manager_ng: structure change ended without '
                           'having started')
            return
        self._structure_depth -= 1
        if not self._structure_depth:
            self._record(label=_('Structural change'))

    def _record(self, label='', coalesce_key=''):
        """Records the current state of the experiment, if it differs from
        the last recorded state.

        Parameters
        ----------
        label : str, optional
            A short human-readable description of the change.
        coalesce_key : str, optional
            A key that identifies the kind of change and the item that it
            applies to. Consecutive entries with the same key are merged
            into one.
        """
        script = self.experiment.to_string()
        if script == self._last_script:
            return
        self.stack.push(self._last_script, script, label=label,
                        coalesce_key=coalesce_key)
        self._last_script = script
        self._update_actions()

    # --- Restoring ---------------------------------------------------------

    def undo(self, dummy=False):
        """Undoes the most recent change."""
        entry = self.stack.undo()
        if entry is None:
            return
        self._restore(entry.before)

    def redo(self):
        """Redoes the most recently undone change."""
        entry = self.stack.redo()
        if entry is None:
            return
        self._restore(entry.after)

    def _restore(self, script):
        """Restores the experiment to a script by regenerating it, and
        reopens the tab that was active before the restore.

        Parameters
        ----------
        script : str
            The script to restore.
        """
        current_item = self.tabwidget.current_item()
        self._restoring = True
        self.main_window.set_busy(True)
        try:
            self.main_window.regenerate(script)
            self._last_script = self.experiment.to_string()
            if current_item is not None and \
                    current_item in self.experiment.items:
                self.experiment.items[current_item].open_tab(
                    select_in_tree=False)
            else:
                self.tabwidget.open_general()
        finally:
            self._restoring = False
            self.main_window.set_busy(False)
        self.main_window.set_unsaved()
        self._update_actions()

    # --- User interface ----------------------------------------------------

    def _update_actions(self):
        """Enables or disables the undo and redo actions."""
        if getattr(self, 'undo_action', None) is not None:
            self.undo_action.setEnabled(self.stack.can_undo())
        self.set_enabled(self.stack.can_redo())

    def show(self):
        """Prints a summary of the undo history to the debug window."""
        if not len(self.stack):
            print('\nThe undo stack is empty')
            return
        print('\nUndo history (oldest first):\n')
        for i, entry in enumerate(self.stack):
            marker = '*' if i == self.stack.index else ' '
            print('%s %d - %s\n' % (marker, i, entry.label))


# Alias for backwards compatibility
undo_manager_ng = UndoManagerNg
