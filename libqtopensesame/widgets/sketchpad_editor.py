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

from qtpy import QtCore, QtGui, QtWidgets
from libopensesame.exceptions import OSException
from ..misc.config import cfg
from ..misc.translate import translation_context
from ..sketchpad_elements import textline
from .sketchpad_text_editor import SketchpadTextEditor

_ = translation_context('sketchpad', category='item')


# Handle identifiers. Handles are positioned around the bounding rectangle of
# an element; the identifiers are bit flags so that corners are naturally the
# combination of an edge and a side.
HANDLE_NONE = 0
HANDLE_TOP = 1
HANDLE_BOTTOM = 2
HANDLE_LEFT = 4
HANDLE_RIGHT = 8
HANDLE_TOP_LEFT = HANDLE_TOP | HANDLE_LEFT
HANDLE_TOP_RIGHT = HANDLE_TOP | HANDLE_RIGHT
HANDLE_BOTTOM_LEFT = HANDLE_BOTTOM | HANDLE_LEFT
HANDLE_BOTTOM_RIGHT = HANDLE_BOTTOM | HANDLE_RIGHT
HANDLE_RADIUS = 16
HANDLE_ROTATE = 32
HANDLE_ENDPOINT_1 = 64
HANDLE_ENDPOINT_2 = 128

# Interaction states
EDIT_NONE = 'none'
EDIT_MOVE = 'move'
EDIT_RESIZE = 'resize'
EDIT_SCALE = 'scale'
EDIT_ROTATE = 'rotate'
EDIT_MARQUEE = 'marquee'

# The z-value of the selection decorations. Elements are drawn with the
# default z-value of 0, so any positive value places the decorations on top.
DECORATION_Z = 1000000

MIN_SIZE = 1
# The maximum distance (in scene units) at which a handle can be grabbed.
MAX_HANDLE_TOLERANCE = 16

HANDLE_CURSORS = {
    HANDLE_TOP: QtCore.Qt.SizeVerCursor,
    HANDLE_BOTTOM: QtCore.Qt.SizeVerCursor,
    HANDLE_LEFT: QtCore.Qt.SizeHorCursor,
    HANDLE_RIGHT: QtCore.Qt.SizeHorCursor,
    HANDLE_TOP_LEFT: QtCore.Qt.SizeFDiagCursor,
    HANDLE_BOTTOM_RIGHT: QtCore.Qt.SizeFDiagCursor,
    HANDLE_TOP_RIGHT: QtCore.Qt.SizeBDiagCursor,
    HANDLE_BOTTOM_LEFT: QtCore.Qt.SizeBDiagCursor,
    HANDLE_RADIUS: QtCore.Qt.SizeHorCursor,
    HANDLE_ENDPOINT_1: QtCore.Qt.SizeAllCursor,
    HANDLE_ENDPOINT_2: QtCore.Qt.SizeAllCursor,
    HANDLE_ROTATE: QtCore.Qt.CrossCursor,
}


def snap(value, grid):
    """Snaps a value to a grid.

    Parameters
    ----------
    value : float
        The value to snap.
    grid : int
        The grid size. A grid of 1 or less disables snapping.

    Returns
    -------
    float
        The snapped value.
    """
    if grid is None or grid <= 1:
        return value
    return int(round(value / grid)) * grid


def _numeric(props, name):
    """Safely extracts a numeric property value.

    Parameters
    ----------
    props : dict
        A property dictionary.
    name : str
        The property name.

    Returns
    -------
    float or None
        The numeric value, or None if the property does not exist or is not
        numeric (for example because it is variably defined).
    """
    val = props.get(name, None)
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    return float(val)


def resize_box(props, handle, dx, dy, min_size=MIN_SIZE):
    """Resizes a box-shaped element (rect, ellipse) by a mouse delta.

    The edge that is not being dragged stays in place; a minimum size is
    enforced by moving the dragged edge back if necessary.

    Parameters
    ----------
    props : dict
        A property dictionary with numeric x, y, w, and h keys.
    handle : int
        A handle identifier.
    dx : float
        The horizontal mouse delta.
    dy : float
        The vertical mouse delta.
    min_size : int, optional
        The minimum width and height.

    Returns
    -------
    dict
        A copy of props with updated x, y, w, and h.
    """
    x, y = props['x'], props['y']
    w, h = props['w'], props['h']
    if handle & HANDLE_LEFT:
        if w - dx < min_size:
            x, w = x + w - min_size, min_size
        else:
            x, w = x + dx, w - dx
    elif handle & HANDLE_RIGHT:
        w = max(min_size, w + dx)
    if handle & HANDLE_TOP:
        if h - dy < min_size:
            y, h = y + h - min_size, min_size
        else:
            y, h = y + dy, h - dy
    elif handle & HANDLE_BOTTOM:
        h = max(min_size, h + dy)
    return dict(props, x=x, y=y, w=w, h=h)


def radius_from_pos(props, pos):
    """Determines the radius of a circle from a mouse position.

    Parameters
    ----------
    props : dict
        A property dictionary with numeric x and y keys (the center).
    pos : QPointF or tuple
        The mouse position.

    Returns
    -------
    float
        The radius, which is at least MIN_SIZE.
    """
    dx = pos[0] - props['x']
    dy = pos[1] - props['y']
    return max(MIN_SIZE, (dx * dx + dy * dy) ** 0.5)


def scale_from_handle(old_scale, rect, handle, pos):
    """Determines the scale of an image from a corner-drag.

    The scale is derived from the horizontal distance between the mouse
    position and the edge that stays fixed, so that the image grows and
    shrinks proportionally.

    Parameters
    ----------
    old_scale : float
        The current scale.
    rect : QRectF
        The bounding rectangle of the image in scene coordinates.
    handle : int
        A handle identifier.
    pos : QPointF or tuple
        The mouse position.

    Returns
    -------
    float
        The new scale, which is at least 0.01.
    """
    if rect.width() <= 0:
        return old_scale
    if handle & HANDLE_LEFT:
        new_width = rect.right() - pos[0]
    else:
        new_width = pos[0] - rect.left()
    if new_width <= 0:
        return old_scale
    return max(0.01, old_scale * new_width / rect.width())


def rotation_from_pos(center, pos):
    """Determines the rotation of an image from the position of the rotate
    handle.

    The handle sits straight above the center at a rotation of 0, and moves
    clockwise with increasing angles, matching Qt's rotation convention.

    Parameters
    ----------
    center : QPointF or tuple
        The center of the image.
    pos : QPointF or tuple
        The mouse position.

    Returns
    -------
    int
        The rotation in degrees between 0 and 359.
    """
    import math

    dx = pos[0] - center[0]
    dy = pos[1] - center[1]
    return int(round(math.degrees(math.atan2(dy, dx)) + 90)) % 360


def handle_pos(rect, handle):
    """Returns the position of a handle around a rectangle.

    Parameters
    ----------
    rect : QRectF
        The bounding rectangle of an element.
    handle : int
        A handle identifier.

    Returns
    -------
    tuple
        An (x, y) tuple.
    """
    x = (
        rect.left()
        if handle & HANDLE_LEFT
        else rect.right()
        if handle & HANDLE_RIGHT
        else rect.center().x()
    )
    y = (
        rect.top()
        if handle & HANDLE_TOP
        else rect.bottom()
        if handle & HANDLE_BOTTOM
        else rect.center().y()
    )
    return x, y


class SelectionOutline(QtWidgets.QGraphicsItem):
    """A graphics item that draws selection outlines, resize handles, and the
    hover outline. A single item is used for all decorations, so that they can
    be cheaply removed and re-added whenever the canvas is redrawn."""

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setZValue(DECORATION_Z)
        self.setAcceptedMouseButtons(QtCore.Qt.NoButton)
        self._rects = []
        self._handles = []
        self._bounds = QtCore.QRectF()
        self.update_geometry()

    def _zoom(self):
        """Returns the current zoom factor of the view, or 1 if there is no
        view."""
        if self.scene() is None:
            return 1.0
        views = self.scene().views()
        if not views:
            return 1.0
        zoom = views[0].transform().m11()
        return zoom if zoom > 0 else 1.0

    def update_geometry(self):
        """Recomputes the outlines and handles from the current selection."""
        self.prepareGeometryChange()
        self._rects = []
        self._handles = []
        self._bounds = QtCore.QRectF()
        selection = self.editor.selection
        for element in selection:
            rect = self.editor.element_rect(element)
            if not rect.isValid():
                continue
            self._rects.append((element, rect))
            self._bounds = self._bounds.united(rect)
        if len(selection) == 1 and self._rects:
            self._handles = self.editor.handles_for(selection[0], self._rects[0][1])
            for _, (hx, hy) in self._handles:
                point = QtCore.QRectF(hx - 1, hy - 1, 2, 2)
                self._bounds = self._bounds.united(point)
        if (
            self.editor.hover_element is not None
            and self.editor.hover_element not in selection
        ):
            rect = self.editor.element_rect(self.editor.hover_element)
            if rect.isValid():
                self._bounds = self._bounds.united(rect)
        if self._bounds.isValid():
            self._bounds = self._bounds.adjusted(-2, -2, 2, 2)
        self.update()

    def boundingRect(self):
        return self._bounds

    def paint(self, painter, option, widget=None):
        zoom = self._zoom()
        selection_color = QtGui.QColor(cfg.sketchpad_selection_color)
        hover_color = QtGui.QColor(selection_color)
        hover_color.setAlpha(120)
        pen = QtGui.QPen(selection_color, 1, QtCore.Qt.DashLine)
        pen.setCosmetic(True)
        pen.setDashPattern([4.0, 3.0])
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setPen(pen)
        painter.setBrush(QtCore.Qt.NoBrush)
        for _, rect in self._rects:
            painter.drawRect(rect)
        if (
            self.editor.hover_element is not None
            and self.editor.hover_element not in self.editor.selection
        ):
            hover_pen = QtGui.QPen(hover_color, 1)
            hover_pen.setCosmetic(True)
            painter.setPen(hover_pen)
            painter.drawRect(self.editor.element_rect(self.editor.hover_element))
        if not self._handles:
            return
        # Resize handles are drawn as squares with a constant on-screen size
        size = cfg.sketchpad_handle_size / zoom
        handle_pen = QtGui.QPen(selection_color, 1)
        handle_pen.setCosmetic(True)
        painter.setPen(handle_pen)
        painter.setBrush(QtGui.QBrush(QtGui.QColor(cfg.sketchpad_handle_color)))
        for handle, (hx, hy) in self._handles:
            if handle == HANDLE_ROTATE:
                center = self._rects[0][1].center()
                painter.setBrush(QtCore.Qt.NoBrush)
                painter.drawLine(QtCore.QPointF(center), QtCore.QPointF(hx, hy))
                painter.drawEllipse(QtCore.QPointF(hx, hy), size / 2, size / 2)
                painter.setBrush(QtGui.QBrush(QtGui.QColor(cfg.sketchpad_handle_color)))
            elif handle in (HANDLE_ENDPOINT_1, HANDLE_ENDPOINT_2):
                painter.drawEllipse(QtCore.QPointF(hx, hy), size / 2, size / 2)
            else:
                painter.drawRect(
                    QtCore.QRectF(hx - size / 2, hy - size / 2, size, size)
                )

    def handle_at(self, pos):
        """Returns the handle at a position, or None.

        Parameters
        ----------
        pos : QPointF
            A position in scene coordinates.

        Returns
        -------
        int or None
            A handle identifier, or None if no handle is at pos.
        """
        tolerance = cfg.sketchpad_handle_size / self._zoom()
        for handle, (hx, hy) in self._handles:
            if abs(pos.x() - hx) <= tolerance and abs(pos.y() - hy) <= tolerance:
                return handle
        return None


class SketchpadEditor(QtCore.QObject):
    """The interaction controller of the sketchpad.

    The editor owns all interaction state: the active tool, the selection, and
    any move/ resize/ rotate operation that is in progress. The canvas
    (SketchpadCanvas) forwards its mouse and keyboard events to the editor, and
    the widget (SketchpadWidget) listens to the editor's signals to update the
    controls.

    Signals
    -------
    selection_changed
        Emitted whenever the selection changes.
    geometry_changed
        Emitted when the position or size of the selection changes, for
        example during a drag. Unlike selection_changed, this does not imply
        that the set of selected elements (and therefore the inspector form)
        has changed.
    status_changed(str)
        Emitted with a short status message, for example the cursor position
        and the size of the element being resized.
    tool_changed(object)
        Emitted when the active tool changes, with the tool (an element class)
        or None for the pointer tool.
    """

    selection_changed = QtCore.Signal()
    geometry_changed = QtCore.Signal()
    status_changed = QtCore.Signal(str)
    tool_changed = QtCore.Signal(object)

    def __init__(self, sketchpad, canvas):
        super().__init__(canvas)
        self.sketchpad = sketchpad
        self.canvas = canvas
        self.tool = None
        self.hover_element = None
        self.outline = SelectionOutline(self)
        self._marquee_item = QtWidgets.QGraphicsRectItem()
        self._marquee_item.setZValue(DECORATION_Z)
        self._marquee_item.setAcceptedMouseButtons(QtCore.Qt.NoButton)
        marquee_pen = QtGui.QPen(
            QtGui.QColor(cfg.sketchpad_selection_color), 1, QtCore.Qt.DashLine
        )
        marquee_pen.setCosmetic(True)
        self._marquee_item.setPen(marquee_pen)
        self._op = EDIT_NONE
        self._op_handle = HANDLE_NONE
        self._op_element = None
        self._op_props = None
        self._op_center = None
        self._grab_pos = None
        self._grab_positions = {}
        self._grab_item_pos = {}
        self._last_pos = None
        self._last_delta = None
        self._marquee_start = None
        self._marquee_add = False
        self._op_rect = None
        self._clipboard = []
        self._tool_active = False
        self._text_editor = None
        self._view = None
        self.attach_decorations()

    # --- Properties --------------------------------------------------------

    @property
    def selection(self):
        """The currently selected elements."""
        return [element for element in self.sketchpad.elements if element.selected]

    @property
    def theme(self):
        return self.sketchpad.main_window.theme

    # --- Decoration management ---------------------------------------------

    def attach_decorations(self):
        """Adds the selection decorations to the scene."""
        if self.outline.scene() is not self.canvas:
            self.canvas.addItem(self.outline)
        if self._view is None:
            views = self.canvas.views()
            if views:
                self._view = views[0]
                self._view.installEventFilter(self)
                # The view is given focus explicitly when the user starts a
                # mouse operation (see mouse_press). The focus policy is
                # therefore left unchanged: changing it during widget
                # construction would make the view a focus candidate while the
                # surrounding tab is still being built, which can disturb the
                # tab widget's current-tab bookkeeping.
                self._text_editor = SketchpadTextEditor(self)
                self._text_editor.committed.connect(self._text_committed)
                self._text_editor.cancelled.connect(self.refresh)

    def detach_decorations(self):
        """Removes the selection decorations from the scene, without deleting
        them. This is necessary before the scene is cleared, because a clear()
        deletes all items that it contains."""
        if self.outline.scene() is self.canvas:
            self.canvas.removeItem(self.outline)
        if self._marquee_item.scene() is self.canvas:
            self.canvas.removeItem(self._marquee_item)

    def refresh(self):
        """Rebuilds the selection decorations after the canvas has been
        redrawn."""
        self.attach_decorations()
        self.outline.update_geometry()

    def hide_edited_element(self):
        """Hides the element that is being edited in place, if any.

        A canvas redraw recreates all graphics items, including that of the
        element being edited, and the new item is visible by default. This is
        called after every redraw (see SketchpadWidget.draw), so that the
        element stays hidden for as long as it is being edited."""
        if self._text_editor is not None:
            self._text_editor.hide_element()

    # --- Tool management ---------------------------------------------------

    def set_tool(self, tool):
        """Activates a tool.

        Parameters
        ----------
        tool
            An element class, or None for the pointer tool.
        """
        self.attach_decorations()
        if self.tool is not None and tool is not self.tool:
            self._cancel_tool()
        self.tool = tool
        self._apply_cursor(self._last_pos)
        self.tool_changed.emit(tool)

    def _cancel_tool(self):
        """Cancels a drawing operation, and clears the class-level state that
        the element tools use for their preview."""
        if not self._tool_active or self.tool is None:
            return
        preview = getattr(self.tool, 'preview', None)
        if preview is not None:
            try:
                self.canvas.removeItem(preview)
            except Exception:
                # The preview may already have been removed by a redraw
                pass
            self.tool.preview = None
        self.tool.reset(self.sketchpad)
        self._tool_active = False

    # --- Geometry ----------------------------------------------------------

    def element_rect(self, element):
        """Returns the bounding rectangle of an element in scene coordinates.

        The rectangle is derived from the element's properties where possible,
        so that it is stable and crisp, and falls back to the bounding
        rectangle of the element's graphics item for elements whose size is
        content-driven (text, images, gabor patches, and noise patches).

        Parameters
        ----------
        element
            A sketchpad element.

        Returns
        -------
        QRectF
            The bounding rectangle.
        """
        props = element.properties
        x, y = _numeric(props, 'x'), _numeric(props, 'y')
        w, h = _numeric(props, 'w'), _numeric(props, 'h')
        r = _numeric(props, 'r')
        if x is not None and y is not None:
            if w is not None and h is not None:
                return QtCore.QRectF(x, y, w, h)
            if r is not None:
                return QtCore.QRectF(x - r, y - r, 2 * r, 2 * r)
        x1, y1 = _numeric(props, 'x1'), _numeric(props, 'y1')
        x2, y2 = _numeric(props, 'x2'), _numeric(props, 'y2')
        if None not in (x1, y1, x2, y2):
            return QtCore.QRectF(
                QtCore.QPointF(x1, y1), QtCore.QPointF(x2, y2)
            ).normalized()
        if element.graphics_item is not None:
            # The graphics item may already have been deleted by a redraw.
            # A deleted item is recognized by its null scene() and its null
            # pointer (sip.isdeleted is not available under PyQt); both checks
            # avoid a crash when the item is accessed anyway.
            try:
                if element.graphics_item.scene() is None:
                    return QtCore.QRectF()
                return element.graphics_item.sceneBoundingRect()
            except RuntimeError:
                # The underlying C++ object has been deleted.
                return QtCore.QRectF()
        return QtCore.QRectF()

    def handles_for(self, element, rect):
        """Returns the handles that apply to an element.

        The handles are derived from the element's properties, and therefore
        from the options that the element supports: box-shaped elements get
        eight resize handles, circles get a radius handle, lines and arrows get
        two endpoint handles, and images get corner handles plus a rotate
        handle.

        Parameters
        ----------
        element
            A sketchpad element.
        rect : QRectF
            The bounding rectangle of the element.

        Returns
        -------
        list
            A list of (handle_id, (x, y)) tuples.
        """
        props = element.properties
        if _numeric(props, 'w') is not None and _numeric(props, 'h') is not None:
            return [
                (handle, handle_pos(rect, handle))
                for handle in (
                    HANDLE_TOP_LEFT,
                    HANDLE_TOP_RIGHT,
                    HANDLE_BOTTOM_LEFT,
                    HANDLE_BOTTOM_RIGHT,
                    HANDLE_TOP,
                    HANDLE_BOTTOM,
                    HANDLE_LEFT,
                    HANDLE_RIGHT,
                )
            ]
        if _numeric(props, 'r') is not None:
            return [(HANDLE_RADIUS, (rect.right(), rect.center().y()))]
        if None not in (
            _numeric(props, 'x1'),
            _numeric(props, 'y1'),
            _numeric(props, 'x2'),
            _numeric(props, 'y2'),
        ):
            return [
                (HANDLE_ENDPOINT_1, (props['x1'], props['y1'])),
                (HANDLE_ENDPOINT_2, (props['x2'], props['y2'])),
            ]
        if _numeric(props, 'scale') is not None:
            handles = [
                (handle, handle_pos(rect, handle))
                for handle in (
                    HANDLE_TOP_LEFT,
                    HANDLE_TOP_RIGHT,
                    HANDLE_BOTTOM_LEFT,
                    HANDLE_BOTTOM_RIGHT,
                )
            ]
            if _numeric(props, 'rotation') is not None:
                zoom = self.outline._zoom()
                handles.append(
                    (HANDLE_ROTATE, (rect.center().x(), rect.top() - 24 / zoom))
                )
            return handles
        return []

    # --- Hit testing -------------------------------------------------------

    @staticmethod
    def _to_point(pos):
        """Normalizes a position to a QPointF.

        Parameters
        ----------
        pos : QPointF or tuple or None
            A position in scene coordinates.

        Returns
        -------
        QPointF or None
        """
        if pos is None or isinstance(pos, QtCore.QPointF):
            return pos
        return QtCore.QPointF(pos[0], pos[1])

    def _item_element(self, item):
        """Returns the element that a graphics item belongs to, or None."""
        if item is self.outline or item is self._marquee_item:
            return None
        if item.group() is not None:
            item = item.group()
        return getattr(item, 'element', None)

    def element_at(self, pos):
        """Returns the topmost element at a position, or None.

        Elements are hit-tested with a tolerance of
        cfg.sketchpad_select_tolerance screen pixels (scaled by the zoom
        level), so that thin elements, such as lines and text, are easy to
        grab. The tolerance follows the shape of the element: a line gets a
        corridor along its length rather than a box around it.

        Parameters
        ----------
        pos : QPointF
            A position in scene coordinates.

        Returns
        -------
        A sketchpad element or None.
        """
        pos = self._to_point(pos)
        for item in self.canvas.items(pos):
            element = self._item_element(item)
            if element is not None:
                return element
        # Fall back to a shape-aware containment test with tolerance, which
        # also catches elements that do not have the position in their shape
        # (thin lines, rotated images, groups) but do encompass it.
        tolerance = cfg.sketchpad_select_tolerance / self.outline._zoom()
        for item in self.canvas.items():
            element = self._item_element(item)
            if element is None:
                continue
            try:
                if self._item_contains(item, pos, tolerance):
                    return element
            except Exception:
                continue
        return None

    @staticmethod
    def _item_contains(item, pos, tolerance=0):
        """Indicates whether a graphics item encompasses a scene position, with
        a tolerance that follows the item's shape.

        The test is a plain containment test on the item's shape and on the
        stroke of that shape (a corridor of twice the tolerance around it).
        The two are deliberately *not* united into a single path:
        QPainterPath.united() is a boolean polygon operation that costs tens
        of milliseconds on richly polygonized shapes (text, ellipses), and
        would make every mouse move sluggish. Two containment tests give the
        same result in microseconds. A bounding-rectangle pre-check rejects
        distant items before any path work is done.

        Parameters
        ----------
        item : QGraphicsItem
            A graphics item.
        pos : QPointF
            A position in scene coordinates.
        tolerance : float, optional
            The tolerance in scene units.

        Returns
        -------
        bool
            True if pos is within tolerance of the item's shape.
        """
        point = item.mapFromScene(pos)
        shape = item.shape()
        if tolerance <= 0:
            return shape.contains(point)
        bounds = shape.boundingRect()
        if not bounds.adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(
            point
        ):
            return False
        if shape.contains(point):
            return True
        stroker = QtGui.QPainterPathStroker()
        stroker.setWidth(2 * tolerance)
        return stroker.createStroke(shape).contains(point)

    # --- Mouse interaction -------------------------------------------------

    def mouse_press(self, pos, modifiers, button):
        """Processes a mouse press.

        Parameters
        ----------
        pos : QPointF
            The position in scene coordinates.
        modifiers : Qt.KeyboardModifiers
            The keyboard modifiers.
        button : Qt.MouseButton
            The mouse button.
        """
        pos = self._to_point(pos)
        self._last_pos = (pos.x(), pos.y())
        self._emit_status()
        if self._view is not None:
            self._view.setFocus(QtCore.Qt.MouseFocusReason)
        if button == QtCore.Qt.RightButton:
            self._context_menu(pos)
            return
        if button != QtCore.Qt.LeftButton:
            return
        alt = bool(modifiers & QtCore.Qt.AltModifier)
        shift = bool(modifiers & QtCore.Qt.ShiftModifier)
        # Positions are hit-tested and passed on as raw (x, y) tuples, so
        # that all downstream code can rely on one representation. Snapping
        # is applied only when coordinates are written to an element (in
        # _do_move, _do_handle_edit, and the tools), never before
        # hit-testing: handles and elements rarely lie on grid points, and
        # snapping the hit position would make them impossible to grab.
        pos = (pos.x(), pos.y())
        if self.tool is not None:
            self._tool_press(self._snap_tuple(pos, alt))
            return
        element = self.element_at(pos)
        # A handle of the single selected element takes precedence over the
        # element itself, and is hit-tested at the raw position.
        if len(self.selection) == 1:
            handle = self.outline.handle_at(self._to_point(pos))
            if handle is not None:
                self._begin_handle_edit(handle, pos, alt)
                return
        if element is None:
            if not shift:
                self.select([])
            self._begin_marquee(pos, add=shift)
            return
        if shift and element.selected:
            self.select([element], add=False)
            element.select(False)
            self.selection_changed.emit()
            self.refresh()
            return
        if not element.selected:
            self.select([element] if not shift else self.selection + [element])
        self._begin_move((pos[0], pos[1]), alt)

    def mouse_move(self, pos, modifiers, buttons):
        """Processes a mouse move.

        Parameters
        ----------
        pos : QPointF
            The position in scene coordinates.
        modifiers : Qt.KeyboardModifiers
            The keyboard modifiers.
        buttons : Qt.MouseButtons
            The mouse buttons that are pressed.
        """
        pos = self._to_point(pos)
        self._last_pos = (pos.x(), pos.y())
        alt = bool(modifiers & QtCore.Qt.AltModifier)
        # Snapping is deliberately not applied here. Hit-testing (handles,
        # elements) requires raw coordinates, and operations in progress snap
        # the coordinates that they write themselves. Only the drawing tools
        # receive a snapped position.
        if self._op in (EDIT_MOVE, EDIT_RESIZE, EDIT_SCALE, EDIT_ROTATE):
            self._do_op(pos, alt)
            self._emit_status()
            return
        if self.tool is not None and buttons & QtCore.Qt.LeftButton:
            self.tool.mouse_move(self.sketchpad, self._snap_tuple(pos, alt))
            self._emit_status()
            return
        if self._op == EDIT_MARQUEE:
            self._update_marquee(pos)
            self._emit_status()
            return
        # A single hit test serves both the hover state and the cursor.
        self._apply_cursor(pos, element=self._update_hover(pos))
        self._emit_status()

    def mouse_double_click(self, pos, modifiers, button):
        """Processes a mouse double-click.

        Parameters
        ----------
        pos : QPointF
            The position in scene coordinates.
        modifiers : Qt.KeyboardModifiers
            The keyboard modifiers.
        button : Qt.MouseButton
            The mouse button.
        """
        for element in self.sketchpad.elements:
            if element.selected:
                if isinstance(element, textline):
                    self._text_editor.start(element)
                return

    def _do_op(self, pos, alt):
        """Dispatches a move event for the operation that is in progress. The
        position is a raw (x, y) tuple."""
        pos = (pos.x(), pos.y())
        if self._op == EDIT_MOVE:
            self._do_move(pos, alt)
        else:
            self._do_handle_edit(pos, alt)

    def mouse_release(self, pos, modifiers, button):
        """Processes a mouse release.

        Parameters
        ----------
        pos : QPointF
            The position in scene coordinates.
        modifiers : Qt.KeyboardModifiers
            The keyboard modifiers.
        button : Qt.MouseButton
            The mouse button.
        """
        if button != QtCore.Qt.LeftButton:
            return
        alt = bool(modifiers & QtCore.Qt.AltModifier)
        if self.tool is not None:
            self._tool_release(self._snap_tuple(pos, alt))
            return
        if self._op == EDIT_MARQUEE:
            self._end_marquee()
        elif self._op == EDIT_MOVE:
            self._end_move()
        elif self._op != EDIT_NONE:
            self._end_handle_edit()
        # The cursor reflects the state under the raw (unsnapped) release
        # position.
        self._apply_cursor(pos)

    def _snap_tuple(self, pos, alt):
        """Snaps a position to the grid (unless snapping is disabled) and
        returns it as a plain (x, y) tuple.

        Parameters
        ----------
        pos : QPointF or tuple
            A position in scene coordinates.
        alt : bool
            Indicates whether snapping is disabled (Alt is held).

        Returns
        -------
        tuple
            An (x, y) tuple.
        """
        point = self._to_point(pos)
        x, y = point.x(), point.y()
        # Snapping is disabled with Alt, and for tools that opt out of it.
        if not alt and self._tool_snaps():
            grid = self.canvas.grid
            x, y = snap(x, grid), snap(y, grid)
        return x, y

    def _tool_snaps(self):
        """Indicates whether the active tool should snap to the grid."""
        return getattr(self.tool, 'snaps', True)

    # --- Tools -------------------------------------------------------------

    def _tool_press(self, pos):
        self._cancel_tool()
        self._tool_active = True
        element = self.tool.mouse_press(self.sketchpad, (pos[0], pos[1]))
        if element is not None:
            self._add_element(element)
            self._tool_active = False

    def _tool_release(self, pos):
        if not self._tool_active:
            return
        element = self.tool.mouse_release(self.sketchpad, (pos[0], pos[1]))
        self._tool_active = False
        if element is not None:
            self._add_element(element)

    def _add_element(self, element):
        """Adds a newly drawn element and selects it.

        The element is appended directly, and the selection is routed through
        select(), so that the selection outline, the inspector, and the
        element's own highlight are all updated in the same way as for a
        click-selection. (Feedpad.add_element() selects the element itself,
        but does not notify the editor, so the outline would only appear
        after the next mouse move.)

        Elements that support in-place editing (textline) immediately open
        the editor, so that the user can type right after placing the
        element."""
        self.sketchpad.elements.append(element)
        self.sketchpad.draw()
        self.select([element])
        if isinstance(element, textline):
            self._text_editor.start(element)
        else:
            self.sketchpad.sketchpad_widget.select_pointer_tool()

    def _text_committed(self):
        """Redraws after the in-place text editor has committed its text.

        The redraw is safe to do synchronously: canvas.clear() nulls all
        dangling graphics_item references before deleting items, so a redraw
        that is triggered while another redraw is in progress cannot touch a
        deleted item."""
        if not self.canvas.views():
            # The tab and its graphics view have been destroyed, for example
            # because the experiment was regenerated or another file was
            # opened.
            return
        if self.canvas is not getattr(self.sketchpad, 'canvas', None):
            return
        self.sketchpad.draw()
        self.refresh()
        self.sketchpad.sketchpad_widget.select_pointer_tool()

    # --- Selection ---------------------------------------------------------

    def select(self, elements, add=False, silent=False):
        """Changes the selection.

        Parameters
        ----------
        elements : list
            The elements to select.
        add : bool, optional
            If True, the currently selected elements remain selected.
        silent : bool, optional
            If True, no selection_changed signal is emitted. This is used
            while a marquee selection is being drawn.
        """
        if not add:
            for element in self.sketchpad.elements:
                if element.selected:
                    element.select(False)
        for element in elements:
            if not element.selected:
                element.select(True)
        if not silent:
            self.selection_changed.emit()
        self.refresh()

    def select_all(self):
        """Selects all elements."""
        self.select(list(self.sketchpad.elements))

    def remove_selection(self):
        """Removes the selected elements."""
        selection = self.selection
        if not selection:
            return
        self.sketchpad.remove_elements(selection)
        self._forget_stale()
        self.select([])
        self.sketchpad.draw()

    def stale_elements(self):
        """Returns the elements that the editor still refers to, but that are
        no longer part of the sketchpad, for example because they were just
        removed.

        Returns
        -------
        list
            A list of sketchpad elements.
        """
        ids = {id(element) for element in self.sketchpad.elements}
        return [
            element
            for element in [self.hover_element, self._op_element]
            if element is not None and id(element) not in ids
        ]

    def _forget_stale(self):
        """Drops references to elements that are no longer part of the
        sketchpad, so that the editor never touches a deleted graphics item.
        """
        for element in self.stale_elements():
            if element is self.hover_element:
                self.hover_element = None
            if element is self._op_element:
                self._op_element = None
                self._op_props = None
                self._op_rect = None
                self._op = EDIT_NONE

    # --- Move --------------------------------------------------------------

    def _begin_move(self, pos, alt):
        self._op = EDIT_MOVE
        self._grab_pos = pos
        self._last_delta = (0, 0)
        self._grab_positions = {
            id(element): {
                var: val
                for var, val in element.properties.items()
                if var in ('x', 'y', 'x1', 'y1', 'x2', 'y2')
                and _numeric(element.properties, var) is not None
            }
            for element in self.selection
        }
        # The graphics items are moved in place while the drag is in progress
        # (see _do_move), so their original positions are remembered.
        self._grab_item_pos = {
            id(element): (
                element.graphics_item.pos().x(),
                element.graphics_item.pos().y(),
            )
            for element in self.selection
            if element.graphics_item is not None
        }

    def _do_move(self, pos, alt):
        # pos and _grab_pos are raw (unsnapped) scene coordinates. Snapping is
        # applied exactly once, to the final position of the element, so that
        # the element lands on the grid without double rounding.
        dx = pos[0] - self._grab_pos[0]
        dy = pos[1] - self._grab_pos[1]
        if (dx, dy) == self._last_delta:
            return
        self._last_delta = (dx, dy)
        grid = 0 if alt else self.canvas.grid
        for element in self.selection:
            orig = self._grab_positions.get(id(element), {})
            for var, val in orig.items():
                if var in ('x', 'x1', 'x2'):
                    element.properties[var] = snap(val + dx, grid)
                else:
                    element.properties[var] = snap(val + dy, grid)
            # The element's graphics item is translated in place, which is
            # orders of magnitude cheaper than redrawing the entire
            # sketchpad (which re-renders rich text through PIL). The
            # authoritative redraw happens once, when the drag ends.
            self._translate_item(element, dx, dy)
        self.geometry_changed.emit()

    def _translate_item(self, element, dx, dy):
        """Moves an element's graphics item by a delta, without redrawing.

        Parameters
        ----------
        element
            A sketchpad element.
        dx : float
            The horizontal translation in scene coordinates.
        dy : float
            The vertical translation in scene coordinates.
        """
        item = element.graphics_item
        if item is None:
            return
        orig = self._grab_item_pos.get(id(element))
        if orig is None:
            return
        try:
            item.setPos(orig[0] + dx, orig[1] + dy)
        except RuntimeError:
            # The item has been deleted by a redraw in the meantime.
            pass

    def _end_move(self):
        self._op = EDIT_NONE
        # The grab state is cleared, so that a subsequent drag starts from a
        # clean slate instead of reusing the delta of the previous drag.
        self._grab_pos = None
        self._grab_positions = {}
        self._last_delta = None
        self._grab_item_pos = {}
        # One authoritative redraw, so that the element is drawn exactly as
        # it will be during the experiment (and not as a translated item).
        self.sketchpad.draw()
        self.refresh()

    # --- Resize, scale, and rotate -----------------------------------------

    def _begin_handle_edit(self, handle, pos, alt):
        element = self.selection[0]
        self._op_element = element
        self._op_handle = handle
        self._op_props = dict(element.properties)
        self._grab_pos = (pos[0], pos[1])
        rect = self.element_rect(element)
        self._op_rect = QtCore.QRectF(rect)
        self._op_center = (rect.center().x(), rect.center().y())
        if handle == HANDLE_ROTATE:
            self._op = EDIT_ROTATE
        elif _numeric(element.properties, 'scale') is not None:
            self._op = EDIT_SCALE
        else:
            self._op = EDIT_RESIZE
        self._apply_cursor(pos)

    def _do_handle_edit(self, pos, alt):
        element = self._op_element
        props = self._op_props
        if self._op == EDIT_ROTATE:
            element.properties['rotation'] = rotation_from_pos(self._op_center, pos)
        elif self._op == EDIT_SCALE:
            # The rectangle at the start of the operation is used, because the
            # current rectangle already reflects the new scale and would
            # otherwise feed back into the scale calculation.
            element.properties['scale'] = scale_from_handle(
                props['scale'], self._op_rect, self._op_handle, pos
            )
        elif self._op_handle in (HANDLE_ENDPOINT_1, HANDLE_ENDPOINT_2):
            prefix = '1' if self._op_handle == HANDLE_ENDPOINT_1 else '2'
            # Like the radius handle, endpoints snap to the grid, unless
            # snapping is disabled with Alt.
            x, y = pos
            if not alt:
                x, y = snap(x, self.canvas.grid), snap(y, self.canvas.grid)
            element.properties['x%s' % prefix] = x
            element.properties['y%s' % prefix] = y
        elif self._op_handle == HANDLE_RADIUS:
            r = radius_from_pos(props, pos)
            if not alt:
                r = snap(r, self.canvas.grid)
            element.properties['r'] = max(MIN_SIZE, r)
        else:
            dx, dy = pos[0] - self._grab_pos[0], pos[1] - self._grab_pos[1]
            if not alt:
                # Snap the edge that is being dragged, rather than the
                # delta, so that the edge lands exactly on the grid.
                grid = self.canvas.grid
                if self._op_handle & (HANDLE_LEFT | HANDLE_RIGHT):
                    edge = (
                        props['x']
                        if self._op_handle & HANDLE_LEFT
                        else props['x'] + props['w']
                    ) + dx
                    dx = snap(edge, grid) - (
                        props['x']
                        if self._op_handle & HANDLE_LEFT
                        else props['x'] + props['w']
                    )
                if self._op_handle & (HANDLE_TOP | HANDLE_BOTTOM):
                    edge = (
                        props['y']
                        if self._op_handle & HANDLE_TOP
                        else props['y'] + props['h']
                    ) + dy
                    dy = snap(edge, grid) - (
                        props['y']
                        if self._op_handle & HANDLE_TOP
                        else props['y'] + props['h']
                    )
            element.properties.update(resize_box(props, self._op_handle, dx, dy))
        self.sketchpad.draw()
        self.geometry_changed.emit()

    def _end_handle_edit(self):
        self._op = EDIT_NONE
        self._op_element = None
        self._op_props = None
        self._op_rect = None

    # --- Marquee -----------------------------------------------------------

    def _begin_marquee(self, pos, add=False):
        self._op = EDIT_MARQUEE
        self._marquee_start = pos
        self._marquee_add = add
        self._marquee_item.setRect(QtCore.QRectF(pos[0], pos[1], 0, 0))
        if self._marquee_item.scene() is not self.canvas:
            self.canvas.addItem(self._marquee_item)

    def _update_marquee(self, pos):
        start, pos = self._to_point(self._marquee_start), self._to_point(pos)
        rect = QtCore.QRectF(start, pos).normalized()
        self._marquee_item.setRect(rect)
        self.select(
            [
                element
                for element in self.sketchpad.elements
                if self.element_rect(element).intersects(rect)
            ],
            add=self._marquee_add,
            silent=True,
        )

    def _end_marquee(self):
        if self._marquee_item.scene() is self.canvas:
            self.canvas.removeItem(self._marquee_item)
        self._op = EDIT_NONE
        self._marquee_start = None
        self.selection_changed.emit()
        self.refresh()

    # --- Hover and cursors -------------------------------------------------

    def _update_hover(self, pos):
        """Updates the hover state for a position, and returns the element under
        it (or None). The result can be passed on to _apply_cursor(), so that
        a mouse move requires only one hit test.

        Parameters
        ----------
        pos : QPointF
            A position in scene coordinates.

        Returns
        -------
        A sketchpad element or None.
        """
        element = self.element_at(pos)
        if element is not self.hover_element:
            self.hover_element = element
            self.outline.update_geometry()
        return element

    def _tool_cursor(self):
        if self.tool is None:
            return QtGui.QCursor(self.theme.qpixmap('os-pointer', size=32), 8, 4)
        cursor = self.tool.cursor()
        if isinstance(cursor, tuple):
            pixmap, hotx, hoty = cursor
            return QtGui.QCursor(self.theme.qpixmap(pixmap, size=32), hotx, hoty)
        return QtGui.QCursor(cursor)

    def _apply_cursor(self, pos, element=Ellipsis):
        """Sets the cursor for a position.

        Parameters
        ----------
        pos : QPointF or tuple
            A position in scene coordinates.
        element : sketchpad element, None, or Ellipsis, optional
            The element under pos, if it has already been determined. The
            default (Ellipsis) means that the element is determined here;
            None means that there is known to be no element under pos.
        """
        if self._view is None:
            return
        if self.tool is not None:
            self._view.setCursor(self._tool_cursor())
            return
        if self._op == EDIT_MOVE:
            self._view.setCursor(QtGui.QCursor(QtCore.Qt.ClosedHandCursor))
            return
        if self._op in (EDIT_RESIZE, EDIT_SCALE):
            self._view.setCursor(
                QtGui.QCursor(
                    HANDLE_CURSORS.get(self._op_handle, QtCore.Qt.SizeAllCursor)
                )
            )
            return
        if self._op == EDIT_ROTATE:
            self._view.setCursor(QtGui.QCursor(QtCore.Qt.CrossCursor))
            return
        if self._op == EDIT_MARQUEE:
            self._view.setCursor(QtGui.QCursor(QtCore.Qt.ArrowCursor))
            return
        pos = self._to_point(pos)
        if pos is not None:
            handle = self.outline.handle_at(pos)
            if handle is not None:
                self._view.setCursor(
                    QtGui.QCursor(HANDLE_CURSORS.get(handle, QtCore.Qt.SizeAllCursor))
                )
                return
            if element is Ellipsis:
                element = self.element_at(pos)
            if element is not None:
                self._view.setCursor(QtGui.QCursor(QtCore.Qt.SizeAllCursor))
                return
        self._view.setCursor(QtGui.QCursor(QtCore.Qt.ArrowCursor))

    # --- Context menu and keyboard -----------------------------------------

    def _context_menu(self, pos):
        element = self.element_at(pos)
        if element is None:
            return
        if not element.selected:
            self.select([element])
        element.show_context_menu(pos)
        self.sketchpad.draw()
        self.refresh()

    def key_press(self, event):
        """Processes a key press.

        Parameters
        ----------
        event : QKeyEvent

        Returns
        -------
        bool
            True if the key was handled, False otherwise.
        """
        key = event.key()
        modifiers = event.modifiers()
        ctrl = bool(modifiers & QtCore.Qt.ControlModifier)
        shift = bool(modifiers & QtCore.Qt.ShiftModifier)
        if key == QtCore.Qt.Key_Escape:
            if self._op != EDIT_NONE:
                self.cancel()
                return True
            if self.tool is not None:
                self.sketchpad.select_pointer_tool()
                return True
            if self.selection:
                self.select([])
                return True
            return False
        if key in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace) and not ctrl:
            if self.selection:
                self.remove_selection()
                return True
            return False
        if (
            key
            in (
                QtCore.Qt.Key_Left,
                QtCore.Qt.Key_Right,
                QtCore.Qt.Key_Up,
                QtCore.Qt.Key_Down,
            )
            and self.selection
        ):
            step = cfg.sketchpad_nudge_fast if shift else 1
            dx = step * (
                1
                if key == QtCore.Qt.Key_Right
                else -1
                if key == QtCore.Qt.Key_Left
                else 0
            )
            dy = step * (
                1 if key == QtCore.Qt.Key_Down else -1 if key == QtCore.Qt.Key_Up else 0
            )
            for element in self.selection:
                element.move(dx, dy)
            self.sketchpad.draw()
            self.geometry_changed.emit()
            return True
        if ctrl and key == QtCore.Qt.Key_A:
            self.select_all()
            return True
        if ctrl and key == QtCore.Qt.Key_D:
            self.duplicate()
            return True
        if ctrl and key == QtCore.Qt.Key_BracketRight:
            self.raise_to_front()
            return True
        if ctrl and key == QtCore.Qt.Key_BracketLeft:
            self.lower_to_bottom()
            return True
        return False

    # --- Clipboard and z-order ---------------------------------------------

    def duplicate(self):
        """Duplicates the selected elements."""
        self._paste_scripts([element.to_string() for element in self.selection])

    def _paste_scripts(self, scripts):
        module = self.sketchpad.element_module()
        elements = []
        for script in scripts:
            cmd, arglist, kwdict = self.sketchpad.syntax.parse_cmd(script)
            if cmd != 'draw' or not arglist:
                continue
            element_class = getattr(module, arglist[0], None)
            if element_class is None:
                continue
            try:
                element = element_class(self.sketchpad, script)
            except OSException:
                continue
            # Names must be unique, so the name is not copied
            if 'name' in element.properties:
                element.properties['name'] = ''
            element.move(cfg.sketchpad_paste_offset, cfg.sketchpad_paste_offset)
            self.sketchpad.elements.append(element)
            elements.append(element)
        if not elements:
            return
        self.select(elements)
        self.sketchpad.draw()

    def raise_to_front(self):
        """Moves the selected elements to the front."""
        try:
            z_index = self.sketchpad.min_z_index() - 1
        except ValueError:
            return
        for element in self.selection:
            element.properties['z_index'] = z_index
        self.sketchpad.draw()

    def lower_to_bottom(self):
        """Moves the selected elements to the back."""
        try:
            z_index = self.sketchpad.max_z_index() + 1
        except ValueError:
            return
        for element in self.selection:
            element.properties['z_index'] = z_index
        self.sketchpad.draw()

    # --- Status and cancellation -------------------------------------------

    def _emit_status(self):
        self.status_changed.emit(self._status_text())

    def _status_text(self):
        if self._last_pos is None:
            return ''
        text = '%d,%d' % (round(self._last_pos[0]), round(self._last_pos[1]))
        if self._op_element is not None:
            rect = self.element_rect(self._op_element)
            if self._op == EDIT_ROTATE:
                text += '  ·  %d°' % round(
                    self._op_element.properties.get('rotation', 0)
                )
            elif self._op in (EDIT_RESIZE, EDIT_SCALE):
                text += '  ·  %d×%d' % (round(rect.width()), round(rect.height()))
        elif self._op == EDIT_MOVE and self.selection:
            props = self.selection[0].properties
            x = _numeric(props, 'x')
            if x is None:
                x = _numeric(props, 'x1')
                y = _numeric(props, 'y1')
            else:
                y = _numeric(props, 'y')
            if x is not None and y is not None:
                text += '  ·  %d,%d' % (round(x), round(y))
        return text

    def cancel(self):
        """Cancels the operation that is in progress, restoring the elements
        to their state before the operation started."""
        if self._op == EDIT_MARQUEE:
            if self._marquee_item.scene() is self.canvas:
                self.canvas.removeItem(self._marquee_item)
            self._op = EDIT_NONE
            self._marquee_start = None
            return
        if self._op == EDIT_NONE:
            self._cancel_tool()
            return
        if self._op_element is not None and self._op_props is not None:
            self._op_element.properties.clear()
            self._op_element.properties.update(self._op_props)
            self.sketchpad.draw()
        elif self._op == EDIT_MOVE:
            for element in self.selection:
                orig = self._grab_positions.get(id(element), {})
                for var, val in orig.items():
                    element.properties[var] = val
            self.sketchpad.draw()
        self._op = EDIT_NONE
        self._op_element = None
        self._op_props = None
        self._cancel_tool()

    # --- Events ------------------------------------------------------------

    def eventFilter(self, obj, event):
        """Cancels the operation in progress when the view loses focus, so
        that a drag is never left in a half-finished state. The in-place text
        editor is a child of the viewport and takes focus while it is open, so
        focus changes caused by the text editor itself are ignored."""
        if obj is self._view and event.type() == QtCore.QEvent.FocusOut:
            if self._text_editor is None or not self._text_editor.isVisible():
                self.cancel()
        return False


# Alias for backwards compatibility
sketchpad_editor = SketchpadEditor
