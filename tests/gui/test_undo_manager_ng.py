#!/usr/bin/env python
#-*- coding:utf-8 -*-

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
import os
import sys
import unittest

# These settings must be configured before qtpy imports Qt, and therefore
# cannot be done inside the test methods.
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX', '1')
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu')


SCRIPT_A = (
    '---\nAPI: 3.0\n---\n'
    'set width 1024\n'
    'define sequence experiment\n\trun a "True"\n'
    'define sketchpad a\n\tset duration "0"\n'
    '\tdraw textline text="a" x=0 y=0\n'
    'define sketchpad b\n\tset duration "0"\n'
    '\tdraw textline text="b" x=0 y=0\n'
)
SCRIPT_A_EDITED = SCRIPT_A.replace('text="a"', 'text="A"')
SCRIPT_A_B_EDITED = SCRIPT_A.replace('text="b"', 'text="B"')


class check_undo_stack(unittest.TestCase):
    """Unit tests for the UndoStack data structure, which is the plain-Python
    core of the undo_manager_ng extension (no Qt involved)."""

    def _stack(self, **kwargs):
        from opensesame_extensions.core.undo_manager_ng.undo_stack import (
            UndoStack
        )

        return UndoStack(**kwargs)

    def test_empty_stack(self):
        """A fresh stack has nothing to undo or redo."""
        s = self._stack()
        self.assertFalse(s.can_undo())
        self.assertFalse(s.can_redo())
        self.assertIsNone(s.undo())
        self.assertIsNone(s.redo())
        self.assertEqual(len(s), 0)
        self.assertFalse(bool(s))

    def test_push_undo_redo_roundtrip(self):
        """Undo restores the before state, redo the after state, and the
        can_undo/ can_redo flags track the position in the history."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED, label='edit a')
        self.assertTrue(s.can_undo())
        self.assertFalse(s.can_redo())
        entry = s.undo()
        self.assertEqual(entry.before, SCRIPT_A)
        self.assertFalse(s.can_undo())
        self.assertTrue(s.can_redo())
        entry = s.redo()
        self.assertEqual(entry.after, SCRIPT_A_EDITED)
        self.assertTrue(s.can_undo())
        self.assertFalse(s.can_redo())
        # The states can be undone and redone any number of times.
        self.assertEqual(s.undo().before, SCRIPT_A)
        self.assertEqual(s.redo().after, SCRIPT_A_EDITED)

    def test_undo_restores_before_not_previous_after(self):
        """With two entries, undoing twice must restore the before state of
        the first entry, which is not the same as the after state of any
        later entry."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED, label='edit a')
        s.push(SCRIPT_A_EDITED, SCRIPT_A_B_EDITED, label='edit b')
        self.assertEqual(len(s), 2)
        self.assertEqual(s.undo().before, SCRIPT_A_EDITED)
        self.assertEqual(s.undo().before, SCRIPT_A)
        self.assertFalse(s.can_undo())
        self.assertEqual(s.redo().after, SCRIPT_A_EDITED)
        self.assertEqual(s.redo().after, SCRIPT_A_B_EDITED)
        self.assertFalse(s.can_redo())

    def test_redo_branch_is_discarded_on_new_change(self):
        """After an undo, a new change replaces the redo branch instead of
        being appended to it."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED)
        s.push(SCRIPT_A_EDITED, SCRIPT_A_B_EDITED)
        s.undo()
        self.assertTrue(s.can_redo())
        s.push(SCRIPT_A_EDITED, SCRIPT_A_B_EDITED)
        self.assertEqual(len(s), 2)
        self.assertFalse(s.can_redo())
        self.assertEqual(s.index, 1)

    def test_unchanged_state_is_not_recorded(self):
        """Pushing identical before and after states creates no entry."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A)
        self.assertFalse(s.can_undo())
        self.assertEqual(len(s), 0)

    def test_coalescing_merges_into_last_entry(self):
        """Changes with the same coalesce key as the last applied entry are
        merged into it, keeping the before state of the first change and the
        after state of the last change."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED, label='edit a', coalesce_key='a')
        s.push(SCRIPT_A_EDITED, SCRIPT_A_B_EDITED, label='edit b',
               coalesce_key='a')
        self.assertEqual(len(s), 1)
        entry = s.peek()
        self.assertEqual(entry.before, SCRIPT_A)
        self.assertEqual(entry.after, SCRIPT_A_B_EDITED)
        self.assertEqual(entry.label, 'edit b')

    def test_no_coalescing_across_different_keys(self):
        """Changes with a different coalesce key are separate entries."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED, coalesce_key='a')
        s.push(SCRIPT_A_EDITED, SCRIPT_A_B_EDITED, coalesce_key='b')
        self.assertEqual(len(s), 2)

    def test_no_coalescing_without_key(self):
        """Changes without a coalesce key are never merged."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED)
        s.push(SCRIPT_A_EDITED, SCRIPT_A_B_EDITED)
        self.assertEqual(len(s), 2)

    def test_no_coalescing_across_undo_boundary(self):
        """After an undo, a change is not merged into the undone entry, even
        if the coalesce key matches. Otherwise the redo branch would be lost
        and the user could no longer undo the new change.

        Note that the history is linear (not branching), so pushing after an
        undo replaces the redo branch rather than adding a second entry. The
        essential point is that the new entry starts from the state that the
        undo restored, and is itself undoable.
        """
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED, coalesce_key='a')
        s.undo()
        s.push(SCRIPT_A, SCRIPT_A_B_EDITED, coalesce_key='a')
        # The undone entry has been replaced, not merged with.
        self.assertEqual(len(s), 1)
        self.assertFalse(s.can_redo())
        entry = s.peek()
        self.assertEqual(entry.before, SCRIPT_A)
        self.assertEqual(entry.after, SCRIPT_A_B_EDITED)
        # The new change is itself undoable, back to the state that was
        # restored by the undo.
        self.assertEqual(s.undo().before, SCRIPT_A)
        self.assertFalse(s.can_undo())

    def test_coalescing_identical_after_state_is_noop(self):
        """Coalescing with an identical after state does not change the
        entry."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED, coalesce_key='a')
        s.push(SCRIPT_A_EDITED, SCRIPT_A_EDITED, coalesce_key='a')
        self.assertEqual(len(s), 1)
        self.assertEqual(s.peek().after, SCRIPT_A_EDITED)

    def test_history_is_trimmed_by_size(self):
        """The history is capped by the combined size of its entries, not by
        the number of entries, and trimming never leaves a completely empty
        history while entries remain."""
        max_size = 2 * len(SCRIPT_A)
        s = self._stack(max_size=max_size)
        for i in range(10):
            s.push(SCRIPT_A, SCRIPT_A + 'x' * i, label=str(i))
        self.assertGreater(len(s), 0)
        self.assertEqual(s.index, len(s) - 1)
        # The most recent entry is always retained, even though it is larger
        # than the maximum size on its own (before and after script together
        # are roughly twice the size of the script). The history is therefore
        # capped at max_size plus that single entry.
        self.assertEqual(s.peek().label, '9')
        self.assertLessEqual(s.size, max_size + s.peek().size)
        # If the most recent entry fits, the history stays within the cap.
        s = self._stack(max_size=4 * len(SCRIPT_A))
        for i in range(10):
            s.push(SCRIPT_A, SCRIPT_A_EDITED, label=str(i))
        self.assertLessEqual(s.size, 4 * len(SCRIPT_A))

    def test_trim_keeps_index_consistent(self):
        """After trimming, the index still refers to the entry that was last
        applied, so undo continues to work."""
        # Each entry is roughly twice the size of the script (before and
        # after), so with a maximum size of three scripts only the most
        # recent entry fits.
        s = self._stack(max_size=3 * len(SCRIPT_A))
        for i in range(10):
            s.push(SCRIPT_A, SCRIPT_A + 'x' * i, label=str(i))
        self.assertEqual(s.index, len(s) - 1)
        entry = s.undo()
        # The most recent entry is the one that is undone.
        self.assertEqual(entry.label, '9')
        self.assertEqual(s.index, len(s) - 2)

    def test_trim_never_removes_undone_entries_only(self):
        """Trimming removes the oldest entries first, and leaves at least one
        entry to redo."""
        s = self._stack(max_size=3 * len(SCRIPT_A))
        for i in range(10):
            s.push(SCRIPT_A, SCRIPT_A + 'x' * i)
        s.undo()
        s.undo()
        self.assertTrue(s.can_redo())

    def test_clear(self):
        """clear() empties the history and resets the position."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED)
        s.clear()
        self.assertFalse(s.can_undo())
        self.assertFalse(s.can_redo())
        self.assertEqual(len(s), 0)
        self.assertEqual(s.index, -1)

    def test_peek_does_not_move(self):
        """peek() returns the next entry without changing the history."""
        s = self._stack()
        self.assertIsNone(s.peek())
        self.assertIsNone(s.peek('redo'))
        s.push(SCRIPT_A, SCRIPT_A_EDITED)
        self.assertEqual(s.peek().before, SCRIPT_A)
        self.assertIsNone(s.peek('redo'))
        self.assertEqual(s.index, 0)
        with self.assertRaises(ValueError):
            s.peek('sideways')

    def test_labels(self):
        """undo_labels() lists the labels of all entries, oldest first, also
        after entries have been undone."""
        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED, label='one')
        s.push(SCRIPT_A_EDITED, SCRIPT_A_B_EDITED, label='two')
        self.assertEqual(s.undo_labels(), ['one', 'two'])
        s.undo()
        self.assertEqual(s.undo_labels(), ['one', 'two'])

    def test_entries_are_immutable(self):
        """ChangeSet objects are immutable, so that the history cannot be
        modified by accident."""
        from opensesame_extensions.core.undo_manager_ng.undo_stack import (
            ChangeSet
        )

        s = self._stack()
        s.push(SCRIPT_A, SCRIPT_A_EDITED, label='one')
        entry = s.peek()
        self.assertIsInstance(entry, ChangeSet)
        with self.assertRaises(Exception):
            entry.before = 'changed'
        # And because entries are never modified in place, the entry that was
        # returned earlier is not affected by later changes to the stack.
        s.push(SCRIPT_A_EDITED, SCRIPT_A_B_EDITED, coalesce_key='a')
        self.assertEqual(entry.before, SCRIPT_A)
        self.assertEqual(entry.after, SCRIPT_A_EDITED)


class check_undo_manager_ng(unittest.TestCase):
    """End-to-end tests for the undo_manager_ng extension, run against the
    real (offscreen) GUI."""

    @classmethod
    def setUpClass(cls):
        import libqtopensesame
        from pathlib import Path
        from libopensesame import misc
        from openexp import resources
        from libopensesame.py3compat import safe_open

        misc.parse_environment_file()
        resources.add_resource_folder(
            Path(libqtopensesame.__file__).parent / 'resources')
        try:
            from qtpy import QtWebEngineWidgets
        except ImportError:
            pass
        from qtpy.QtWidgets import QApplication
        try:
            from pyqt_code_editor.worker import manager as worker_manager
            worker_manager.start_worker_pool = lambda: None
        except ImportError:
            pass
        argv = ['opensesame', '--start-clean']
        cls._old_argv = sys.argv[:]
        sys.argv = argv[:]
        cls.app = QApplication.instance() or QApplication(argv)
        from libqtopensesame.misc.config import cfg
        cfg.register('plugin_enabled_analytics', True)
        cfg.plugin_enabled_analytics = False
        # The old undo manager is disabled, so that it does not interfere.
        cfg.register('plugin_enabled_undo_manager', True)
        cfg.plugin_enabled_undo_manager = False
        from libqtopensesame.qtopensesame import QtOpenSesame
        cls.win = QtOpenSesame(cls.app)
        cls.win.resume_init()
        cls.win.restore_window_state()
        cls.win.show()
        cls.app.processEvents()
        with safe_open(resources['templates/default.osexp'], 'r') as fd:
            cls._default_script = fd.read()

    @classmethod
    def tearDownClass(cls):
        cls.win.save_state = lambda *args, **kwds: None
        cls.win.save_unsaved_changes = lambda: True
        cls.win.close()
        cls.app.processEvents()
        sys.argv = cls._old_argv

    def setUp(self):
        """Reloads the default template, so that every test starts from a
        known structure with an empty undo history."""
        from libqtopensesame.items.experiment import Experiment

        self.win.tabwidget.close_all()
        self.win.open_experiment(
            Experiment(self.win, 'experiment', self._default_script),
            add_to_recent=False)
        self.app.processEvents()
        self.tree = self.win.ui.itemtree
        self.ext = self.win.extension_manager['undo_manager_ng']
        self.app.processEvents()

    # --- Helpers ------------------------------------------------------------

    def _state(self):
        """Returns (undo_enabled, redo_enabled, n_entries, index)."""
        return (
            self.ext.undo_action.isEnabled(),
            self.ext.action.isEnabled(),
            len(self.ext.stack),
            self.ext.stack.index,
        )

    def _script(self):
        return self.win.experiment.to_string()

    def _edit(self, name, description='edited'):
        """Changes an item's description through the regular change_item
        path."""
        item = self.win.experiment.items[name]
        item.open_tab()
        self.app.processEvents()
        item.var.set('description', description)
        item.update_script()
        self.app.processEvents()
        return item

    def _build_sequence(self, names):
        """Replaces the children of the experiment sequence with freshly
        created sketchpads with the specified names. The setup itself is
        not recorded in the undo history, so that structural tests start
        from a clean slate."""
        exp = self.win.experiment.items['experiment']
        exp.items = []
        for name in names:
            item = self.win.experiment.items.new('sketchpad', name)
            exp.insert_child_item(item.name, index=len(exp.items))
        self.win.experiment.build_item_tree()
        self.app.processEvents()
        self.ext.stack.clear()
        self.ext._last_script = self._script()
        return exp

    def _children(self, name='experiment'):
        return [child for child, _, _ in self.win.experiment.items[name].items]

    def _tree_item(self, name):
        def walk(item):
            if getattr(item, 'name', None) == name:
                return item
            for i in range(item.childCount()):
                found = walk(item.child(i))
                if found is not None:
                    return found
            return None
        for item in self.tree.items():
            found = walk(item)
            if found is not None:
                return found
        return None

    def _drag_data(self, source_name):
        from libqtopensesame.items.qtstructure_item import QtStructureItem

        source_item = self.win.experiment.items[source_name]
        source_treeitem = self._tree_item(source_name)
        return {
            'type': 'item-existing',
            'move': True,
            'item-name': source_name,
            'item-type': source_item.item_type,
            'structure-item': isinstance(source_item, QtStructureItem),
            'ancestry': source_treeitem.ancestry()[1],
            'script': '',
            'application-id': self.win._id(),
        }

    def _move(self, source_name, target_name):
        self.tree.drop_event_item_existing(
            self._drag_data(source_name),
            target_treeitem=self._tree_item(target_name))
        self.app.processEvents()

    def _drop_new_sketchpad(self, name='new_sketchpad'):
        """Creates a new item through the drag-and-drop path, which is the
        regular path for creating items."""
        data = {
            'type': 'item-snippet',
            'main-item-name': name,
            'items': [{
                'item-type': 'sketchpad',
                'item-name': name,
                'script': '',
            }],
        }
        ok = self.tree.drop_event_item_new(
            data, target_treeitem=self._tree_item('experiment'))
        self.app.processEvents()
        self.assertTrue(ok)
        return name

    # --- Item-level changes ------------------------------------------------

    def test_history_is_empty_after_open(self):
        """Opening an experiment should give a clean, empty undo history."""
        self.assertEqual(self._state(), (False, False, 0, -1))

    def test_actions_track_history(self):
        """The undo action should be enabled after a change; the redo action
        only after something has been undone."""
        self.assertFalse(self.ext.undo_action.isEnabled())
        self._edit('welcome')
        self.assertTrue(self.ext.undo_action.isEnabled())
        self.ext.undo()
        self.app.processEvents()
        self.assertTrue(self.ext.action.isEnabled())
        self.ext.redo()
        self.app.processEvents()
        self.assertFalse(self.ext.action.isEnabled())
        self.assertTrue(self.ext.undo_action.isEnabled())

    def test_edit_undo(self):
        """Undoing an item change restores the previous item state and the
        previous full script."""
        before = self._script()
        self._edit('welcome', 'changed')
        self.assertIn('changed', self._script())
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), before)
        self.assertEqual(
            self.win.experiment.items['welcome'].var.get('description'),
            'Displays stimuli')

    def test_edit_undo_redo_roundtrip(self):
        """An item change survives an undo/ redo roundtrip."""
        before = self._script()
        self._edit('welcome', 'changed')
        changed = self._script()
        self.assertNotEqual(changed, before)
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), before)
        self.ext.redo()
        self.app.processEvents()
        self.assertEqual(self._script(), changed)

    def test_undo_is_repeatable(self):
        """Undo and redo can be applied any number of times."""
        self._edit('welcome', 'changed')
        changed = self._script()
        before = None
        for _ in range(3):
            self.ext.undo()
            self.app.processEvents()
            before = self._script()
            self.ext.redo()
            self.app.processEvents()
            self.assertEqual(self._script(), changed)
        self.assertNotEqual(before, changed)

    def test_two_edits_two_undos(self):
        """Edits of different items are separate entries and require two
        undos, passing through the intermediate state."""
        self._edit('welcome', 'changed welcome')
        intermediate = self._script()
        self._edit('getting_started', 'changed getting_started')
        self.assertEqual(len(self.ext.stack), 2)
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), intermediate)
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(
            self.win.experiment.items['welcome'].var.get('description'),
            'Displays stimuli')
        self.assertFalse(self.ext.stack.can_undo())

    def test_edits_of_same_item_are_coalesced(self):
        """A burst of changes to the same item results in a single undo
        entry, which is undone in one go."""
        before = self._script()
        item = self._edit('welcome', 'first')
        item.var.set('description', 'second')
        item.update_script()
        self.app.processEvents()
        self.assertEqual(len(self.ext.stack), 1)
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), before)
        self.assertEqual(
            self.win.experiment.items['welcome'].var.get('description'),
            'Displays stimuli')

    def test_new_edit_after_undo_discards_redo(self):
        """After an undo, a new edit discards the redo branch, and the new
        edit is undoable back to the restored state."""
        self._edit('welcome', 'changed')
        self.ext.undo()
        self.app.processEvents()
        restored = self._script()
        self.assertTrue(self.ext.stack.can_redo())
        self._edit('welcome', 'different')
        self.assertFalse(self.ext.stack.can_redo())
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), restored)

    def test_edit_of_new_item_is_undoable(self):
        """Editing an item that was just created is undoable, and never
        restores an invalid script."""
        name = self._drop_new_sketchpad()
        self.assertIn(name, self.win.experiment.items)
        # The creation is a structural change and is committed immediately.
        self.assertTrue(self.ext.stack.can_undo())
        self._edit(name, 'edited new item')
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(
            self.win.experiment.items[name].var.get('description'),
            'Displays stimuli')
        self.assertIn(name, self.win.experiment.items)

    def test_active_tab_is_reopened_after_undo(self):
        """After an undo, the tab that was active before the restore is
        opened again, so that the user lands back where they were working."""
        self._edit('welcome', 'changed')
        self.win.experiment.items['welcome'].open_tab()
        self.assertEqual(self.win.tabwidget.current_item(), 'welcome')
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(
            self.win.experiment.items['welcome'].var.get('description'),
            'Displays stimuli')
        self.assertEqual(self.win.tabwidget.current_item(), 'welcome')

    def test_undo_to_missing_item_falls_back_to_general_tab(self):
        """If the active item no longer exists after an undo (e.g. it was
        created and then undone), the general properties tab is opened."""
        name = self._drop_new_sketchpad()
        self._edit(name, 'edited')
        self.assertEqual(self.win.tabwidget.current_item(), name)
        self.ext.undo()  # undoes the edit
        self.app.processEvents()
        self.ext.undo()  # undoes the creation of the item
        self.app.processEvents()
        self.assertNotIn(name, self.win.experiment.items)
        # The item is gone, so the general properties tab is shown instead.
        self.assertIsNone(self.win.tabwidget.current_item())

    # --- Structural changes ------------------------------------------------

    def test_move_undo_redo(self):
        """Undoing a move restores the original order, and redo re-applies
        it."""
        self._build_sequence(['A', 'B', 'C'])
        before = self._script()
        self._move('B', 'C')
        self.assertEqual(self._children(), ['A', 'C', 'B'])
        moved = self._script()
        self.assertEqual(len(self.ext.stack), 1)
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._children(), ['A', 'B', 'C'])
        self.assertEqual(self._script(), before)
        self.assertTrue(self.ext.stack.can_redo())
        self.ext.redo()
        self.app.processEvents()
        self.assertEqual(self._children(), ['A', 'C', 'B'])
        self.assertEqual(self._script(), moved)

    def test_delete_item_undo_redo(self):
        """Undoing a deletion puts the item back, and redo deletes it
        again."""
        self._build_sequence(['A', 'B'])
        before = self._script()
        del self.win.experiment.items['A']
        self.app.processEvents()
        self.assertEqual(self._children(), ['B'])
        self.assertNotIn('A', self.win.experiment.items)
        deleted = self._script()
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._children(), ['A', 'B'])
        self.assertEqual(self._script(), before)
        self.ext.redo()
        self.app.processEvents()
        self.assertEqual(self._children(), ['B'])
        self.assertEqual(self._script(), deleted)

    def test_rename_item_undo_redo(self):
        """Undoing a rename restores the old name everywhere, including in
        the sequence that refers to the item."""
        self._build_sequence(['A', 'B'])
        before = self._script()
        self.win.experiment.items.rename('A', 'A_renamed')
        self.app.processEvents()
        renamed = self._script()
        self.assertIn('run A_renamed', renamed)
        self.assertNotIn('run A "', renamed)
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), before)
        self.assertIn('A', self.win.experiment.items)
        self.assertNotIn('A_renamed', self.win.experiment.items)
        self.assertEqual(self._children(), ['A', 'B'])
        self.ext.redo()
        self.app.processEvents()
        self.assertEqual(self._script(), renamed)

    def test_new_item_undo_redo(self):
        """Undoing the creation of an item removes it, and redo brings it
        back."""
        before = self._script()
        name = self._drop_new_sketchpad()
        self.assertIn(name, self.win.experiment.items)
        self.assertIn(name, self._children())
        created = self._script()
        self.ext.undo()
        self.app.processEvents()
        self.assertNotIn(name, self.win.experiment.items)
        self.assertEqual(self._script(), before)
        self.ext.redo()
        self.app.processEvents()
        self.assertIn(name, self.win.experiment.items)
        self.assertEqual(self._script(), created)

    def test_regenerate_undo(self):
        """Undoing a regeneration of the experiment from script restores the
        previous experiment."""
        before = self._script()
        # The title is an experiment-wide variable (part of the preamble),
        # so changing it requires a complete regeneration.
        self.assertIn('set title "New experiment"', before)
        script = before.replace('set title "New experiment"',
                                'set title "Regenerated"')
        self.assertNotEqual(script, before)
        self.win.regenerate(script)
        self.app.processEvents()
        self.assertIn('Regenerated', self._script())
        regenerated = self._script()
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), before)
        self.ext.redo()
        self.app.processEvents()
        self.assertEqual(self._script(), regenerated)

    def test_purge_unused_items_undo(self):
        """Undoing a purge brings the purged items back."""
        self._build_sequence(['A', 'B'])
        self.win.experiment.items.new('sketchpad', 'purge_me')
        self.app.processEvents()
        self.assertIn('purge_me', self.win.experiment.items.unused())
        # items.new() fires no change event, so record the creation
        # explicitly to establish the baseline for the purge.
        self.ext._record(label='Edit purge_me')
        purged_before = self._script()
        em = self.win.extension_manager
        em.fire('prepare_purge_unused_items')
        with self.win.experiment.suppress_rebuild():
            for name in list(self.win.experiment.items.unused()):
                self.win.experiment.items[name].close_tab()
                del self.win.experiment.items[name]
        self.win.experiment.build_item_tree()
        em.fire('purge_unused_items')
        self.app.processEvents()
        self.assertNotIn('purge_me', self.win.experiment.items)
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), purged_before)
        self.assertIn('purge_me', self.win.experiment.items)

    def test_change_experiment_undo(self):
        """Undoing a change of the experiment-wide properties (here: the
        title) restores the previous value."""
        em = self.win.extension_manager
        before = self._script()
        em.fire('prepare_change_experiment')
        self.win.experiment.var.set('title', 'Changed title')
        self.app.processEvents()
        em.fire('change_experiment')
        self.app.processEvents()
        self.assertIn('Changed title', self._script())
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), before)
        self.assertNotIn('Changed title', self._script())

    def test_structure_change_is_one_entry(self):
        """A structural operation results in exactly one entry, irrespective
        of how many change_item events it fires internally."""
        self._build_sequence(['A', 'B', 'C'])
        self._move('A', 'C')
        self.assertEqual(self._children(), ['B', 'C', 'A'])
        self.assertEqual(len(self.ext.stack), 1)
        self._move('A', 'B')
        self.assertEqual(self._children(), ['B', 'A', 'C'])
        self.assertEqual(len(self.ext.stack), 2)

    def test_edit_then_structure_change(self):
        """An edit followed by a structural change results in two separate
        entries, both undoable."""
        self._build_sequence(['A', 'B'])
        self._edit('welcome', 'changed')
        # Dropping an item *after* a target that directly precedes it is a
        # no-op; the move must actually reorder the children.
        self._move('A', 'B')
        self.assertEqual(self._children(), ['B', 'A'])
        self.assertEqual(len(self.ext.stack), 2)
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._children(), ['A', 'B'])
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(
            self.win.experiment.items['welcome'].var.get('description'),
            'Displays stimuli')

    # --- Bookkeeping and robustness ----------------------------------------

    def test_open_experiment_clears_history(self):
        """Opening a new experiment discards the undo history."""
        self._edit('welcome', 'changed')
        self.assertTrue(self.ext.stack.can_undo())
        self.setUp()
        self.assertFalse(self.ext.stack.can_undo())
        self.assertFalse(self.ext.stack.can_redo())
        self.assertEqual(len(self.ext.stack), 0)

    def test_undo_on_empty_history_is_noop(self):
        """Undoing an empty history is a harmless no-op."""
        before = self._script()
        self.ext.undo()
        self.app.processEvents()
        self.assertEqual(self._script(), before)
        self.assertEqual(self._state(), (False, False, 0, -1))

    def test_redo_on_empty_future_is_noop(self):
        """Redoing without anything to redo is a harmless no-op."""
        self._edit('welcome', 'changed')
        before = self._script()
        self.ext.redo()
        self.app.processEvents()
        self.assertEqual(self._script(), before)

    def test_history_is_bounded(self):
        """The history does not grow beyond the configured memory limit."""
        from libqtopensesame.misc.config import cfg

        old = cfg.max_undo_memory
        # Each entry stores the full script twice (before and after), and the
        # extension passes half the configured memory to the stack. A single
        # entry therefore already fills the limit.
        cfg.max_undo_memory = 2 * len(self._script())
        try:
            for i in range(10):
                self._edit('welcome', 'change %d' % i)
            self.assertEqual(len(self.ext.stack), 1)
            self.assertLessEqual(self.ext.stack.size, cfg.max_undo_memory +
                                 len(self.ext.stack.peek().label) +
                                 len(self.ext.stack.peek().coalesce_key))
        finally:
            cfg.max_undo_memory = old

    def test_manager_is_not_suspended_after_undo(self):
        """Undo/ redo must not leave the extension manager suspended, because
        that silently disables all extensions."""
        self._edit('welcome', 'changed')
        self.ext.undo()
        self.app.processEvents()
        self.assertFalse(self.win.extension_manager._suspended)
        self._build_sequence(['A', 'B'])
        self._move('A', 'B')
        self.ext.undo()
        self.app.processEvents()
        self.assertFalse(self.win.extension_manager._suspended)
        self.assertEqual(self.win.extension_manager._suspend_depth, 0)

    def test_suspend_until_context_resumes_after_exception(self):
        """An exception inside a suspend_until() context does not leave the
        extension manager suspended."""
        em = self.win.extension_manager
        with self.assertRaises(ValueError):
            with em.suspend_until('regenerate'):
                self.assertTrue(em._suspended)
                raise ValueError('boom')
        self.assertFalse(em._suspended)
        self.assertIsNone(em._suspended_until)
        self.assertEqual(em._suspend_depth, 0)

    def test_suspend_until_context_resumes_on_event(self):
        """The terminating event of a suspend_until() context resumes the
        extension manager, also when fired from within the context."""
        em = self.win.extension_manager
        with em.suspend_until('regenerate'):
            self.assertTrue(em._suspended)
            em.fire('regenerate')
            self.assertFalse(em._suspended)
        self.assertFalse(em._suspended)

    def test_suspend_until_nested(self):
        """Nested suspend_until() contexts keep the manager suspended until
        the outermost context is left."""
        em = self.win.extension_manager
        with em.suspend_until('regenerate'):
            self.assertTrue(em._suspended)
            with em.suspend_until('regenerate'):
                self.assertTrue(em._suspended)
            # Still suspended: only the outermost context resumes.
            self.assertTrue(em._suspended)
        self.assertFalse(em._suspended)

    def test_suspend_until_legacy_form(self):
        """The legacy, non-context form of suspend_until() (used by the old
        undo manager) still suspends until the event is fired."""
        em = self.win.extension_manager
        em.suspend_until('regenerate')
        em.fire('change_item', name='welcome')
        self.assertTrue(em._suspended)
        em.fire('regenerate')
        self.assertFalse(em._suspended)

    def test_undo_shortcuts(self):
        """The undo and redo actions have keyboard shortcuts."""
        from qtpy.QtGui import QKeySequence

        empty = QKeySequence().toString()
        self.assertNotEqual(self.ext.undo_action.shortcut().toString(), empty)
        self.assertNotEqual(self.ext.action.shortcut().toString(), empty)

    def test_show(self):
        """show() prints a summary without crashing, for an empty and a
        non-empty history."""
        import io
        from contextlib import redirect_stdout

        for _ in range(2):
            with redirect_stdout(io.StringIO()) as buffer:
                self.ext.show()
            self.assertIn('undo', buffer.getvalue().lower())
            self._edit('welcome', 'changed')


if __name__ == '__main__':
    unittest.main()
