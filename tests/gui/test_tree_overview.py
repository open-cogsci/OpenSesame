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
from unittest import mock

# These settings must be configured before qtpy imports Qt, and therefore
# cannot be done inside the test methods.
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX', '1')
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu')


class check_tree_overview(unittest.TestCase):
    """Tests the overview tree widget: item selection, renaming through both
    the programmatic and the itemChanged signal paths, fold state, and
    deletion of a child item (which rebuilds the whole tree, the code path
    involved in the #836 crash).
    """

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
        # The code editor's worker pool spawns multiprocessing children,
        # which are not needed by these tests and can keep the test
        # process alive at exit. The pool is disabled.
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
        from libqtopensesame.qtopensesame import QtOpenSesame
        from libqtopensesame.items.experiment import Experiment
        cls.win = QtOpenSesame(cls.app)
        cls.win.resume_init()
        cls.win.restore_window_state()
        cls.win.show()
        cls.app.processEvents()
        cls.tree = cls.win.ui.itemtree
        with safe_open(resources['templates/default.osexp'], 'r') as fd:
            cls._default_script = fd.read()

    def setUp(self):
        """Reloads the default experiment template, so that every test starts
        from a known structure, irrespective of what earlier tests did."""
        from libqtopensesame.items.experiment import Experiment

        self.win.tabwidget.close_all()
        self.win.open_experiment(
            Experiment(self.win, 'experiment', self._default_script),
            add_to_recent=False)
        self.tree = self.win.ui.itemtree
        self.app.processEvents()

    @classmethod
    def tearDownClass(cls):
        cls.win.save_state = lambda *args, **kwds: None
        cls.win.save_unsaved_changes = lambda: True
        cls.win.close()
        cls.app.processEvents()
        sys.argv = cls._old_argv

    def _reset_experiment(self):
        """Replaces the current experiment by a fresh copy of the default
        template, so that item names from earlier (sub)tests do not collide."""
        from libqtopensesame.items.experiment import Experiment

        self.win.tabwidget.close_all()
        self.win.open_experiment(
            Experiment(self.win, 'experiment', self._default_script),
            add_to_recent=False)
        self.app.processEvents()
        self.tree = self.win.ui.itemtree

    def _build_sequence(self, names):
        """Replaces the children of the experiment sequence with freshly
        created leaf items (sketchpads) with the specified names, so that a
        test starts from a known, flat sequence.

        Parameters
        ----------
        names : list of str
            The names of the items, in order.
        """
        exp = self.win.experiment.items['experiment']
        exp.items = []
        for name in names:
            item = self.win.experiment.items.new('sketchpad', name)
            exp.insert_child_item(item.name, index=len(exp.items))
        self.win.experiment.build_item_tree()
        self.app.processEvents()
        return [child for child, _, _ in exp.items]

    def _move(self, source_name, target_name):
        """Performs a move of source_name onto target_name (a leaf, so no
        popup menu is shown) through the same code path as drag-and-drop."""
        from libqtopensesame.items.qtstructure_item import QtStructureItem

        target_treeitem = (
            self._unused_bin() if target_name == '__unused__'
            else self._tree_item(target_name)
        )
        self.tree.drop_event_item_existing(
            self._drag_data(source_name), target_treeitem=target_treeitem)

    def _drag_data(self, source_name):
        """Returns drop data for a move of source_name, as it would be
        produced by dragging the item in the overview area."""
        from libqtopensesame.items.qtstructure_item import QtStructureItem

        source_treeitem = self._tree_item(source_name)
        source_item = self.win.experiment.items[source_name]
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

    def _unused_bin(self):
        """Returns the tree item of the unused-items bin."""
        return self.tree.topLevelItem(self.tree.topLevelItemCount() - 1)

    def _bin_children(self):
        """Returns the names of the items that are listed in the unused-items
        bin."""
        bin_item = self._unused_bin()
        return [bin_item.child(i).name for i in range(bin_item.childCount())]

    def _children(self, name='experiment'):
        return [child for child, _, _ in self.win.experiment.items[name].items]

    def _tree_items(self, name):
        """Returns all tree items that correspond to an item name. Linked
        copies of an item share a name, so there may be more than one."""
        return [item for item in self._walk_all()
                if getattr(item, 'name', None) == name]

    def _tree_item(self, name):
        """Returns the tree_item_item widget for an experiment item. The
        items() method only returns top-level items and their direct
        children, so the tree is walked recursively."""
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

    def test_tree_is_populated(self):
        """The default experiment template should populate the tree."""
        self.assertGreater(self.tree.topLevelItemCount(), 0)
        self.assertIsNotNone(self._tree_item('welcome'))
        self.assertIsNotNone(self._tree_item('getting_started'))

    def test_select_item(self):
        """select_item() should select the matching tree item without
        opening an editor tab."""
        self.tree.select_item('welcome', open_tab=False)
        selected = self.tree.selectedItems()
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].text(0), 'welcome')

    def test_text_edited_rename(self):
        """Editing the item name in the tree (the itemChanged path) should
        rename the item through experiment.items.rename()."""
        tree_item = self._tree_item('welcome')
        self.assertIsNotNone(tree_item)
        tree_item.setText(0, 'welcome_edited')
        self.tree.text_edited(tree_item, 0)
        self.assertIn('welcome_edited', self.win.experiment.items)
        tree_item = self._tree_item('welcome_edited')
        tree_item.setText(0, 'welcome')
        self.tree.text_edited(tree_item, 0)
        self.assertIn('welcome', self.win.experiment.items)

    def test_fold_state(self):
        """The fold state should round-trip without errors."""
        fold_state = self.tree.get_fold_state()
        self.assertIsInstance(fold_state, dict)
        self.assertGreater(len(fold_state), 0)
        self.tree.set_fold_state(fold_state)

    def test_unused_items(self):
        """unused_items() should return a list of item names."""
        unused = self.tree.unused_items()
        self.assertIsInstance(unused, list)

    def test_rebuild_preserves_fold_state(self):
        """Collapsing an item and then rebuilding the tree (the code path
        that runs on any structural change) should leave the item collapsed,
        and should not affect other items.
        """
        tree_item = self._tree_item('experiment')
        self.assertIsNotNone(tree_item)
        self.assertTrue(tree_item.isExpanded())
        unused_item = self.tree.topLevelItem(1)
        unused_expanded = unused_item.isExpanded()
        tree_item.setExpanded(False)
        self.win.experiment.build_item_tree()
        tree_item = self._tree_item('experiment')
        self.assertFalse(tree_item.isExpanded())
        self.assertEqual(self.tree.topLevelItem(1).isExpanded(),
                         unused_expanded)

    def test_rebuild_preserves_deep_fold_state(self):
        """Fold state should be captured for items at any depth, not only for
        top-level items and their direct children.
        """
        exp = self.win.experiment.items['experiment']
        # Create a nested structure: experiment -> block_sequence -> nested
        exp.insert_child_item(self.win.experiment.items.new('sequence', 'block_sequence').name)
        block = self.win.experiment.items['block_sequence']
        block.insert_child_item('welcome')
        self.win.experiment.build_item_tree()
        block_item = self._tree_item('block_sequence')
        self.assertIsNotNone(block_item)
        self.assertTrue(block_item.isExpanded())
        block_item.setExpanded(False)
        self.assertFalse(block_item.isExpanded())
        self.win.experiment.build_item_tree()
        self.assertFalse(self._tree_item('block_sequence').isExpanded())

    def test_rebuild_preserves_selection(self):
        """Selecting an item and then rebuilding the tree should keep the
        same item selected.
        """
        self.tree.clearSelection()
        self.tree.select_item('getting_started', open_tab=False)
        selected = self.tree.selectedItems()
        self.assertEqual(len(selected), 1)
        self.win.experiment.build_item_tree()
        selected = self.tree.selectedItems()
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].text(0), 'getting_started')

    def test_rename_unrelated_item_keeps_fold_state(self):
        """Renaming an item should not change the fold state of unrelated
        items, because fold-state keys are based on ancestry rather than on
        name paths.
        """
        tree_item = self._tree_item('experiment')
        self.assertIsNotNone(tree_item)
        tree_item.setExpanded(False)
        self.win.experiment.items.rename('welcome', 'welcome_renamed')
        self.assertFalse(self._tree_item('experiment').isExpanded())
        self.win.experiment.items.rename('welcome_renamed', 'welcome')

    def test_linked_copies_have_independent_fold_state(self):
        """Linked copies of the same item occur at different positions in
        the tree, and should therefore have independent fold states. (With
        name-based keys they would collapse together.)
        """
        exp = self.win.experiment.items['experiment']
        # Build: experiment -> [block_sequence, welcome]
        #        block_sequence -> [welcome]
        # 'welcome' is a leaf, so a second linked copy cannot cause recursion.
        block = self.win.experiment.items.new('sequence', 'block_sequence')
        exp.insert_child_item(block.name)
        block.insert_child_item('welcome')
        self.win.experiment.build_item_tree()
        welcome_items = self._tree_items('welcome')
        self.assertEqual(len(welcome_items), 2)
        # The two linked copies have distinct keys, which is what allows
        # independent state
        keys = {self.tree._fold_key(item) for item in welcome_items}
        self.assertEqual(len(keys), 2)
        # Fold state applies to the parent of each copy: 'experiment' and
        # 'block_sequence'. Collapse one and expand the other, then rebuild.
        block_item = self._tree_item('block_sequence')
        exp_item = self._tree_item('experiment')
        block_item.setExpanded(False)
        exp_item.setExpanded(True)
        self.win.experiment.build_item_tree()
        self.assertFalse(self._tree_item('block_sequence').isExpanded())
        self.assertTrue(self._tree_item('experiment').isExpanded())

    def test_drag_starts_only_after_movement(self):
        """A press without movement should not start a drag, whereas a press
        followed by movement beyond the drag threshold should start a drag
        with a payload that identifies the pressed item.
        """
        from qtpy import QtCore, QtTest
        from libqtopensesame.misc import drag_and_drop
        from unittest import mock

        tree_item = self._tree_item('welcome')
        self.assertIsNotNone(tree_item)
        # Show the tab first, so that the one-shot inhibit_drag flag (set
        # when a tab is shown for the first time) is not in effect.
        self.win.experiment.items['welcome'].open_tab()
        self.app.processEvents()
        pos = self.tree.visualItemRect(tree_item).center()
        viewport = self.tree.viewport()
        with mock.patch.object(drag_and_drop, 'send') as send:
            QtTest.QTest.mousePress(viewport, QtCore.Qt.LeftButton, pos=pos)
            QtTest.QTest.mouseRelease(viewport, QtCore.Qt.LeftButton, pos=pos)
            self.app.processEvents()
            self.assertFalse(send.called)
            QtTest.QTest.mousePress(viewport, QtCore.Qt.LeftButton, pos=pos)
            QtTest.QTest.mouseMove(
                viewport, pos + QtCore.QPoint(40, 40))
            self.app.processEvents()
            QtTest.QTest.mouseRelease(
                viewport, QtCore.Qt.LeftButton, pos=pos + QtCore.QPoint(40, 40))
            self.app.processEvents()
            self.assertTrue(send.called)
            data = send.call_args[0][1]
            self.assertEqual(data['type'], 'item-existing')
            self.assertEqual(data['item-name'], 'welcome')
            self.assertTrue(data['move'])

    def _walk_all(self):
        """Yields all tree items, depth-first."""
        def walk(item):
            yield item
            for i in range(item.childCount()):
                yield from walk(item.child(i))
        for i in range(self.tree.topLevelItemCount()):
            yield from walk(self.tree.topLevelItem(i))

    def test_drop_on_unused_bin_deletes_item(self):
        """Dropping a used item onto the unused-items bin deletes it from the
        sequence it was dragged from, in the same way as Delete: the item
        itself is not permanently deleted, and therefore appears in the
        bin."""
        self._reset_experiment()
        self._build_sequence(['A', 'B'])
        self._move('A', '__unused__')
        self.assertEqual(self._children(), ['B'])
        self.assertIn('A', self.win.experiment.items)
        self.assertIn('A', self.win.experiment.items.unused())
        self.assertIn('A', self._bin_children())

    def test_drop_on_unused_bin_only_deletes_dragged_copy(self):
        """If an item occurs more than once (as linked copies), dropping one
        copy onto the unused-items bin should only delete that copy."""
        self._reset_experiment()
        exp = self.win.experiment.items['experiment']
        self._build_sequence(['A', 'B'])
        exp.insert_child_item('A', index=len(exp.items))
        self.win.experiment.build_item_tree()
        self.app.processEvents()
        self.assertEqual(self._children(), ['A', 'B', 'A'])
        # Drag the first copy of A onto the bin
        data = self._drag_data('A')
        self.tree.drop_event_item_existing(
            data, target_treeitem=self._unused_bin())
        self.app.processEvents()
        self.assertEqual(self._children(), ['B', 'A'])
        self.assertNotIn('A', self.win.experiment.items.unused())

    def test_drop_on_unused_bin_deletes_children_of_sequence(self):
        """Dropping a sequence onto the unused-items bin also makes its
        children unused, because they are no longer referenced."""
        self._reset_experiment()
        exp = self.win.experiment.items['experiment']
        block = self.win.experiment.items.new('sequence', 'block_sequence')
        exp.insert_child_item(block.name, index=len(exp.items))
        block.insert_child_item('getting_started', index=0)
        exp.remove_child_item('getting_started', index=-1)
        self.win.experiment.build_item_tree()
        self.app.processEvents()
        self.assertIn('block_sequence', self._children())
        self._move('block_sequence', '__unused__')
        self.assertNotIn('block_sequence', self._children())
        unused = self.win.experiment.items.unused()
        self.assertIn('block_sequence', unused)
        self.assertIn('getting_started', unused)

    def test_drop_start_item_on_unused_bin_is_rejected(self):
        """The entry point of the experiment cannot be deleted."""
        self._reset_experiment()
        self.assertEqual(self.win.experiment.var.start, 'experiment')
        before = self._children()
        self._move('experiment', '__unused__')
        # The start item still exists, still has its children, is not unused,
        # and the user has been told why.
        self.assertIn('experiment', self.win.experiment.items)
        self.assertEqual(self._children(), before)
        self.assertNotIn('experiment', self.win.experiment.items.unused())
        self.assertNotIn('experiment', self._bin_children())

    def test_drop_linked_copy_on_unused_bin_is_rejected(self):
        """A linked copy has nothing to detach, and dropping it onto the
        unused-items bin is therefore rejected rather than silently
        ignored."""
        self._reset_experiment()
        self._build_sequence(['A', 'B'])
        data = self._drag_data('A')
        data['move'] = False
        ok = self.tree.drop_event_item_existing(
            data, target_treeitem=self._unused_bin())
        self.assertFalse(ok)
        self.assertEqual(self._children(), ['A', 'B'])

    def test_item_can_be_dragged_out_of_unused_bin(self):
        """After an item has been dropped onto the unused-items bin, it can be
        dragged back into a sequence, which makes it used again."""
        self._reset_experiment()
        self._build_sequence(['A', 'B'])
        self._move('A', '__unused__')
        self.assertIn('A', self._bin_children())
        # Drag A out of the bin again, onto B
        bin_item = self._unused_bin()
        a_item = [bin_item.child(i) for i in range(bin_item.childCount())
                  if bin_item.child(i).name == 'A'][0]
        data = self._drag_data('A')
        data['ancestry'] = a_item.ancestry()[1]
        self.tree.drop_event_item_existing(
            data, target_treeitem=self._tree_item('B'))
        self.app.processEvents()
        self.assertEqual(self._children(), ['B', 'A'])
        self.assertNotIn('A', self.win.experiment.items.unused())

    def test_move_within_sequence_positions(self):
        """Moving an item onto another item places it directly after the
        target, irrespective of whether the move goes up or down within the
        same sequence. (The index must be derived from the item model, not
        from the stale tree; see #718.)
        """
        for source, target, expected in [
            ('A', 'C', ['B', 'C', 'A']),
            ('A', 'B', ['B', 'A', 'C']),
            ('B', 'A', ['A', 'B', 'C']),
            ('B', 'C', ['A', 'C', 'B']),
            ('C', 'A', ['A', 'C', 'B']),
            ('C', 'B', ['A', 'B', 'C']),
        ]:
            with self.subTest(source=source, target=target):
                self._reset_experiment()
                self._build_sequence(['A', 'B', 'C'])
                self._move(source, target)
                self.assertEqual(self._children(), expected)

    def test_move_across_sequences(self):
        """Moving an item from one sequence to another removes it from the
        source and inserts it after the target in the destination."""
        self._reset_experiment()
        exp = self.win.experiment.items['experiment']
        block = self.win.experiment.items.new('sequence', 'block_sequence')
        # block_sequence is a direct child of experiment, and its own
        # children are rendered because the overview shows two levels.
        exp.insert_child_item(block.name, index=len(exp.items))
        block.insert_child_item('getting_started', index=0)
        self._build_sequence(['A', 'B'])
        exp.insert_child_item(block.name, index=len(exp.items))
        self.win.experiment.build_item_tree()
        self.app.processEvents()
        # Move A (from experiment) onto getting_started (a leaf inside
        # block_sequence, which is a direct child of experiment and thus
        # rendered in the overview).
        self._move('A', 'getting_started')
        self.assertEqual(self._children(), ['B', 'block_sequence'])
        self.assertEqual(
            self._children('block_sequence'), ['getting_started', 'A'])

    def test_move_cancelled_restores_item(self):
        """Cancelling the insert-into/after popup must leave the structure
        unchanged."""
        from unittest import mock

        self._reset_experiment()
        self._build_sequence(['A', 'B'])
        exp = self.win.experiment.items['experiment']
        block = self.win.experiment.items.new('sequence', 'block_sequence')
        exp.insert_child_item(block.name, index=len(exp.items))
        self.win.experiment.build_item_tree()
        self.app.processEvents()
        before = self._children()
        # Dropping onto a structure item (block_sequence) shows a popup menu,
        # which blocks for user input. It is mocked to simulate a cancel.
        with mock.patch('libqtopensesame.widgets.tree_overview.PopupMenu') \
                as popup:
            popup.return_value.show.return_value = None
            self._move('A', 'block_sequence')
        self.assertEqual(self._children(), before)

    def test_new_item_cancelled_is_removed(self):
        """Cancelling the popup for a newly created (unlinked) item must
        remove the item from the store again."""
        from unittest import mock

        exp = self.win.experiment.items['experiment']
        block = self.win.experiment.items.new('sequence', 'block_sequence')
        exp.insert_child_item(block.name, index=len(exp.items))
        self.win.experiment.build_item_tree()
        self.app.processEvents()
        data = {
            'type': 'item-snippet',
            'main-item-name': 'new_sketchpad',
            'items': [{
                'item-type': 'sketchpad',
                'item-name': 'new_sketchpad',
                'script': '',
            }],
        }
        with mock.patch('libqtopensesame.widgets.tree_overview.PopupMenu')                 as popup:
            popup.return_value.show.return_value = None
            ok = self.tree.drop_event_item_new(
                data, target_treeitem=self._tree_item('block_sequence'))
        self.assertFalse(ok)
        self.assertNotIn('new_sketchpad', self.win.experiment.items)

    def test_y_copy_paste_item(self):
        """Copying an item and pasting it onto another tree item should
        create a duplicate through drop_event_item_new(), the same code
        path used by drag-and-drop (including the target-treeitem
        resolution added for #836)."""
        source = self._tree_item('welcome')
        target = self._tree_item('experiment')
        self.assertIsNotNone(source)
        self.assertIsNotNone(target)
        before = set(self.win.experiment.items)
        source.copy_unlinked()
        target.paste()
        self.app.processEvents()
        new_items = set(self.win.experiment.items) - before
        self.assertEqual(len(new_items), 1)
        copy_name = new_items.pop()
        # The copy should be linked into the target sequence.
        self.assertIn('run %s' % copy_name,
                      self.win.experiment.items['experiment'].to_string())
        # Clean up: permanently delete the copy, confirming the dialog.
        from qtpy import QtWidgets
        copy_item = self._tree_item(copy_name)
        with mock.patch.object(QtWidgets.QMessageBox, 'question',
                               return_value=QtWidgets.QMessageBox.Yes):
            copy_item.permanently_delete()
        self.app.processEvents()
        self.assertNotIn(copy_name, self.win.experiment.items)

    def test_z_delete_child_item(self):
        """Deleting a child item removes it from its parent and rebuilds the
        tree; the item itself remains in the item store as an unused item.
        Runs last because it modifies the experiment structure.
        """
        tree_item = self._tree_item('getting_started')
        self.assertIsNotNone(tree_item)
        self.assertTrue(tree_item.is_deletable())
        tree_item.delete()
        self.app.processEvents()
        # The item is no longer part of the experiment sequence.
        self.assertNotIn('run getting_started',
                         self.win.experiment.items['experiment'].to_string())
        # But it still exists as an unused item.
        self.assertIn('getting_started', self.win.experiment.items)
        self.assertIn('getting_started', self.tree.unused_items())


if __name__ == '__main__':
    unittest.main()
