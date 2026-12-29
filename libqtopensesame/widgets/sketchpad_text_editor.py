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

from qtpy import QtCore, QtGui, QtWidgets
from libqtopensesame.misc.translate import translation_context

_ = translation_context('sketchpad', category='item')

# The opacity of the editor background (0-255). The background is translucent,
# so that the text is shown in the context of the sketchpad.
BACKGROUND_ALPHA = 160
# The opacity of the selection highlight (0-255).
HIGHLIGHT_ALPHA = 120
# The brightness threshold below which text is considered dark, and is
# therefore shown on a light background.
DARK_LUMA = 128
# The padding around the text, in viewport pixels. It guarantees that the
# cursor remains visible at the edges of the text.
PAD = 2


class SketchpadTextEditor(QtWidgets.QTextEdit):
    """An in-place editor for textline elements.

    The editor is a QTextEdit that is shown as a child of the graphics-view
    viewport, positioned on top of the text element. The element's text is
    stored in the script with <br /> tags for line breaks; these are
    translated to and from real newlines when editing starts and ends.

    The editor sizes itself to its content: the width follows the longest line
    of the text, and the height follows the number of lines. For centered text,
    the editor grows symmetrically around the element's (x, y) position, so
    that the text in the editor is aligned with the text as it will be drawn.

    The element itself is hidden while it is being edited, so that the text
    being edited does not overlap the text as drawn on the sketchpad.

    Enter commits the text, unless Shift is held (which inserts a newline).
    Escape cancels the edit and restores the original text.
    """

    committed = QtCore.Signal()
    cancelled = QtCore.Signal()

    def __init__(self, editor):
        """Constructor.

        Parameters
        ----------
        editor : SketchpadEditor
            The sketchpad editor.
        """
        super().__init__(editor._view.viewport())
        self.editor = editor
        self.element = None
        self._original_text = None
        self._stopping = False
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        # Text is never wrapped by the editor itself: the editor width is
        # derived from the unwrapped text (see _content_size), so that the
        # editor never forces a line break that the element does not have.
        self.setWordWrapMode(QtGui.QTextOption.NoWrap)
        self.setLineWrapMode(QtWidgets.QTextEdit.NoWrap)
        # A zero document margin makes the geometry of the editor predictable:
        # the text starts at the top-left of the document.
        self.document().setDocumentMargin(0)
        self.hide()
        self.textChanged.connect(self._update_geometry)

    def start(self, element):
        """Starts editing an element.

        Parameters
        ----------
        element
            A textline element.
        """
        self.element = element
        self._original_text = element.properties.get('text', '')
        self.setPlainText(self._from_script(self._original_text))
        self._apply_font()
        self._apply_colors()
        self._set_element_visible(False)
        self._update_geometry()
        self.show()
        self.setFocus(QtCore.Qt.MouseFocusReason)
        self.selectAll()

    def stop(self, commit=True):
        """Stops editing.

        Parameters
        ----------
        commit : bool, optional
            If True, the text is written to the element. If False, the
            original text is restored.
        """
        if self.element is None or self._stopping:
            return
        self._stopping = True
        try:
            if commit:
                text = self._to_script(self.toPlainText())
                if text != self._original_text:
                    self.element.properties['text'] = text
                    self.committed.emit()
            self._set_element_visible(True)
            self.element = None
            self._original_text = None
            self.hide()
            self.editor._view.setFocus()
        finally:
            self._stopping = False

    def _from_script(self, text):
        """Converts a script text to editable text (<br /> to newline)."""
        text = str(text)
        text = text.replace('<br />', '\n')
        text = text.replace('<br/>', '\n')
        text = text.replace('<br>', '\n')
        return text

    def _to_script(self, text):
        """Converts editable text to script text (newline to <br />), and
        removes quotes, which are not allowed in element scripts."""
        text = str(text)
        text = text.replace('\r\n', '\n')
        text = text.replace('\r', '\n')
        text = text.replace('\n', '<br />')
        text = text.replace('"', '')
        return text

    def _apply_font(self):
        """Mimics the element's font as far as possible.

        The font size is scaled by the zoom factor of the view, so that the
        text in the editor has the same on-screen size as the text as it is
        drawn on the sketchpad."""
        props = self.element.eval_properties()
        font = QtGui.QFont()
        try:
            family = props.get('font_family')
            if family:
                font.setFamily(str(family))
            size = props.get('font_size')
            if isinstance(size, int) and size > 0:
                font.setPixelSize(max(1, int(round(size * self._zoom()))))
            weight = (
                QtGui.QFont.Bold
                if props.get('font_bold') in ('yes', True)
                else QtGui.QFont.Normal
            )
            font.setWeight(weight)
            font.setItalic(props.get('font_italic') in ('yes', True))
        except Exception:
            pass
        self.setFont(font)

    def _apply_colors(self):
        """Uses a translucent background and the element's text color, so
        that the editor blends in with the sketchpad.

        The background contrasts with the text: a light translucent
        background for dark text, and a dark translucent background for
        light text. This keeps the text readable irrespective of the text
        color and of the sketchpad background.

        The colors are set through a style sheet rather than through the
        palette only, because the style sheet takes precedence where both
        are specified, and because it is the only way to get a translucent
        background: a QTextEdit paints its viewport with the (opaque) Base
        color of the palette."""
        color = self._text_color()
        bg = self._background_color(color)
        highlight = QtGui.QColor(color)
        highlight.setAlpha(HIGHLIGHT_ALPHA)
        # The palette is set as well, so that the colors are also correct if
        # the style sheet is ever removed.
        palette = self.palette()
        palette.setColor(QtGui.QPalette.Text, color)
        palette.setColor(QtGui.QPalette.HighlightedText, color)
        palette.setColor(QtGui.QPalette.Highlight, highlight)
        palette.setColor(QtGui.QPalette.Base, QtGui.QColor(0, 0, 0, 0))
        self.setPalette(palette)
        self.setStyleSheet(
            'SketchpadTextEditor {'
            'color: rgba(%d, %d, %d, 255);'
            'background-color: rgba(%d, %d, %d, %d);'
            'selection-color: rgba(%d, %d, %d, 255);'
            'selection-background-color: rgba(%d, %d, %d, %d);}'
            % (
                color.red(),
                color.green(),
                color.blue(),
                bg.red(),
                bg.green(),
                bg.blue(),
                BACKGROUND_ALPHA,
                color.red(),
                color.green(),
                color.blue(),
                color.red(),
                color.green(),
                color.blue(),
                HIGHLIGHT_ALPHA,
            )
        )

    @staticmethod
    def _background_color(text_color):
        """Returns a background color that contrasts with a text color.

        Parameters
        ----------
        text_color : QColor
            The text color.

        Returns
        -------
        QColor
            An opaque background color.
        """
        # Perceived brightness (luma). Dark text gets a white background,
        # light text a black one.
        luma = (
            0.299 * text_color.red()
            + 0.587 * text_color.green()
            + 0.114 * text_color.blue()
        )
        return (
            QtGui.QColor(255, 255, 255) if luma < DARK_LUMA else QtGui.QColor(0, 0, 0)
        )

    def _text_color(self):
        """Returns the text color of the element.

        Returns
        -------
        QColor
        """
        try:
            props = self.element.eval_properties()
            return self.editor.canvas._color(props.get('color'))
        except Exception:
            # The fallback is independent of the palette, which may not yet
            # reflect the colors that were set. The background color is
            # derived from the text color (see _background_color), so any
            # text color gives readable text.
            return QtGui.QColor(255, 255, 255)

    def _set_element_visible(self, visible):
        """Shows or hides the graphics item of the element being edited.

        The element is hidden while it is being edited, so that the text
        being edited does not overlap the text as drawn on the sketchpad.

        Parameters
        ----------
        visible : bool
            Indicates whether the element should be visible.
        """
        if self.element is None:
            return
        item = self.element.graphics_item
        if item is None:
            return
        try:
            item.setVisible(visible)
        except RuntimeError:
            # The item has been deleted by a redraw in the meantime.
            pass

    def hide_element(self):
        """Hides the element being edited, if any. Called after every canvas
        redraw, which recreates (and shows) the element's graphics item."""
        self._set_element_visible(False)

    def show_element(self):
        """Shows the element being edited again."""
        self._set_element_visible(True)

    def _zoom(self):
        """Returns the zoom factor of the view."""
        transform = self.editor._view.transform()
        zoom = transform.m11()
        return zoom if zoom > 0 else 1.0

    def _anchor(self):
        """Returns the anchor position of the editor in scene coordinates, and
        whether the text is centered.

        For centered text, the anchor is the center of the text (the
        element's x, y). For left-aligned text, it is the top-left corner of
        the text.

        Returns
        -------
        tuple
            An (x, y, centered) tuple.
        """
        props = self.element.eval_properties()
        centered = props.get('center') in (1, '1', 'yes', True)
        x, y = props.get('x'), props.get('y')
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            # The position is variably defined. Fall back to the position of
            # the element's graphics item, if any.
            rect = self.editor.element_rect(self.element)
            x = rect.center().x() if centered else rect.left()
            y = rect.center().y() if centered else rect.top()
        return x, y, centered

    def _content_size(self):
        """Returns the size of the text in viewport coordinates.

        The text is measured without line wrapping, so that the width
        reflects the longest line of the text rather than the current width
        of the editor. (Measuring the editor's own document would be
        circular, because that document is wrapped at the editor width.)

        Returns
        -------
        QSizeF
        """
        doc = QtGui.QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(self.font())
        doc.setDefaultTextOption(self.document().defaultTextOption())
        doc.setPlainText(self.toPlainText())
        return QtCore.QSizeF(doc.idealWidth(), doc.size().height())

    def _update_geometry(self):
        """Sizes and positions the editor to match its content.

        For centered text, the editor grows symmetrically around the
        element's (x, y) position, so that the text in the editor is aligned
        with the text as it will be drawn."""
        if self.element is None:
            return
        size = self._content_size()
        width = size.width() + 2 * PAD
        height = size.height() + 2 * PAD
        x, y, centered = self._anchor()
        anchor = self.editor._view.mapFromScene(QtCore.QPointF(x, y))
        if centered:
            left = anchor.x() - width / 2
            top = anchor.y() - height / 2
        else:
            left = anchor.x() - PAD
            top = anchor.y() - PAD
        self.setGeometry(
            QtCore.QRect(
                int(round(left)), int(round(top)), int(round(width)), int(round(height))
            )
        )

    def keyPressEvent(self, event):
        """Enter commits, Shift+Enter inserts a newline, Escape cancels."""
        if (
            event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter)
            and not event.modifiers() & QtCore.Qt.ShiftModifier
        ):
            self.stop(commit=True)
            event.accept()
            return
        if event.key() == QtCore.Qt.Key_Escape:
            self.stop(commit=False)
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        """Commits the text when the editor loses focus."""
        if self.element is not None and not self._stopping:
            self.stop(commit=True)
        super().focusOutEvent(event)


# Alias for backwards compatibility
sketchpad_text_editor = SketchpadTextEditor
