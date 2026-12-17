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
from qtpy import QtCore, QtGui, QtWidgets
from libqtopensesame import sketchpad_elements
from libqtopensesame.widgets.sketchpad_element_button import \
    SketchpadElementButton
from libqtopensesame.widgets.base_widget import BaseWidget


class SketchpadWidget(BaseWidget):
    """The sketchpad controls: a tool bar, the canvas, a status bar, and a
    context-sensitive inspector.

    The inspector shows the properties of the selection, the defaults of the
    active drawing tool, or — when neither applies — the settings of the
    sketchpad item itself (duration, and for feedback items the reset-
    variables option). Item-level settings are visually separated from
    element properties, so that they are not mistaken for element settings.

    Parameters
    ----------
    sketchpad : sketchpad
        A sketchpad object.
    """

    def __init__(self, sketchpad):
        super().__init__(sketchpad.main_window, ui='widgets.sketchpad')
        self.sketchpad = sketchpad
        self.initialized = False
        self.margin = 50
        self.canvas = self.sketchpad.canvas
        self.editor = self.canvas.editor
        self.arrow_cursor = QtGui.QCursor(
            self.theme.qpixmap('os-pointer', size=32), 8, 4)
        # The tool defaults are the source of truth for the settings that are
        # applied to newly drawn elements. The current_* properties read from
        # this dictionary, so that element mouse_press() handlers work
        # regardless of how the inspector displays the defaults.
        self._tool_defaults = {}
        # The sketchpad widget is added to a QVBoxLayout that also contains the
        # item header, and that is created without a trailing stretch (see
        # Feedpad.init_edit_widget). The widget therefore has to claim the
        # available space itself; otherwise it collapses to its size hint and
        # ends up as a small strip at the bottom of the tab.
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                           QtWidgets.QSizePolicy.Expanding)
        self.ui.graphics_view.setScene(self.canvas)
        self.ui.graphics_view.setMouseTracking(True)
        self.ui.graphics_view.viewport().setMouseTracking(True)
        # The inspector is instantiated by uic and attached here, because uic
        # cannot pass the sketchpad widget to the constructor.
        self.ui.inspector.attach(self)
        # The inspector sizes itself to its content (see
        # SketchpadInspector.fit_to_content), with a Maximum size policy for
        # the height. A Maximum-policy item is vertically centered by the
        # layout unless it is explicitly aligned, so it is top-aligned here.
        self.ui.horizontal_layout.setAlignment(self.ui.inspector,
                                               QtCore.Qt.AlignTop)
        self.ui.button_pointer.clicked.connect(self.select_pointer_tool)
        self.editor.selection_changed.connect(self.refresh_inspector)
        # Geometry changes (drags, resizes, nudges) only change values, not the
        # shape of the form, so the fields are updated in place.
        self.editor.geometry_changed.connect(self.ui.inspector.refresh)
        self.editor.status_changed.connect(self.set_cursor_pos)
        self.editor.tool_changed.connect(self._on_tool_changed)
        self.ui.spinbox_zoom.valueChanged.connect(self.zoom)
        self.ui.inspector.property_changed.connect(self.apply_property)
        self.ui.checkbox_grid.toggled.connect(self.apply_grid)
        self.ui.spinbox_grid.valueChanged.connect(self.apply_grid)
        self.ui.button_zoom_fit.clicked.connect(self.zoom_fit)
        self.ui.button_zoom_1.clicked.connect(self.zoom_1)
        self.build_toolbar()
        self.set_size()
        self.init_settings()
        self.select_pointer_tool()

    @property
    def elements(self):
        return self.sketchpad.elements

    # --- Grid and zoom ------------------------------------------------------

    def apply_grid(self):
        if not self.ui.checkbox_grid.isChecked():
            self.canvas.grid = 1
        else:
            self.canvas.grid = self.ui.spinbox_grid.value()
        self.draw(refresh=True)

    def zoom_fit(self):
        r"""Sets the best-fitting zoom level."""
        w = self.sketchpad.var.width
        h = self.sketchpad.var.height
        l = -w/2
        t = -h/2
        self.ui.graphics_view.fitInView(l, t, w, h,
                                        mode=QtCore.Qt.KeepAspectRatio)
        zoom = self.ui.graphics_view.transform().m11()
        self.ui.spinbox_zoom.setValue(zoom)

    def zoom_1(self):
        r"""Sets the zoom level to 1 (no zoom)."""
        self.zoom(1)
        self.ui.spinbox_zoom.setValue(1)

    def zoom(self, value):
        r"""Sets the canvas zoom level.

        Parameters
        ----------
        value : float
            The zoom level, where 1 is normal zoom.
        """
        t = QtGui.QTransform()
        t.scale(value, value)
        self.ui.graphics_view.setTransform(t, combine=False)

    def zoom_diff(self, diff, adjust=.0005):
        r"""Changes the zoom level by a given proportion. This function is used
        mostly for zoom-by-scroll.

        Parameters
        ----------
        diff : float
            The zoom difference.
        adjust : float, optional
            A value that is multiplied with `diff` to get a sensible zoom
            speed.
        """
        zoom = self.ui.spinbox_zoom.value() + .0005 * diff
        self.ui.spinbox_zoom.setValue(zoom)

    # --- Inspector ----------------------------------------------------------

    def refresh_inspector(self):
        r"""Shows the inspector for the current context: the selection if there
        is one, otherwise the defaults of the active tool, and otherwise the
        settings of the sketchpad item itself.

        The inspector is not in a splitter, so after the content has been
        rebuilt, it is resized to fit that content.
        """
        selection = self.editor.selection
        if selection:
            self.ui.inspector.show_selection(selection)
        elif self.editor.tool is not None:
            self.ui.inspector.show_tool(self.editor.tool)
        else:
            self.ui.inspector.show_item_settings()
        self.ui.inspector.fit_to_content()

    def _on_tool_changed(self, tool):
        r"""Refreshes the inspector and picks up the tool defaults when the
        active tool changes."""
        self.refresh_inspector()

    def _load_tool_defaults(self, tool):
        r"""Fills the tool defaults from the experiment variables and the
        current values of the properties that the tool applies."""
        var = self.sketchpad.var
        self._tool_defaults = {
            u'color': var.get(u'foreground', _eval=False),
            u'penwidth': 1,
            u'fill': 0,
            u'center': 1,
            u'scale': 1.,
            u'rotation': 0,
            u'arrow_head_width': 30,
            u'arrow_body_width': .5,
            u'arrow_body_length': .8,
            u'show_if': u'always',
            u'html': u'yes',
            u'font_family': var.get(u'font_family', _eval=False),
            u'font_size': var.get(u'font_size', _eval=False),
            u'font_bold': var.get(u'font_bold', _eval=False),
            u'font_italic': var.get(u'font_italic', _eval=False),
        }

    # --- Property application ----------------------------------------------

    def apply_property(self, name, value, update_default=True):
        r"""Applies a property change to the selection.

        Parameters
        ----------
        name : str
            The property name.
        value
            The new value.
        update_default : bool
            Whether to update the tool default for this property.
        """
        if update_default:
            self._tool_defaults[name] = value
        if name in (u'duration', u'reset_variables'):
            # Item-level settings belong to the sketchpad item itself, not to
            # an element or a tool default.
            if isinstance(value, bool):
                # The script uses yes/ no, not True/ False.
                value = u'yes' if value else u'no'
            self.sketchpad.var.set(name, str(value))
            self.sketchpad.apply_edit_changes()
            return
        selection = self.editor.selection
        if selection:
            for element in selection:
                self._set_element_property(element, name, value)
            self.draw()
            # The form is not rebuilt here: a property change does not alter
            # which properties are shown, and rebuilding would destroy the
            # field that the user is typing in (text, color, condition), so
            # that typing becomes impossible. Only the field values are
            # updated, which also keeps variably-defined values in sync.
            self.ui.inspector.refresh()

    def _set_element_property(self, element, name, value):
        r"""Sets a property on an element, casting it to the type that the
        element script expects."""
        if name == u'font_family':
            element.set_property(name, str(value))
            return
        if name in (u'html', u'center', u'fill'):
            element.set_property(name, bool(value),
                                 yes_no=(name == u'html'))
            return
        if name == u'font_bold' or name == u'font_italic':
            element.set_property(name, bool(value), yes_no=True)
            return
        if name == u'font_size':
            element.set_property(name, int(value))
            return
        element.set_property(name, value)

    # --- Compatibility with the old settings API ---------------------------

    def initialize(self):
        r"""Initializes the sketchpad widget."""
        if self.initialized:
            return
        self.initialized = True

    def init_settings(self):
        r"""Fills the controls with the correct starting values."""
        self._load_tool_defaults(self.editor.tool or sketchpad_elements.textline)

    def build_toolbar(self):
        r"""Builds the element-tool toolbar."""
        self.element_buttons = [self.ui.button_pointer]
        layout = self.ui.layout_tools
        # A separator between the pointer tool and the drawing tools
        layout.insertWidget(1, _vline())
        for element in sketchpad_elements.elements[::-1]:
            b = SketchpadElementButton(self, element)
            layout.insertWidget(layout.count() - 1, b)
            self.element_buttons.append(b)

    def select_pointer_tool(self):
        r"""Selects the pointer tool."""
        self.unselect_all_tools()
        self.ui.button_pointer.setChecked(True)
        self.editor.set_tool(None)
        self.refresh_inspector()
        self.ui.graphics_view.setCursor(self.arrow_cursor)

    def select_element_tool(self, element):
        r"""Selects an element tool."""
        self.editor.set_tool(element)
        cursor = element.cursor()
        if isinstance(cursor, tuple):
            pixmap, hotx, hoty = cursor
            cursor = QtGui.QCursor(
                self.theme.qpixmap(pixmap, size=32), hotx, hoty)
        self.ui.graphics_view.setCursor(cursor)

    def unselect_all_tools(self):
        r"""Unselects all tools."""
        self.editor.set_tool(None)
        for b in self.element_buttons:
            b.setChecked(False)

    def sizeHint(self):
        r"""Provides a size hint for the widget, so that it can become small.

        Returns
        -------
        QSize
            A size hint.
        """
        return QtCore.QSize(0, 0)

    def set_size(self):
        r"""Sets the size of the QGraphicsView to the experiment resolution."""
        w = self.sketchpad.var.width
        h = self.sketchpad.var.height
        self.ui.graphics_view.setSceneRect(-self.margin-w/2, -self.margin-h/2,
                                           w+2*self.margin, h+2*self.margin)

    def draw(self, refresh=False):
        r"""Clears and redraws the sketchpad canvas.

        Parameters
        ----------
        refresh : bool, optional
            Indicates whether the entire sketchpad should be refreshed, which
            is necessary to repaint the background.
        """
        def z_sort(element):
            if isinstance(element.z_index, (int, float)):
                return -element.z_index
            return 0

        if refresh or \
                self.canvas.background_color != self.sketchpad.var.background:
            self.canvas.invalidate()
        self.canvas.clear()
        self.elements.sort(key=z_sort)
        for element in self.elements:
            element.draw()
        # The redraw has recreated the graphics items, including that of the
        # element that is being edited in place (if any). That item is
        # visible by default; it is hidden again here, so that the element
        # stays hidden for as long as it is being edited.
        self.editor.hide_edited_element()
        for notification in self.canvas.notifications:
            self.extension_manager.fire('notify', message=notification,
                                        category='info')
        self.sketchpad.apply_edit_changes()

    def center(self):
        r"""Centers the canvas view."""
        self.ui.graphics_view.centerOn(0, 0)

    def set_cursor_pos(self, xy):
        r"""Updates the cursor-position indicator.

        Parameters
        ----------
        xy
            An (x,y) tuple with the cursor position, or an already formatted
            status string (emitted by the editor).
        """
        if isinstance(xy, str):
            self.ui.label_cursor_pos.setText(xy)
            return
        self.ui.label_cursor_pos.setText('%d,%d' % xy)

    # --- Tool defaults (read by element mouse_press handlers) ---------------

    def _default(self, name, fallback=None):
        print(name, fallback, self._tool_defaults)
        return self._tool_defaults.get(name, fallback)

    def current_color(self):
        return str(self._default(u'color', u'white'))

    def current_penwidth(self):
        return self._default(u'penwidth', 1)

    def current_scale(self):
        return self._default(u'scale', 1.)

    def current_rotation(self):
        return self._default(u'rotation', 0)

    def current_arrow_body_width(self):
        return self._default(u'arrow_body_width', .5)

    def current_arrow_body_length(self):
        return self._default(u'arrow_body_length', .8)

    def current_arrow_head_width(self):
        return self._default(u'arrow_head_width', 30)

    def current_fill(self):
        return int(self._default(u'fill', 0))

    def current_center(self):
        return int(self._default(u'center', 1))

    def current_show_if(self):
        return self._default(u'show_if', u'always')

    def current_font_family(self):
        return self._default(u'font_family', u'sans')

    def current_font_size(self):
        return self._default(u'font_size', 18)

    def current_font_bold(self):
        return self._default(u'font_bold', u'no')

    def current_font_italic(self):
        return self._default(u'font_italic', u'no')

    def current_html(self):
        return self._default(u'html', u'yes')


def _vline():
    r"""Returns a vertical separator line for the tool bar."""
    line = QtWidgets.QFrame()
    line.setFrameShape(QtWidgets.QFrame.VLine)
    line.setFrameShadow(QtWidgets.QFrame.Sunken)
    return line


# Alias for backwards compatibility
sketchpad_widget = SketchpadWidget
