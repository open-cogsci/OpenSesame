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

# These settings must be configured before qtpy imports Qt, and therefore
# cannot be done inside the test methods.
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX', '1')
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu')

SCRIPT = (
    '---\nAPI: 3.0\n---\n'
    'set width 1024\nset height 768\n'
    'set foreground white\nset background black\n'
    'define sequence experiment\n\trun sp "True"\n'
    'define sketchpad sp\n\tset duration "0"\n'
    '\tdraw fixdot x=0 y=0 show_if="always"\n'
    '\tdraw circle x=200 y=0 r=50 show_if="always"\n'
    '\tdraw line x1=-400 y1=-200 x2=-300 y2=-100 show_if="always"\n'
    '\tdraw rect x=-100 y=-50 w=200 h=100 show_if="always"\n'
    '\tdraw textline x=0 y=200 text="Hello" show_if="always"\n'
)


class check_sketchpad_geometry(unittest.TestCase):
    """Tests for the pure geometry functions of the sketchpad editor. These
    require no Qt application."""

    def _module(self):
        from libqtopensesame.widgets import sketchpad_editor

        return sketchpad_editor

    def test_snap(self):
        m = self._module()
        self.assertEqual(m.snap(101, 32), 96)
        self.assertEqual(m.snap(0, 32), 0)
        # A grid of 1 or less disables snapping
        self.assertEqual(m.snap(101, 1), 101)
        self.assertEqual(m.snap(101, 0), 101)
        self.assertEqual(m.snap(101, None), 101)

    def test_resize_box_right(self):
        m = self._module()
        props = {u'x': 0, u'y': 0, u'w': 100, u'h': 50}
        new = m.resize_box(props, m.HANDLE_RIGHT, 20, 10)
        self.assertEqual((new[u'x'], new[u'y'], new[u'w'], new[u'h']),
                         (0, 0, 120, 50))
        # The original dict is not modified
        self.assertEqual(props[u'w'], 100)

    def test_resize_box_left_keeps_right_edge(self):
        m = self._module()
        props = {u'x': 0, u'y': 0, u'w': 100, u'h': 50}
        new = m.resize_box(props, m.HANDLE_LEFT, 20, 0)
        self.assertEqual((new[u'x'], new[u'w']), (20, 80))

    def test_resize_box_enforces_minimum(self):
        m = self._module()
        props = {u'x': 0, u'y': 0, u'w': 100, u'h': 50}
        # Dragging the right edge far to the left clamps at the minimum size
        new = m.resize_box(props, m.HANDLE_RIGHT, -200, 0)
        self.assertEqual(new[u'w'], m.MIN_SIZE)
        # Dragging the left edge far to the right moves the left edge back to
        # the minimum size
        new = m.resize_box(props, m.HANDLE_LEFT, 200, 0)
        self.assertEqual((new[u'x'], new[u'w']), (99, m.MIN_SIZE))

    def test_resize_box_corner(self):
        m = self._module()
        props = {u'x': 0, u'y': 0, u'w': 100, u'h': 50}
        new = m.resize_box(props, m.HANDLE_BOTTOM_RIGHT, 10, 10)
        self.assertEqual((new[u'w'], new[u'h']), (110, 60))
        new = m.resize_box(props, m.HANDLE_TOP_LEFT, 10, 10)
        self.assertEqual((new[u'x'], new[u'y'], new[u'w'], new[u'h']),
                         (10, 10, 90, 40))

    def test_radius_from_pos(self):
        m = self._module()
        self.assertEqual(m.radius_from_pos({u'x': 0, u'y': 0}, (3, 4)), 5)
        self.assertEqual(
            m.radius_from_pos({u'x': 0, u'y': 0}, (0, 0)), m.MIN_SIZE)

    def test_scale_from_handle(self):
        from qtpy import QtCore
        m = self._module()
        rect = QtCore.QRectF(0, 0, 100, 100)
        # Dragging the right edge to double the width doubles the scale
        self.assertAlmostEqual(
            m.scale_from_handle(1., rect, m.HANDLE_RIGHT, (200, 50)), 2.)
        self.assertAlmostEqual(
            m.scale_from_handle(2., rect, m.HANDLE_RIGHT, (50, 50)), 1.)
        # Dragging past the fixed edge does not invert the image
        self.assertEqual(
            m.scale_from_handle(1., rect, m.HANDLE_RIGHT, (-10, 50)), 1.)

    def test_rotation_from_pos(self):
        m = self._module()
        center = (0, 0)
        self.assertEqual(m.rotation_from_pos(center, (0, -10)), 0)
        self.assertEqual(m.rotation_from_pos(center, (10, 0)), 90)
        self.assertEqual(m.rotation_from_pos(center, (0, 10)), 180)
        self.assertEqual(m.rotation_from_pos(center, (-10, 0)), 270)

    def test_handle_pos(self):
        from qtpy import QtCore
        m = self._module()
        rect = QtCore.QRectF(10, 20, 100, 50)
        self.assertEqual(m.handle_pos(rect, m.HANDLE_TOP_LEFT), (10, 20))
        self.assertEqual(m.handle_pos(rect, m.HANDLE_TOP_RIGHT), (110, 20))
        self.assertEqual(m.handle_pos(rect, m.HANDLE_BOTTOM_LEFT), (10, 70))
        self.assertEqual(m.handle_pos(rect, m.HANDLE_BOTTOM_RIGHT),
                         (110, 70))
        self.assertEqual(m.handle_pos(rect, m.HANDLE_TOP), (60, 20))
        self.assertEqual(m.handle_pos(rect, m.HANDLE_LEFT), (10, 45))


class _SketchpadGuiTestCase(unittest.TestCase):
    """Base class that boots a minimal OpenSesame GUI with a sketchpad. The
    bootstrapping is shared by the test classes below."""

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
        # The code editor's worker pool spawns multiprocessing children,
        # which are not needed by these tests and can keep the test process
        # alive at exit. The pool is disabled.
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
        cls.canvas = cls.sp.canvas
        cls.editor = cls.canvas.editor
        cls.view = cls.sp.sketchpad_widget.ui.graphics_view

    @classmethod
    def tearDownClass(cls):
        cls.win.save_state = lambda *args, **kwds: None
        cls.win.save_unsaved_changes = lambda: True
        cls.win.close()
        cls.app.processEvents()
        sys.argv = cls._old_argv

    def setUp(self):
        # Re-parse the sketchpad script, so that every test starts from the
        # same set of elements, irrespective of what earlier tests did.
        self.editor.cancel()
        self.editor.set_tool(None)
        self.sp.from_string(
            u'set duration "0"\n' + SCRIPT.split(u'define sketchpad sp\n')[1])
        self.assertEqual(len(self.sp.elements), 5)
        self.sp.draw()
        self.app.processEvents()

    def _by_type(self, _type):
        for element in self.sp.elements:
            if element._type == _type:
                return element
        return None


class check_sketchpad_editor(_SketchpadGuiTestCase):
    """End-to-end tests for the sketchpad editor: selection, moving,
    resizing, drawing, marquee selection, the clipboard, and keyboard
    interaction."""

    def _click(self, x, y, button=None, modifiers=None):
        from qtpy import QtCore, QtTest

        button = QtCore.Qt.LeftButton if button is None else button
        modifiers = QtCore.Qt.NoModifier if modifiers is None else modifiers
        pos = self.view.mapFromScene(QtCore.QPointF(x, y))
        QtTest.QTest.mousePress(self.view.viewport(), button, modifiers, pos)
        self.app.processEvents()
        QtTest.QTest.mouseRelease(self.view.viewport(), button, modifiers, pos)
        self.app.processEvents()

    def _drag(self, x1, y1, x2, y2, modifiers=None):
        from qtpy import QtCore, QtTest

        modifiers = QtCore.Qt.NoModifier if modifiers is None else modifiers
        pos1 = self.view.mapFromScene(QtCore.QPointF(x1, y1))
        pos2 = self.view.mapFromScene(QtCore.QPointF(x2, y2))
        # QTest.mouseMove() does not carry keyboard modifiers into the
        # resulting move event. The modifier is therefore pressed as a real
        # key for the duration of the drag, which is what happens when a user
        # holds Alt while dragging.
        alt = bool(modifiers & QtCore.Qt.AltModifier)
        shift = bool(modifiers & QtCore.Qt.ShiftModifier)
        if alt:
            QtTest.QTest.keyPress(self.view.viewport(), QtCore.Qt.Key_Alt)
        if shift:
            QtTest.QTest.keyPress(self.view.viewport(), QtCore.Qt.Key_Shift)
        try:
            QtTest.QTest.mousePress(self.view.viewport(), QtCore.Qt.LeftButton,
                                    modifiers, pos1)
            self.app.processEvents()
            QtTest.QTest.mouseMove(self.view.viewport(), pos2, 10)
            self.app.processEvents()
            QtTest.QTest.mouseRelease(self.view.viewport(),
                                      QtCore.Qt.LeftButton, modifiers, pos2)
            self.app.processEvents()
        finally:
            if alt:
                QtTest.QTest.keyRelease(self.view.viewport(), QtCore.Qt.Key_Alt)
            if shift:
                QtTest.QTest.keyRelease(self.view.viewport(),
                                        QtCore.Qt.Key_Shift)
            self.app.processEvents()

    def test_click_selects_element(self):
        self._click(0, 0)  # inside the rect
        self.assertEqual([e._type for e in self.editor.selection], [u'rect'])
        self._click(200, 0)  # the circle
        self.assertEqual([e._type for e in self.editor.selection],
                         [u'circle'])

    def test_shift_click_extends_selection(self):
        from qtpy import QtCore

        self._click(0, 0)
        self._click(200, 0, modifiers=QtCore.Qt.ShiftModifier)
        self.assertEqual(sorted(e._type for e in self.editor.selection),
                         [u'circle', u'rect'])

    def test_click_on_empty_canvas_deselects(self):
        self._click(0, 0)
        self._click(-450, 350)
        self.assertEqual(self.editor.selection, [])

    def test_drag_moves_element(self):
        element = self._by_type(u'rect')
        self._click(0, 0)
        # Alt disables snapping, so the element moves by the exact delta
        self._drag_api(0, 0, 64, 32, alt=True)
        self.assertEqual((element.properties[u'x'], element.properties[u'y']),
                         (-36, -18))

    def _alt(self):
        from qtpy import QtCore

        return QtCore.Qt.AltModifier

    def _drag_api(self, x1, y1, x2, y2, alt=False):
        """Drags through the editor API with explicit modifiers. The offscreen
        Qt platform does not propagate keyboard modifiers to synthesized move
        events, so Alt-bypass is tested directly rather than through QTest."""
        from qtpy import QtCore

        mod = QtCore.Qt.AltModifier if alt else QtCore.Qt.NoModifier
        self.editor.mouse_press((x1, y1), mod, QtCore.Qt.LeftButton)
        self.editor.mouse_move((x2, y2), mod, QtCore.Qt.LeftButton)
        self.editor.mouse_release((x2, y2), mod, QtCore.Qt.LeftButton)
        self.app.processEvents()

    def test_resize_handle(self):
        element = self._by_type(u'rect')
        self._click(0, 0)
        # Alt disables snapping, so the exact delta is applied
        self._drag_api(100, 50, 140, 70, alt=True)  # bottom-right
        self.assertEqual((element.properties[u'w'], element.properties[u'h']),
                         (240, 120))
        self.assertEqual((element.properties[u'x'], element.properties[u'y']),
                         (-100, -50))

    def test_resize_handle_snaps_edge_to_grid(self):
        element = self._by_type(u'rect')
        self._click(0, 0)
        self._drag(96, 32, 128, 64)  # bottom-right, snapped press & release
        # The right and bottom edges land on the grid
        self.assertEqual(
            (element.properties[u'x'] + element.properties[u'w']) % 32, 0)
        self.assertEqual(
            (element.properties[u'y'] + element.properties[u'h']) % 32, 0)
        # The top-left corner stays fixed during a bottom-right resize
        self.assertEqual((element.properties[u'x'], element.properties[u'y']),
                         (-100, -50))

    def test_resize_left_handle_keeps_right_edge(self):
        element = self._by_type(u'rect')
        self._click(0, 0)
        self._drag_api(-100, 0, -60, 0, alt=True)  # left handle
        self.assertEqual((element.properties[u'x'], element.properties[u'w']),
                         (-60, 160))

    def test_circle_radius_handle(self):
        element = self._by_type(u'circle')
        self._click(200, 0)
        self._drag_api(250, 0, 280, 0, alt=True)  # radius handle
        self.assertEqual(element.properties[u'r'], 80)

    def test_line_endpoint_handle(self):
        element = self._by_type(u'line')
        # Handles are only shown for a single selected element
        self.editor.select([element])
        # Endpoint 2 sits at (-300, -100); dragging it resizes the line
        self._drag_api(-300, -100, -200, -50, alt=True)
        self.assertEqual((element.properties[u'x2'],
                          element.properties[u'y2']), (-200, -50))
        self.assertEqual((element.properties[u'x1'],
                          element.properties[u'y1']), (-400, -200))

    def test_line_body_moves_line(self):
        element = self._by_type(u'line')
        # The midpoint of the line has no handle, so pressing it moves the
        # entire line instead of resizing it.
        self._drag_api(-350, -150, -300, -100, alt=True)
        self.assertEqual((element.properties[u'x1'],
                          element.properties[u'y1']), (-350, -150))
        self.assertEqual((element.properties[u'x2'],
                          element.properties[u'y2']), (-250, -50))

    def test_draw_rect_tool(self):
        from libqtopensesame import sketchpad_elements

        n = len(self.sp.elements)
        self.editor.set_tool(sketchpad_elements.rect)
        self._drag_api(300, 300, 400, 360, alt=True)
        self.assertEqual(len(self.sp.elements), n + 1)
        element = self.sp.elements[-1]
        self.assertEqual(element._type, u'rect')
        self.assertEqual((element.properties[u'x'], element.properties[u'y'],
                          element.properties[u'w'], element.properties[u'h']),
                         (300, 300, 100, 60))

    def test_draw_fixdot_tool(self):
        from libqtopensesame import sketchpad_elements

        n = len(self.sp.elements)
        self.editor.set_tool(sketchpad_elements.fixdot)
        self._click(300, -300)
        self.assertEqual(len(self.sp.elements), n + 1)
        # The click position is snapped to the grid (32 px)
        self.assertEqual(self.sp.elements[-1].properties[u'x'], 288)

    def test_escape_returns_to_pointer_tool(self):
        from qtpy import QtCore, QtTest
        from libqtopensesame import sketchpad_elements

        self.editor.set_tool(sketchpad_elements.rect)
        self.view.setFocus()
        QtTest.QTest.keyClick(self.view, QtCore.Qt.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.editor.tool)

    def test_marquee_selects_intersecting_elements(self):
        self._drag(-150, -100, 250, 50)
        # The rect (−100,−50 to 100,50), the fixdot (0,0) and the circle
        # (150 to 250) intersect the marquee; the textline (0,200) does not.
        self.assertEqual(sorted(e._type for e in self.editor.selection),
                         [u'circle', u'fixdot', u'rect'])

    def test_delete_key_removes_selection(self):
        from qtpy import QtCore, QtTest

        n = len(self.sp.elements)
        self._click(0, 0)
        self.view.setFocus()
        QtTest.QTest.keyClick(self.view, QtCore.Qt.Key_Delete)
        self.app.processEvents()
        self.assertEqual(len(self.sp.elements), n - 1)
        self.assertEqual(self.editor.selection, [])

    def test_arrow_keys_nudge(self):
        from qtpy import QtCore, QtTest

        element = self._by_type(u'rect')
        self._click(0, 0)
        self.view.setFocus()
        QtTest.QTest.keyClick(self.view, QtCore.Qt.Key_Right)
        self.assertEqual(element.properties[u'x'], -99)
        QtTest.QTest.keyClick(self.view, QtCore.Qt.Key_Right,
                              QtCore.Qt.ShiftModifier)
        self.assertEqual(element.properties[u'x'], -89)

    def test_duplicate(self):
        n = len(self.sp.elements)
        element = self._by_type(u'rect')
        self.editor.select([element])
        self.editor.duplicate()
        self.assertEqual(len(self.sp.elements), n + 1)
        copy = self.editor.selection[0]
        self.assertIsNot(copy, element)
        self.assertEqual(copy.properties[u'x'], element.properties[u'x'] + 16)

    def test_copy_paste(self):
        n = len(self.sp.elements)
        element = self._by_type(u'circle')
        self.editor.select([element])
        self.editor.copy()
        self.editor.select([])
        self.editor.paste()
        self.assertEqual(len(self.sp.elements), n + 1)
        self.assertEqual(self.editor.selection[0]._type, u'circle')

    def test_z_order(self):
        element = self._by_type(u'rect')
        self.editor.select([element])
        z = element.properties[u'z_index']
        self.editor.raise_to_front()
        self.assertLess(element.properties[u'z_index'], z)
        self.editor.lower_to_bottom()
        self.assertGreater(element.properties[u'z_index'], z)

    def test_variable_defined_position_is_not_moved(self):
        element = self._by_type(u'rect')
        element.properties[u'x'] = u'[my_var]'
        self.editor.select([element])
        self._drag_api(0, 0, 64, 32, alt=True)
        self.assertEqual(element.properties[u'x'], u'[my_var]')
        self.assertEqual(element.properties[u'y'], -18)


class check_sketchpad_text_editor(_SketchpadGuiTestCase):
    """Tests for the in-place text editor: it sizes itself to the text, keeps
    centered text centered, commits and cancels, and hides the element while
    it is being edited."""

    def _start(self, element):
        te = self.editor._text_editor
        te.start(element)
        self.app.processEvents()
        return te

    def _type(self, te, text):
        te.textCursor().insertText(text)
        self.app.processEvents()

    def test_editor_sizes_to_text(self):
        element = self._by_type(u'textline')
        te = self._start(element)
        width = te.width()
        # The editor is wide enough to show the text, but does not wrap it:
        # the text fits on a single line.
        self.assertEqual(te.document().lineCount(), 1)
        self._type(te, ' and a lot more text')
        # The editor grows horizontally with the text, not vertically
        self.assertGreater(te.width(), width)
        self.assertEqual(te.document().lineCount(), 1)

    def test_centered_text_stays_centered(self):
        from qtpy import QtCore

        element = self._by_type(u'textline')
        self.assertEqual(str(element.properties[u'center']), '1')
        te = self._start(element)
        anchor = self.view.mapFromScene(
            QtCore.QPointF(element.properties[u'x'], element.properties[u'y']))
        # The editor is centered on the element position, and remains so
        # while the text grows.
        self.assertLessEqual(abs(te.geometry().center().x() - anchor.x()), 1)
        self._type(te, ' and a lot more text')
        self.assertLessEqual(abs(te.geometry().center().x() - anchor.x()), 1)

    def test_left_aligned_text_keeps_left_edge(self):
        from qtpy import QtCore

        element = self._by_type(u'textline')
        element.properties[u'center'] = 0
        self.sp.draw()
        self.app.processEvents()
        te = self._start(element)
        anchor = self.view.mapFromScene(
            QtCore.QPointF(element.properties[u'x'], element.properties[u'y']))
        # For left-aligned text, the left edge of the editor stays at the
        # element position while the text grows.
        self.assertLessEqual(abs(te.geometry().left() - anchor.x()), 3)
        self._type(te, ' and a lot more text')
        self.assertLessEqual(abs(te.geometry().left() - anchor.x()), 3)

    def test_commit_and_cancel(self):
        element = self._by_type(u'textline')
        original = element.properties[u'text']
        # Cancelling restores the original text
        te = self._start(element)
        te.selectAll()
        self._type(te, 'Changed')
        te.stop(commit=False)
        self.app.processEvents()
        self.assertEqual(element.properties[u'text'], original)
        # Committing writes the text to the element, with newlines encoded
        # as <br /> (the script representation)
        te = self._start(element)
        te.selectAll()
        self._type(te, 'Two\nlines')
        te.stop(commit=True)
        self.app.processEvents()
        self.assertEqual(element.properties[u'text'], 'Two<br />lines')
        # The committed text is shown again in the editor on a next edit
        te = self._start(element)
        self.assertEqual(te.toPlainText(), 'Two\nlines')
        te.stop(commit=False)

    def test_element_hidden_while_editing(self):
        element = self._by_type(u'textline')
        item = element.graphics_item
        self.assertTrue(item.isVisible())
        te = self._start(element)
        self.assertFalse(item.isVisible())
        # The element stays hidden across a redraw, which recreates its
        # graphics item
        self.sp.draw()
        self.app.processEvents()
        self.assertFalse(element.graphics_item.isVisible())
        # ... and is shown again when editing stops
        te.stop(commit=False)
        self.app.processEvents()
        self.assertTrue(element.graphics_item.isVisible())

    def test_colors_follow_text_color(self):
        element = self._by_type(u'textline')
        te = self._start(element)
        # The text is white on a black sketchpad, so the editor uses white
        # text on a dark translucent background.
        self.assertIn('color: rgba(255, 255, 255, 255)', te.styleSheet())
        self.assertIn('background-color: rgba(0, 0, 0, 160)',
                      te.styleSheet())
        te.stop(commit=False)
        # ... and the inverse for dark text
        element.properties[u'color'] = 'black'
        self.sp.draw()
        self.app.processEvents()
        te = self._start(element)
        self.assertIn('color: rgba(0, 0, 0, 255)', te.styleSheet())
        self.assertIn('background-color: rgba(255, 255, 255, 160)',
                      te.styleSheet())
        te.stop(commit=False)


if __name__ == '__main__':
    unittest.main()
