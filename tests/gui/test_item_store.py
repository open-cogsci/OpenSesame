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
            _type='inline_script', name='store_test_item'
        )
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
            _type='definitely_not_a_plugin', name='store_missing_item'
        )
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

        self.assertTrue(
            self.win.ui.itemtree.findItems(
                'welcome_renamed', QtCore.Qt.MatchFixedString | QtCore.Qt.MatchRecursive
            )
        )
        result = self.win.experiment.items.rename('welcome_renamed', 'welcome')
        self.assertEqual(result, 'welcome')
        self.assertIn('welcome', self.win.experiment.items)

    def test_rename_item_failures(self):
        """items.rename() should refuse to rename a nonexistent item or an
        item to its current name, and should auto-generate a unique name
        when the requested name is empty or already taken."""
        self.assertIsNone(self.win.experiment.items.rename('no_such_item', 'whatever'))
        self.assertIsNone(self.win.experiment.items.rename('welcome', 'welcome'))
        for to_name in ('', 'experiment'):
            result = self.win.experiment.items.rename('welcome', to_name)
            self.assertIsNotNone(result)
            self.assertNotEqual(result, to_name)
            self.win.experiment.items.rename(result, 'welcome')
        self.assertIn('welcome', self.win.experiment.items)

    def test_available_item_types(self):
        """Availability is filtered, ordered, and free of duplicates."""
        from unittest import mock
        from libqtopensesame.misc.config import cfg

        items = self.win.experiment.items
        with mock.patch.object(
            items, 'is_supported', side_effect=lambda item_type: item_type != 'loop'
        ):
            available = items.available_item_types()
        self.assertNotIn('loop', available)
        self.assertIn('sequence', available)
        self.assertEqual(len(available), len(set(available)))
        core = [item for item in self.win.experiment.core_items if item in available]
        self.assertEqual(available[: len(core)], core)

        key = 'plugin_enabled_notepad'
        cfg.register(key, True)
        old_value = cfg[key]
        try:
            cfg[key] = False
            self.assertNotIn('notepad', items.available_item_types())
        finally:
            cfg[key] = old_value

    def test_reference_docs(self):
        """Reference lookup is side-effect free and script bodies parse."""
        from libopensesame.exceptions import ItemTypeDoesNotExist
        from libopensesame.item import Item
        from libqtopensesame.items.qtitem import QtItem

        items = self.win.experiment.items
        names_before = set(items)
        unsaved_before = self.win.unsaved_changes
        item_types = (
            'sequence',
            'loop',
            'sketchpad',
            'feedback',
            'keyboard_response',
            'mouse_response',
            'sampler',
            'synth',
            'logger',
            'inline_script',
            'advanced_delay',
            'coroutines',
            'form_base',
            'form_consent',
            'form_multiple_choice',
            'form_text_display',
            'form_text_input',
            'joystick',
            'notepad',
            'quest_staircase_init',
            'quest_staircase_next',
            'repeat_cycle',
            'reset_feedback',
            'srbox',
            'touch_response',
        )
        for item_type in item_types:
            with self.subTest(item_type=item_type):
                doc = items.reference_doc(item_type)
                self.assertIsInstance(doc, str)
                self.assertTrue(doc)
                self.assertFalse(doc.startswith('\n'))
                if item_type not in ('inline_script'):
                    # These are script bodies. The two inline-code documents
                    # are API guides and are validated separately below.
                    self.assertFalse(doc.startswith('define '))
                    item_class = items.item_class(item_type)
                    item = item_class.__new__(item_class)
                    Item.__init__(
                        item, f'reference_doc_{item_type}', self.win.experiment, doc
                    )
        self.assertEqual(names_before, set(items))
        self.assertEqual(unsaved_before, self.win.unsaved_changes)
        self.assertIsNone(QtItem.reference_doc)
        self.assertNotEqual(
            items.reference_doc('coroutines'), items.reference_doc('sequence')
        )
        with self.assertRaises(ItemTypeDoesNotExist):
            items.reference_doc('definitely_not_a_plugin')

    def test_all_first_party_plugins_have_reference_docs(self):
        """Every built-in plugin and bundled extension has a reference."""
        items = self.win.experiment.items
        first_party = {
            'advanced_delay',
            'coroutines',
            'form_base',
            'form_consent',
            'form_multiple_choice',
            'form_text_display',
            'form_text_input',
            'joystick',
            'notepad',
            'quest_staircase_init',
            'quest_staircase_next',
            'repeat_cycle',
            'reset_feedback',
            'srbox',
            'touch_response',
        }
        discovered = {plugin.name for plugin in items.plugin_manager}
        self.assertTrue(first_party <= discovered, first_party - discovered)
        for item_type in sorted(first_party):
            with self.subTest(plugin=item_type):
                doc = items.reference_doc(item_type)
                self.assertIsInstance(doc, str)
                self.assertTrue(doc.strip())
                self.assertFalse(doc.startswith('\n'))
        # Deprecated old-style plugins use a separate loading API and return
        # no reference document rather than failing class resolution.
        for plugin in items.plugin_manager:
            if not hasattr(plugin, 'item_class'):
                self.assertIsNone(items.reference_doc(plugin.name))

    def test_inline_reference_examples(self):
        """The complete inline examples are syntactically valid."""
        import ast

        doc = self.win.experiment.items.reference_doc('inline_script')
        for phase in ('PREPARE', 'RUN'):
            script = doc.split(f'# START_{phase}_PHASE\n', 1)[1].split(
                f'# END_{phase}_PHASE', 1
            )[0]
            ast.parse(script)

    def test_toolbar_uses_shared_availability(self):
        """The toolbar and append menu share the item-store enumeration."""
        from unittest import mock

        items = self.win.experiment.items
        toolbar = self.win.ui.toolbar_items
        with mock.patch.object(
            items, 'available_item_types', return_value=['sketchpad', 'notepad']
        ) as available:
            toolbar.build()
            self.assertEqual(
                [item.item for item in toolbar._items], ['sketchpad', 'notepad']
            )
            available.assert_called_once_with(
                check_supported=hasattr(self.win, 'extension_manager')
            )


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
        html = self._parser().to_html('~~~ python\nvar.x = 1\n~~~')
        self.assertIn('var.x', html)
        self.assertNotIn('~~~', html)


if __name__ == '__main__':
    unittest.main()
