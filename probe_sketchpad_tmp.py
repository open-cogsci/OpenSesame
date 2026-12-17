#!/usr/bin/env python
# -*- coding:utf-8 -*-
# Probe script for the remaining sketchpad issues. Temporary; remove after
# use.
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
    '\tdraw rect x=-100 y=-50 w=200 h=100 show_if="always"\n'
    '\tdraw textline x=0 y=200 text="Hello" show_if="always"\n'
)


def start():
    import libqtopensesame
    from pathlib import Path
    from libopensesame import misc
    from openexp import resources
    from qtpy.QtWidgets import QApplication

    misc.parse_environment_file()
    resources.add_resource_folder(
        Path(libqtopensesame.__file__).parent / 'resources')
    try:
        from qtpy import QtWebEngineWidgets
    except ImportError:
        pass
    try:
        from pyqt_code_editor.worker import manager as worker_manager
        worker_manager.start_worker_pool = lambda: None
    except ImportError:
        pass
    argv = ['opensesame', '--start-clean']
    app = QApplication(argv)
    from libqtopensesame.misc.config import cfg
    cfg.register('plugin_enabled_analytics', True)
    cfg.plugin_enabled_analytics = False
    from libqtopensesame.qtopensesame import QtOpenSesame
    from libqtopensesame.items.experiment import Experiment
    w = QtOpenSesame(app)
    w.resume_init()
    w.restore_window_state()
    w.show()
    app.processEvents()
    w.open_experiment(Experiment(w, 'experiment', SCRIPT), add_to_recent=False)
    app.processEvents()
    sp = w.experiment.items['sp']
    sp.open_tab()
    app.processEvents()
    return app, w, sp


APP, WIN, SP = start()


class probe(unittest.TestCase):

    def setUp(self):
        self.app, self.w, self.sp = APP, WIN, SP
        self.widget = self.sp.sketchpad_widget
        self.inspector = self.widget.ui.inspector
        self.editor = self.sp.canvas.editor
        self.editor.cancel()
        self.editor.set_tool(None)
        self.sp.from_string(
            u'set duration "0"\n' + SCRIPT.split(u'define sketchpad sp\n')[1])
        self.sp.draw()
        self.app.processEvents()
        self.editor.select([])
        self.app.processEvents()

    def _rect(self):
        return self.sp.elements[0]

    def _textline(self):
        return self.sp.elements[1]

    # --- Issue A: handle off the grid cannot be grabbed -------------------

    def test_handle_off_grid(self):
        from qtpy import QtCore
        e = self._rect()
        # Put the rect at an off-grid position (grid is 32)
        e.properties[u'x'], e.properties[u'y'] = -97, -51
        self.editor.select([e])
        self.app.processEvents()
        zoom = self.widget.ui.graphics_view.transform().m11()
        handles = self.editor.outline._handles
        print(u'\nISSUE-A zoom=%.3f grid=%d handle_size=%d tolerance=%.2f' % (
            zoom, self.sp.canvas.grid, cfg_size(),
            cfg_size() / zoom))
        print(u'ISSUE-A handles: %s' % (
            [(h, round(x, 1), round(y, 1)) for h, (x, y) in handles],))
        # Try to grab the bottom-right handle
        hx, hy = dict(
            (h, (x, y)) for h, (x, y) in handles)[
                __import__('libqtopensesame.widgets.sketchpad_editor',
                           fromlist=['x']).HANDLE_BOTTOM_RIGHT]
        mod = QtCore.Qt.NoModifier
        # Snap the press position exactly as mouse_press does
        grid = self.sp.canvas.grid
        from libqtopensesame.widgets.sketchpad_editor import snap
        sx, sy = snap(hx, grid), snap(hy, grid)
        print(u'ISSUE-A handle at (%.1f,%.1f); snapped press (%d,%d); '
              u'dist=%.1f' % (hx, hy, sx, sy, abs(sx - hx)))
        self.editor.mouse_press((hx, hy), mod, QtCore.Qt.LeftButton)
        self.app.processEvents()
        print(u'ISSUE-A after press on handle: _op=%r (resize expected)' %
              self.editor._op)
        self.editor.mouse_release((hx, hy), mod, QtCore.Qt.LeftButton)

    def test_handle_off_grid_body_click(self):
        from qtpy import QtCore
        e = self._rect()
        e.properties[u'x'], e.properties[u'y'] = -97, -51
        self.editor.select([e])
        self.app.processEvents()
        mod = QtCore.Qt.NoModifier
        # Click the body; this should move (EDIT_MOVE), not deselect
        self.editor.mouse_press((0, 0), mod, QtCore.Qt.LeftButton)
        self.app.processEvents()
        print(u'\nISSUE-A2 body click: _op=%r' % self.editor._op)
        self.editor.mouse_release((0, 0), mod, QtCore.Qt.LeftButton)

    # --- Issue B: italic / bold have no effect ----------------------------

    def test_font_bold_italic(self):
        e = self._textline()
        self.editor.select([e])
        self.app.processEvents()
        field = self.inspector._fields[u'font_family']
        print(u'\nISSUE-B field type: %s' % type(field).__name__)
        print(u'ISSUE-B props before: family=%r size=%r bold=%r italic=%r' % (
            e.properties.get(u'font_family'), e.properties.get(u'font_size'),
            e.properties.get(u'font_bold'), e.properties.get(u'font_italic')))
        print(u'ISSUE-B widget before: family=%r size=%r bold=%r italic=%r' % (
            field.family, field.size, field.bold, field.italic))
        # Toggle bold through the checkbox, as a user would
        field.ui.checkbox_bold.setChecked(not field.bold)
        field.ui.checkbox_bold.clicked.emit()
        self.app.processEvents()
        print(u'ISSUE-B after bold toggle: widget bold=%r ; prop bold=%r' % (
            field.bold, e.properties.get(u'font_bold')))
        print(u'ISSUE-B font_bold in fields? %s' % (
            u'font_bold' in self.inspector._fields))
        field.ui.checkbox_italic.setChecked(not field.italic)
        field.ui.checkbox_italic.clicked.emit()
        self.app.processEvents()
        print(u'ISSUE-B after italic toggle: widget italic=%r ; '
              u'prop italic=%r' % (
                  field.italic, e.properties.get(u'font_italic')))

    def test_font_family_change(self):
        e = self._textline()
        self.editor.select([e])
        self.app.processEvents()
        field = self.inspector._fields[u'font_family']
        before = e.properties.get(u'font_family')
        field.ui.combobox_family.setCurrentIndex(1)
        field.ui.combobox_family.activated.emit(1)
        self.app.processEvents()
        print(u'\nISSUE-B2 family: before=%r after widget=%r prop=%r' % (
            before, field.family, e.properties.get(u'font_family')))
        print(u'ISSUE-B2 same field object after change: %s' % (
            self.inspector._fields[u'font_family'] is field))

    # --- Issue C: font widget layout ---------------------------------------

    def test_font_layout(self):
        e = self._textline()
        self.editor.select([e])
        self.app.processEvents()
        field = self.inspector._fields[u'font_family']
        from qtpy import QtWidgets
        lay = field.layout()
        print(u'\nISSUE-C field %s size=%dx%d layout=%s' % (
            type(field).__name__, field.width(), field.height(),
            type(lay).__name__ if lay else None))
        print(u'ISSUE-C children: %s' % [
            (type(c).__name__, c.objectName(), c.width(), c.height())
            for c in field.findChildren(QtWidgets.QWidget)])
        grid = field.parentWidget().layout()
        print(u'ISSUE-C parent layout: %s ; field min/sizeHint=%s / %s' % (
            type(grid).__name__, field.minimumSize(), field.sizeHint()))


def cfg_size():
    from libqtopensesame.misc.config import cfg
    return cfg.sketchpad_handle_size


if __name__ == '__main__':
    unittest.main()
