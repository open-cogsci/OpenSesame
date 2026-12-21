#!/usr/bin/env python
"""
This file is part of OpenSesame.

OpenSesame is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

OpenSesame is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
General Public License for more details.

You should have received a copy of the GNU General Public License
along with OpenSesame.  If not, see <http://www.gnu.org/licenses/>.
"""
import unittest


class check_item_store(unittest.TestCase):
    """Tests the GUI item store (qtitem_store), which is what the application
    uses for item creation, renaming and deletion, including the interface
    updates (unsaved flag, tree rename, extension events) that the plain
    libopensesame item store does not perform.

    The main window is the offscreen window shared by all GUI tests; see
    conftest.py.
    """

    def test_new_item(self):
        """items.new() should create the item and flag the experiment as
        unsaved."""
        item = self.win.experiment.items.new(
            _type='inline_script', name='store_test_item')
        self.assertIn('store_test_item', self.win.experiment.items)
        self.assertEqual(item.item_type, 'inline_script')
        self.assertTrue(self.win.unsaved_changes)
        del self.win.experiment.items['store_test_item']
        self.app.processEvents()
        self.assertNotIn('store_test_item', self.win.experiment.items)

    def test_new_item_unknown_type(self):
        """items.new() should fall back to a missing_item placeholder when
        the plugin cannot be loaded."""
        item = self.win.experiment.items.new(
            _type='definitely_not_a_plugin', name='store_missing_item')
        self.assertIn('store_missing_item', self.win.experiment.items)
        self.assertEqual(item.item_type, 'missing_item')
        del self.win.experiment.items['store_missing_item']
        self.app.processEvents()

    def test_rename_item(self):
        """items.rename() should rename the item in the store, the tree and
        the experiment, and flag the experiment as unsaved."""
        result = self.win.experiment.items.rename('welcome', 'welcome_renamed')
        self.assertEqual(result, 'welcome_renamed')
        self.assertIn('welcome_renamed', self.win.experiment.items)
        self.assertNotIn('welcome', self.win.experiment.items)
        # The overview tree should have been updated as well.
        from qtpy import QtCore
        self.assertTrue(self.win.ui.itemtree.findItems(
            'welcome_renamed',
            QtCore.Qt.MatchFixedString | QtCore.Qt.MatchRecursive))
        result = self.win.experiment.items.rename(
            'welcome_renamed', 'welcome')
        self.assertEqual(result, 'welcome')
        self.assertIn('welcome', self.win.experiment.items)

    def test_rename_item_failures(self):
        """items.rename() should refuse to rename a nonexistent item or an
        item to its current name, and should auto-generate a unique name
        when the requested name is empty or already taken."""
        self.assertIsNone(
            self.win.experiment.items.rename('no_such_item', 'whatever'))
        self.assertIsNone(
            self.win.experiment.items.rename('welcome', 'welcome'))
        for to_name in ('', 'experiment'):
            result = self.win.experiment.items.rename('welcome', to_name)
            self.assertIsNotNone(result)
            self.assertNotEqual(result, to_name)
            self.win.experiment.items.rename(result, 'welcome')
        self.assertIn('welcome', self.win.experiment.items)


class check_markdown_parser(unittest.TestCase):
    """Tests the Markdown parser used by the embedded browser to render
    help pages (.md files)."""

    def _parser(self):
        from libqtopensesame.misc.markdown_parser import MarkdownParser

        return MarkdownParser(self.win)

    def test_to_html(self):
        """to_html() should convert Markdown to HTML."""
        html = self._parser().to_html('# Title\n\nSome **bold** text.')
        self.assertIn('<h1', html)
        self.assertIn('Title', html)
        self.assertIn('<strong>', html)

    def test_to_html_title(self):
        """A 'title:' line at the start should become an <h1> heading."""
        html = self._parser().to_html('title: My Page\n\nBody text.')
        self.assertIn('<h1', html)
        self.assertIn('My Page', html)

    def test_highlight_python(self):
        """~~~python blocks should be syntax-highlighted to HTML."""
        html = self._parser().to_html(
            '~~~ python\nvar.x = 1\n~~~')
        self.assertIn('var.x', html)
        self.assertNotIn('~~~', html)


if __name__ == '__main__':
    unittest.main()
