#!/usr/bin/env python
# -*- coding:utf-8 -*-
# Probe: bold/italic toggles and off-grid handles. Temporary; remove.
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
    '\tdraw textline x=0 y=200 text="Hello" font_bold="yes" '
    'font_italic="yes" show_if="always"\n'
    '\tdraw textline x=0 y=300 text="Var" font_size="[sz]" show_if="always"\n'
    '\tdraw rect x=-100 y=-50 w=200 h=100 show_if="always"\n'
    '\tdraw rect x=-107 y=93 w=200 h=100 show_if="always"\n'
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
    app = QApplication(['opensesame', '--start-clean'])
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


def font_of(e):
    return (e.properties[u'font_family'], e.properties[u'font_size'],
            e.properties[u'font_bold'], e.properties[u'font_italic'])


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

    def test_font_widget_shows_element(self):
        e = self.sp.elements[0]
        self.editor.select([e])
        self.app.processEvents()
        field = self.inspector._fields[u'font_family']
        print(u'\nFONT widget after select: bold=%s italic=%s family=%s size=%s'
              % (field.bold, field.italic, field.family, field.size))
        self.assertTrue(field.bold)
        self.assertTrue(field.italic)
        self.assertEqual(font_of(e), (u'mono', 18, u'yes', u'yes'))
        # Toggle italic OFF via the widget's checkbox (user click)
        field.ui.checkbox_italic.setChecked(False)
        field.ui.checkbox_italic.clicked.emit()
        self.app.processEvents()
        print(u'FONT after italic off:   %s' % (font_of(e),))
        self.assertEqual(font_of(e), (u'mono', 18, u'yes', u'no'))
        # Toggle bold OFF
        field.ui.checkbox_bold.setChecked(False)
        field.ui.checkbox_bold.clicked.emit()
        self.app.processEvents()
        print(u'FONT after bold off:     %s' % (font_of(e),))
        self.assertEqual(font_of(e), (u'mono', 18, u'no', u'no'))
        # Change size
        field.ui.spinbox_size.setValue(24)
        field.ui.spinbox_size.editingFinished.emit()
        self.app.processEvents()
        print(u'FONT after size 24:      %s' % (font_of(e),))
        self.assertEqual(font_of(e), (u'mono', 24, u'no', u'no'))
        print(u'FONT script: %s' % e.to_string())

    def test_font_variable_size_not_overwritten(self):
        e = self.sp.elements[1]
        self.editor.select([e])
        self.app.processEvents()
        field = self.inspector._fields[u'font_family']
        print(u'\nFONTVAR tooltip: %r' % field.toolTip())
        field.ui.checkbox_bold.setChecked(True)
        field.ui.checkbox_bold.clicked.emit()
        self.app.processEvents()
        print(u'FONTVAR after bold on: %s' % (font_of(e),))
        self.assertEqual(e.properties[u'font_size'], u'[sz]')
        self.assertEqual(e.properties[u'font_bold'], u'yes')

    def test_font_tool_mode(self):
        from libqtopensesame import sketchpad_elements
        self.editor.set_tool(sketchpad_elements.textline)
        self.app.processEvents()
        field = self.inspector._fields[u'font_family']
        print(u'\nFONTTOOL widget: bold=%s italic=%s family=%s size=%s' % (
            field.bold, field.italic, field.family, field.size))
        field.ui.checkbox_italic.setChecked(True)
        field.ui.checkbox_italic.clicked.emit()
        self.app.processEvents()
        print(u'FONTTOOL defaults: bold=%r italic=%r' % (
            self.widget._tool_defaults.get(u'font_bold'),
            self.widget._tool_defaults.get(u'font_italic')))
        # Draw a textline with the tool: must pick up italic
        from qtpy import QtCore
        self.editor.mouse_press((300, -300), QtCore.Qt.NoModifier,
                                QtCore.Qt.LeftButton)
        self.editor.mouse_release((300, -300), QtCore.Qt.NoModifier,
                                  QtCore.Qt.LeftButton)
        self.app.processEvents()
        e = self.sp.elements[-1]
        print(u'FONTTOOL drawn: %s' % (font_of(e),))
        self.assertEqual(e.properties[u'font_italic'], u'yes')
        self.editor._text_editor.stop(commit=False)
        self.editor.set_tool(None)

    def test_general_properties_no_emit_on_init(self):
        gp = self.w.ui.widget_general_properties \
            if hasattr(self.w.ui, u'widget_general_properties') else None
        from libqtopensesame.widgets.font_widget import FontWidget
        emitted = []
        fw = FontWidget(self.w)
        fw.font_changed.connect(lambda *a: emitted.append(a))
        fw.initialize(self.sp.experiment)
        fw.set_font(family=u'serif', size=20, italic=True, bold=True)
        print(u'\nGP emits on initialize/set_font: %d' % len(emitted))
        self.assertEqual(len(emitted), 0)
        fw.ui.checkbox_bold.setChecked(False)
        fw.ui.checkbox_bold.clicked.emit()
        print(u'GP emits after user click: %d -> %s' % (len(emitted), emitted))
        self.assertEqual(len(emitted), 1)

    def test_offgrid_handle(self):
        from qtpy import QtCore
        on = self.sp.elements[2]   # edge at 100 (4 px off the grid)
        off = self.sp.elements[3]  # edge at 93
        print(u'\nHANDLE grid=%s zoom=%s' % (
            self.sp.canvas.grid, self.editor.outline._zoom()))
        for label, e, hx, hy in ((u'edge@100', on, 100, 50),
                                 (u'edge@93', off, 93, 193)):
            self.editor.select([e])
            self.app.processEvents()
            mod = QtCore.Qt.NoModifier
            self.editor.mouse_press((hx, hy), mod, QtCore.Qt.LeftButton)
            op = self.editor._op
            self.editor.mouse_move((hx + 10, hy + 10), mod, QtCore.Qt.LeftButton)
            self.editor.mouse_release((hx + 10, hy + 10), mod,
                                      QtCore.Qt.LeftButton)
            self.app.processEvents()
            print(u'HANDLE %s: _op=%s w=%s h=%s' % (
                label, op, e.properties[u'w'], e.properties[u'h']))
            self.assertEqual(op, u'resize')
        # Snapping of the dragged edge must still work: use a fresh rect
        self.sp.from_string(
            u'set duration "0"\n' +
            u'draw rect x=-100 y=-50 w=200 h=100 show_if="always"\n')
        self.sp.draw()
        self.app.processEvents()
        on = self.sp.elements[0]
        self.editor.select([on])
        mod = QtCore.Qt.NoModifier
        self.editor.mouse_press((100, 50), mod, QtCore.Qt.LeftButton)
        print(u'HANDLE snap: _op=%s grab=%s op_props=%s' % (
            self.editor._op, self.editor._grab_pos,
            (self.editor._op_props[u'x'], self.editor._op_props[u'w'])))
        self.editor.mouse_move((140, 70), mod, QtCore.Qt.LeftButton)
        print(u'HANDLE snap: during move w=%s h=%s' % (
            on.properties[u'w'], on.properties[u'h']))
        self.editor.mouse_release((140, 70), mod, QtCore.Qt.LeftButton)
        self.app.processEvents()
        print(u'HANDLE snapped edge: right=%s bottom=%s' % (
            on.properties[u'x'] + on.properties[u'w'],
            on.properties[u'y'] + on.properties[u'h']))
        self.assertEqual((on.properties[u'x'] + on.properties[u'w']) % 32, 0)


if __name__ == '__main__':
    unittest.main()
