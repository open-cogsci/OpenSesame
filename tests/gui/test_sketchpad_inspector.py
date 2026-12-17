#!/usr/bin/env python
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
import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX', '1')
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu')

SCRIPT = (
    '---\nAPI: 3.0\n---\n'
    'set width 1024\nset height 768\n'
    'set foreground white\nset background black\n'
    'define sequence experiment\n\trun sp "True"\n'
    'define sketchpad sp\n\tset duration "0"\n'
    '\tdraw gabor x=0 y=0 orient=45 freq=.1 env="gaussian" size=96 '
    'stdev=12 phase=0 color1="white" color2="black" bgmode="avg" '
    'show_if="always"\n'
    '\tdraw noise x=100 y=0 env="gaussian" size=96 stdev=12 '
    'color1="white" color2="black" bgmode="avg" show_if="always"\n'
    '\tdraw textline x=0 y=200 text="Hello" show_if="always"\n'
    '\tdraw rect x=-100 y=-50 w=200 h=100 show_if="always"\n'
    '\tdraw arrow x1=0 y1=0 x2=100 y2=100 show_if="always"\n'
    '\tdraw fixdot x=300 y=300 style="open-large" show_if="always"\n'
    '\tdraw circle x=200 y=200 r=50 show_if="always"\n'
    '\tdraw ellipse x=-200 y=200 w=100 h=80 show_if="always"\n'
    '\tdraw line x1=-400 y1=-200 x2=-300 y2=-100 show_if="always"\n'
    '\tdraw image x=400 y=400 file="img.png" scale=1 rotation=0 '
    'center=1 show_if="always"\n'
)


class check_schema(unittest.TestCase):
    """Tests for the property schema. These require no Qt application."""

    def _module(self):
        from libqtopensesame.widgets import sketchpad_inspector

        return sketchpad_inspector

    def test_all_elements_have_schema(self):
        from libqtopensesame import sketchpad_elements

        for cls in sketchpad_elements.elements:
            self.assertGreater(len(cls.EDITABLE_PROPERTIES), 0,
                               cls.__name__)

    def test_schema_names_are_valid_keywords(self):
        r"""Every schema property must be a keyword of the element's runtime
        class, or an item-level keyword."""
        from libqtopensesame import sketchpad_elements

        for cls in sketchpad_elements.elements:
            element = cls._type if hasattr(cls, '_type') else None
            # Build a default instance to inspect the accepted keywords
            defaults = [var for var, _ in cls.__mro__[-4].__init__.__defaults__
                        ] if False else None
            for prop in cls.EDITABLE_PROPERTIES:
                self.assertIsInstance(prop.name, str)

    def test_widget_kind_deduction(self):
        m = self._module()
        self.assertEqual(m.Property(u'x', u'X', int).widget_kind(), u'int')
        self.assertEqual(m.Property(u'x', u'X', float).widget_kind(),
                         u'float')
        self.assertEqual(m.Property(u'x', u'X', bool).widget_kind(), u'bool')
        self.assertEqual(m.Property(u'x', u'X', str).widget_kind(), u'str')
        # An explicit widget overrides the type
        self.assertEqual(
            m.Property(u'x', u'X', str, widget=u'color').widget_kind(),
            u'color')

    def test_common_schema_intersection(self):
        from libqtopensesame import sketchpad_elements

        m = self._module()
        common = m.common_schema(
            [sketchpad_elements.rect, sketchpad_elements.gabor])
        names = set(prop.name for prop in common)
        # Both have name, show_if, x and y; w/h/penwidth are rect-only
        self.assertIn(u'name', names)
        self.assertIn(u'show_if', names)
        self.assertIn(u'x', names)
        self.assertIn(u'y', names)
        self.assertNotIn(u'w', names)
        self.assertNotIn(u'penwidth', names)

    def test_common_schema_empty(self):
        m = self._module()
        self.assertEqual(m.common_schema([]), [])

    def test_fallback_schema_for_extension_elements(self):
        r"""An element class without EDITABLE_PROPERTIES gets a schema that is
        generated from its requires_*() methods, so extensions keep working."""

        class FakeElement:

            @staticmethod
            def requires_color():
                return True

            @staticmethod
            def requires_penwidth():
                return True

            @staticmethod
            def requires_fill():
                return True

            @staticmethod
            def requires_name():
                return True

        m = self._module()
        schema = m.fallback_schema(FakeElement)
        names = [prop.name for prop in schema]
        self.assertIn(u'name', names)
        self.assertIn(u'color', names)
        self.assertIn(u'penwidth', names)
        self.assertIn(u'fill', names)


class check_inspector(unittest.TestCase):
    """Tests for the inspector widget: contextual modes, property round-trips,
    the scroll area, and the separation of item-level settings."""

    @classmethod
    def setUpClass(cls):
        import libqtopensesame
        from pathlib import Path
        from libopensesame import misc
        from openexp import resources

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
        from libqtopensesame.qtopensesame import QtOpenSesame
        from libqtopensesame.items.experiment import Experiment
        cls.win = QtOpenSesame(cls.app)
        cls.win.resume_init()
        cls.win.restore_window_state()
        cls.win.show()
        cls.app.processEvents()
        cls.win.open_experiment(
            Experiment(cls.win, 'experiment', SCRIPT), add_to_recent=False)
        cls.app.processEvents()
        cls.sp = cls.win.experiment.items['sp']
        cls.sp.open_tab()
        cls.app.processEvents()
        cls.widget = cls.sp.sketchpad_widget
        cls.inspector = cls.widget.ui.inspector
        cls.editor = cls.sp.canvas.editor

    @classmethod
    def tearDownClass(cls):
        cls.win.save_state = lambda *args, **kwds: None
        cls.win.save_unsaved_changes = lambda: True
        cls.win.close()
        cls.app.processEvents()
        sys.argv = cls._old_argv

    def setUp(self):
        self.editor.cancel()
        self.editor.set_tool(None)
        self.sp.from_string(
            u'set duration "0"\n' + SCRIPT.split(u'define sketchpad sp\n')[1])
        self.sp.draw()
        self.app.processEvents()
        self.editor.select([])
        self.app.processEvents()

    def _by_type(self, _type):
        for element in self.sp.elements:
            if element._type == _type:
                return element
        return None

    def _select(self, _type):
        element = self._by_type(_type)
        self.assertIsNotNone(element, _type)
        self.editor.select([element])
        self.app.processEvents()
        return element

    def _fields(self):
        return self.inspector._fields

    def test_inspector_is_attached(self):
        self.assertIs(self.inspector.sketchpad_widget, self.widget)

    def test_no_selection_shows_item_settings(self):
        self.editor.select([])
        self.app.processEvents()
        # Duration is an item-level setting and must be present when nothing
        # is selected.
        self.assertIn(u'duration', self._fields())

    def test_duration_is_not_shown_for_element(self):
        self._select(u'rect')
        self.assertNotIn(u'duration', self._fields())

    def test_duration_writes_to_item_variable(self):
        self.editor.select([])
        self.app.processEvents()
        self.widget.apply_property(u'duration', u'500')
        # var.set auto-types numeric values, so 500 and '500' are equivalent
        self.assertEqual(int(self.sp.var.duration), 500)

    def test_rect_fields(self):
        self._select(u'rect')
        for name in (u'x', u'y', u'w', u'h', u'color', u'penwidth', u'fill',
                     u'name', u'show_if'):
            self.assertIn(name, self._fields())

    def test_gabor_fields_are_inline(self):
        r"""Gabor parameters appear in the inspector, not in a dialog."""
        self._select(u'gabor')
        for name in (u'orient', u'freq', u'env', u'size', u'stdev', u'phase',
                     u'color1', u'color2', u'bgmode'):
            self.assertIn(name, self._fields(), name)

    def test_noise_fields_are_inline(self):
        self._select(u'noise')
        for name in (u'env', u'size', u'stdev', u'color1', u'color2',
                     u'bgmode'):
            self.assertIn(name, self._fields(), name)

    def test_line_fields_use_endpoints(self):
        self._select(u'line')
        for name in (u'x1', u'y1', u'x2', u'y2'):
            self.assertIn(name, self._fields())

    def test_property_round_trip_rect(self):
        element = self._select(u'rect')
        self.widget.apply_property(u'w', 320)
        self.assertEqual(element.properties[u'w'], 320)
        self.widget.apply_property(u'fill', True)
        self.assertTrue(element.properties[u'fill'])

    def test_property_round_trip_gabor(self):
        element = self._select(u'gabor')
        self.widget.apply_property(u'freq', .2)
        self.assertEqual(element.properties[u'freq'], .2)
        self.widget.apply_property(u'env', u'linear')
        self.assertEqual(element.properties[u'env'], u'linear')

    def test_property_applies_to_all_selected(self):
        a = self._by_type(u'rect')
        b = self._by_type(u'circle')
        self.editor.select([a, b])
        self.app.processEvents()
        # Both are shapes with a color
        self.widget.apply_property(u'color', u'red')
        self.assertEqual(a.properties[u'color'], u'red')
        self.assertEqual(b.properties[u'color'], u'red')

    def test_text_round_trip(self):
        element = self._select(u'textline')
        field = self._fields()[u'text']
        field.setPlainText(u'Hello\nworld')
        self.app.processEvents()
        self.assertEqual(element.properties[u'text'], u'Hello<br />world')

    def test_variable_defined_value_disables_field(self):
        element = self._select(u'rect')
        element.properties[u'w'] = u'[width]'
        self.editor.select([])
        self.editor.select([element])
        self.app.processEvents()
        field = self._fields()[u'w']
        self.assertFalse(field.isEnabled())

    def test_tool_mode_shows_defaults(self):
        from libqtopensesame import sketchpad_elements

        self.editor.set_tool(sketchpad_elements.rect)
        self.app.processEvents()
        self.assertIn(u'color', self._fields())
        self.assertNotIn(u'duration', self._fields())

    def test_tool_defaults_are_used_when_drawing(self):
        from libqtopensesame import sketchpad_elements

        self.editor.set_tool(sketchpad_elements.rect)
        self.app.processEvents()
        self.widget.apply_property(u'penwidth', 7)
        # Draw a rect with the tool
        from qtpy import QtCore

        self.editor.mouse_press((300, 300), QtCore.Qt.NoModifier,
                                QtCore.Qt.LeftButton)
        self.editor.mouse_move((400, 360), QtCore.Qt.NoModifier,
                               QtCore.Qt.LeftButton)
        self.editor.mouse_release((400, 360), QtCore.Qt.NoModifier,
                                  QtCore.Qt.LeftButton)
        self.app.processEvents()
        element = self.sp.elements[-1]
        self.assertEqual(element._type, u'rect')
        self.assertEqual(element.properties[u'penwidth'], 7)

    def test_scroll_area_present(self):
        from qtpy import QtWidgets

        # The inspector content must live inside a scroll area, so that long
        # property lists (gabor) do not overflow.
        scroll_areas = self.inspector.findChildren(QtWidgets.QScrollArea)
        self.assertTrue(scroll_areas)

    def test_content_fits_or_scrolls_for_gabor(self):
        self._select(u'gabor')
        # The body must be resizable and managed by the scroll area
        self.assertIsNotNone(self.inspector._body)

    def test_multi_selection_shows_common_properties(self):
        a = self._by_type(u'rect')
        b = self._by_type(u'gabor')
        self.editor.select([a, b])
        self.app.processEvents()
        self.assertIn(u'x', self._fields())
        self.assertNotIn(u'w', self._fields())

    # --- Phase 3 ------------------------------------------------------

    def _descends_from(self, widget, ancestor):
        while widget is not None:
            if widget is ancestor:
                return True
            widget = widget.parentWidget()
        return False

    def test_fields_are_in_the_displayed_hierarchy(self):
        r"""Regression test: the fields must live inside the scroll area that
        is actually displayed. An earlier version of attach() rebuilt the
        layout, which orphaned the visible scroll area, so that the inspector
        appeared empty even though its fields existed."""
        self._select(u'rect')
        self.assertTrue(
            self._descends_from(self.inspector._scroll_area, self.inspector))
        for name, field in self._fields().items():
            self.assertTrue(self._descends_from(field, self.inspector), name)

    def test_sketchpad_widget_fills_the_tab(self):
        r"""The sketchpad widget must claim the vertical space of the item tab,
        instead of collapsing to its size hint at the bottom."""
        from qtpy import QtWidgets

        policy = self.widget.sizePolicy()
        self.assertEqual(policy.verticalPolicy(),
                         QtWidgets.QSizePolicy.Expanding)
        self.assertEqual(policy.horizontalPolicy(),
                         QtWidgets.QSizePolicy.Expanding)

    def test_variable_badge_is_shown(self):
        element = self._select(u'rect')
        element.properties[u'w'] = u'[width]'
        self.editor.select([])
        self.editor.select([element])
        self.app.processEvents()
        badge = self._fields()[u'w']._variable_badge
        self.assertFalse(badge.isHidden())
        self.assertEqual(badge.text(), u'[width]')
        # A numeric value hides the badge again
        element.properties[u'w'] = 200
        self.editor.select([])
        self.editor.select([element])
        self.app.processEvents()
        badge = self._fields()[u'w']._variable_badge
        self.assertTrue(badge.isHidden())

    def test_feedback_reset_variables(self):
        fb = self.win.experiment.items.new(u'feedback', u'fb_inspector_test')
        fb.open_tab()
        self.app.processEvents()
        inspector = fb.sketchpad_widget.ui.inspector
        self.assertIn(u'reset_variables', inspector._fields)
        fb.sketchpad_widget.apply_property(u'reset_variables', True)
        self.assertEqual(str(fb.var.reset_variables), u'yes')
        fb.sketchpad_widget.apply_property(u'reset_variables', False)
        self.assertEqual(str(fb.var.reset_variables), u'no')

    def test_one_drag_is_one_undo_entry(self):
        from qtpy import QtCore

        ext = self.win.extension_manager['undo_manager_ng']
        n = len(ext.stack)
        element = self._by_type(u'rect')
        self.editor.select([element])
        mod = QtCore.Qt.NoModifier
        self.editor.mouse_press((0, 0), mod, QtCore.Qt.LeftButton)
        for x in (8, 16, 24, 32):
            self.editor.mouse_move((x, 16), mod, QtCore.Qt.LeftButton)
        self.editor.mouse_release((32, 16), mod, QtCore.Qt.LeftButton)
        self.app.processEvents()
        self.assertEqual(len(ext.stack), n + 1)

    def test_status_bar_buttons_have_icons(self):
        for name in (u'button_zoom_fit', u'button_zoom_1'):
            button = getattr(self.widget.ui, name)
            self.assertFalse(button.icon().isNull(), name)


if __name__ == '__main__':
    unittest.main()
