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
from libopensesame.misc import yes_no_to_bool
from qtpy import QtCore, QtWidgets
from libopensesame.feedback import Feedback
from libqtopensesame.widgets.color_edit import ColorEdit
from libqtopensesame.widgets.font_widget import FontWidget
from libqtopensesame._input.conditional_expression import ConditionalExpression
from libqtopensesame.validators import CondValidator
from libqtopensesame.misc.translate import translation_context
_ = translation_context('sketchpad', category='item')


class Property:
    """A single editable property of a sketchpad element.

    Parameters
    ----------
    name : str
        The keyword as it appears in the element script, for example 'x' or
        'font_size'.
    label : str
        A human-readable label.
    _type : type
        The value type: int, float, str, or bool.
    widget : str or None, optional
        The widget kind, or None to deduce it from the type. One of 'choice',
        'color', 'text', 'font', 'file', 'condition', or None.
    options : list or None, optional
        For 'choice' widgets, a list of (label, value) tuples.
    min : float, optional
        A minimum value for numeric widgets.
    max : float, optional
        A maximum value for numeric widgets.
    suffix : str, optional
        A suffix for numeric widgets, for example ' px'.
    tooltip : str or None, optional
        A tooltip text.
    """

    def __init__(self, name, label, _type=str, widget=None, options=None,
                 min=None, max=None, suffix=None, tooltip=None):
        self.name = name
        self.label = label
        self._type = _type
        self.widget = widget
        self.options = options
        self.min = min
        self.max = max
        self.suffix = suffix
        self.tooltip = tooltip

    def widget_kind(self):
        """Returns the widget kind for this property.

        Returns
        -------
        str
            One of 'choice', 'color', 'text', 'font', 'file', 'condition',
            'int', 'float', 'bool', or 'str'.
        """
        if self.widget is not None:
            return self.widget
        if self._type is int:
            return 'int'
        if self._type is float:
            return 'float'
        if self._type is bool:
            return 'bool'
        return 'str'


# Options for the envelope and background of gabor and noise patches, matching
# the values that the runtime accepts.
ENV_OPTIONS = [
    (_('Gaussian'), 'gaussian'),
    (_('Linear'), 'linear'),
    (_('Circular (sharp edge)'), 'circular'),
    (_('Rectangular (no envelope)'), 'rectangular'),
]
BG_OPTIONS = [
    (_('Color average'), 'avg'),
    (_('Color 2'), 'col2'),
]

# The properties that every element has, in the order in which they appear in
# the inspector.
NAME_PROPERTY = Property('name', _('Name'), str)
SHOW_IF_PROPERTY = Property('show_if', _('Show if'), str,
                            widget='condition')


def schema_for(element_or_class):
    """Returns the property schema of an element class or instance.

    The schema is taken from the EDITABLE_PROPERTIES attribute if it exists.
    Otherwise a fallback schema is generated from the requires_*() methods,
    which keeps third-party element classes (extensions) working.

    Parameters
    ----------
    element_or_class
        A sketchpad element class or instance.

    Returns
    -------
    list
        A list of Property objects.
    """
    cls = element_or_class if isinstance(element_or_class, type) \
        else type(element_or_class)
    schema = getattr(cls, 'EDITABLE_PROPERTIES', None)
    if schema:
        return list(schema)
    return fallback_schema(cls)


def fallback_schema(cls):
    """Generates a property schema from the requires_*() methods of an element
    class. This is used for element classes that do not declare an
    EDITABLE_PROPERTIES schema.

    Parameters
    ----------
    cls
        An element class.

    Returns
    -------
    list
        A list of Property objects.
    """
    def requires(name):
        fnc = getattr(cls, 'requires_%s' % name, None)
        return fnc is not None and fnc()

    schema = [NAME_PROPERTY, SHOW_IF_PROPERTY]
    if requires('penwidth') or requires('fill') or requires('color'):
        schema += [
            Property('x', _('X'), int, suffix=' px'),
            Property('y', _('Y'), int, suffix=' px'),
        ]
        if requires('color'):
            schema.append(
                Property('color', _('Color'), str, widget='color'))
        if requires('penwidth'):
            schema.append(
                Property('penwidth', _('Penwidth'), int, min=1,
                         suffix=' px'))
        if requires('fill'):
            schema.append(Property('fill', _('Fill'), bool))
    if requires('scale'):
        schema.append(
            Property('scale', _('Scale'), float, min=.01, suffix=' x'))
    if requires('rotation'):
        schema.append(Property('rotation', _('Rotation'), int,
                               suffix='°'))
    if requires('text'):
        schema.append(Property('text', _('Text'), str, widget='text'))
    return schema


def common_schema(elements):
    """Returns the properties that all selected elements have in common.

    Parameters
    ----------
    elements : list
        A list of sketchpad elements.

    Returns
    -------
    list
        A list of Property objects.
    """
    if not elements:
        return []
    schemas = [schema_for(element) for element in elements]
    names = set(prop.name for prop in schemas[0])
    for schema in schemas[1:]:
        names &= set(prop.name for prop in schema)
    return [prop for prop in schemas[0] if prop.name in names]


def tool_schema(element_class):
    """Returns the properties that serve as defaults for a drawing tool. Only
    properties that the tool actually applies when drawing are shown."""
    schema = schema_for(element_class)
    return [prop for prop in schema if _is_tool_default(prop.name)]


# The keywords that the mouse_press() handlers of the element classes read
# from the sketchpad when a new element is drawn. These are shown as the
# defaults of a drawing tool; all other properties only apply to elements
# that already exist.
_TOOL_DEFAULT_NAMES = frozenset([
    'color', 'penwidth', 'fill', 'show_if', 'center', 'scale',
    'rotation', 'arrow_head_width', 'arrow_body_width',
    'arrow_body_length', 'font_family', 'font_size', 'font_bold',
    'font_italic', 'html',
])


def _is_tool_default(name):
    return name in _TOOL_DEFAULT_NAMES


class SketchpadInspector(QtWidgets.QWidget):
    """A property inspector for sketchpad elements.

    The inspector shows a single form with one row per property. The rows are
    generated from the property schema of the selection, and are shown in the
    order of that schema.

    Signals
    -------
    property_changed(str, object)
        Emitted when the user changes a property, with the property name and
        the new value.
    """

    property_changed = QtCore.Signal(str, object)

    def __init__(self, *args, **kwargs):
        """Constructor.

        The inspector is instantiated by the uic loader when the sketchpad
        ui is loaded (with a parent widget), and therefore cannot rely on
        receiving the sketchpad widget. The sketchpad widget is attached
        afterwards through attach().

        Parameters
        ----------
        *args, **kwargs
            Passed on to QWidget. For a uic-instantiated inspector, the
            parent widget is passed as the first positional argument.
        """
        # The constructor arguments are passed on unchanged. In particular, the
        # parent (passed by uic) must not be filtered out: without a parent,
        # uic creates a second instance for the splitter, while self.ui refers
        # to this orphaned one, which is therefore never shown.
        super().__init__(*args, **kwargs)
        self.sketchpad_widget = None
        self.sketchpad = None
        self._fields = {}
        self._updating = False
        # The user interface is built in attach(), not here. This widget is
        # constructed by uic while the surrounding ui (the QSplitter) is
        # still being built. Installing a layout on it at that point makes
        # uic lose track of the widget, so that it never becomes a pane of
        # the splitter, and therefore never gets any space.
        self._scroll_area = None
        self._body = None
        self._body_layout = None
        self._placeholder = None
        self._built = False
        # The inspector is not resizable by the user, so its width is fixed.
        # The height is set explicitly as well, by fit_to_content(), because
        # the inspector should not fill the full height of the sketchpad, but
        # only the height that its content needs.
        self.setSizePolicy(QtWidgets.QSizePolicy.Fixed,
                           QtWidgets.QSizePolicy.Fixed)

    def attach(self, sketchpad_widget):
        """Attaches the inspector to a sketchpad widget. This is called by
        the sketchpad widget right after the ui has been loaded.

        Parameters
        ----------
        sketchpad_widget : SketchpadWidget
            The sketchpad widget that this inspector belongs to.
        """
        self.sketchpad_widget = sketchpad_widget
        self.sketchpad = sketchpad_widget.sketchpad
        if not self._built:
            self._build()
        self._placeholder.setText(_('No element selected'))

    def _build(self):
        """Builds the user interface of the inspector. This is done after the
        widget has been constructed and inserted into the splitter by uic,
        because installing a layout during uic construction makes uic lose
        track of the widget (see __init__).
        """
        self._scroll_area = QtWidgets.QScrollArea(self)
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QtWidgets.QFrame.NoFrame)
        self._scroll_area.setMinimumWidth(200)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._scroll_area)
        self._body = QtWidgets.QWidget()
        self._scroll_area.setWidget(self._body)
        self._body_layout = QtWidgets.QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(0)
        # The form holds the property rows. It is created once and filled by
        # show_selection(), show_tool() and show_item_settings().
        self._form = QtWidgets.QGridLayout()
        self._form.setVerticalSpacing(4)
        self._form.setHorizontalSpacing(12)
        self._form.setColumnStretch(1, 1)
        self._form.setColumnMinimumWidth(0, 70)
        self._form_widget = QtWidgets.QWidget()
        self._form_widget.setLayout(self._form)
        self._body_layout.addWidget(self._form_widget)
        # The trailing stretch keeps the form at the top of the scroll area
        # when it is shorter than the viewport. It is the last item of the
        # layout and stays there.
        self._body_layout.addStretch(1)
        self._placeholder = QtWidgets.QLabel(_('No element selected'))
        self._placeholder.setAlignment(QtCore.Qt.AlignHCenter |
                                       QtCore.Qt.AlignTop)
        self._body_layout.addWidget(self._placeholder)
        self._placeholder.hide()
        self._built = True

    @property
    def main_window(self):
        return self.sketchpad_widget.main_window

    @property
    def theme(self):
        return self.sketchpad_widget.theme

    # --- Public API ---------------------------------------------------------

    def show_selection(self, elements):
        """Shows the properties of a selection of elements.

        Parameters
        ----------
        elements : list
            A list of sketchpad elements.
        """
        if not self._built:
            return
        self._clear()
        if not elements:
            self._placeholder.show()
            return
        self._add_rows(common_schema(elements), elements)

    def show_tool(self, element_class):
        """Shows the default properties for a drawing tool, which are applied
        to elements that are drawn with it.

        Parameters
        ----------
        element_class
            An element class.
        """
        if not self._built:
            return
        self._clear()
        self._add_rows(tool_schema(element_class), None)

    def show_item_settings(self):
        """Shows the settings of the sketchpad item itself (as opposed to the
        settings of an element), which is the case when nothing is selected and
        no drawing tool is active."""
        if not self._built:
            return
        self._clear()
        properties = [Property('duration', _('Duration'), str)]
        if isinstance(self.sketchpad, Feedback):
            properties.append(
                Property('reset_variables', _('Reset feedback variables'),
                         bool))
        self._add_rows(properties, None)

    def fit_to_content(self):
        """Gives the inspector a fixed size that fits its content.

        The inspector is not resizable by the user, but its size does depend
        on what it shows, so it is re-fitted whenever the content changes (see
        SketchpadWidget.refresh_inspector).

        The width follows the widest row of the form, so that the fields are
        neither squeezed nor given more space than they need. The height
        follows the content too, but is limited to the height that is
        available in the sketchpad layout, so that a long form scrolls
        vertically instead of pushing the canvas out of the window.
        """
        if not self._built:
            return
        size = self._content_size()
        # The scroll area has a minimum width of its own and does not fit in
        # a narrower inspector, so that minimum is the lower bound. The margin
        # is added to avoid scrollbars when the content is just a bit wider 
        # than the calculation.
        width = max(size.width(), self._scroll_area.minimumWidth()) + 60
        height = max(size.height(), self.minimumHeight()) + 60
        available = self._available_height()
        if available is not None and height > available:
            # The content does not fit, so the inspector is kept at the height
            # that is available, and the scroll area scrolls. The scrollbar
            # takes space from the viewport, so its width is added to the
            # fixed width, so that the form is not squeezed.
            width += self._scroll_area.verticalScrollBar().sizeHint().width()
            height = available
        self.setFixedSize(width, height)
        # The height is limited to what is available, and the width is fixed,
        # so the inspector can never make the sketchpad (and with it the main
        # window) larger than the available space.
        self.updateGeometry()

    def _content_size(self):
        """Returns the size of the content of the inspector.

        The size hint of the body layout cannot be used for this: right after
        the form has been rebuilt, that hint is invalid (QSize(-1, -1)) and it
        stays invalid until the event loop has laid out the new widgets. The
        hints of the form widget are valid immediately though, so the content
        is measured from those. This matches what the layout itself computes
        once it has been activated.

        Returns
        -------
        QtCore.QSize
            The size of the content.
        """
        width = 0
        height = 0
        form = self._form
        margins = form.contentsMargins()
        width += margins.left() + margins.right()
        height += margins.top() + margins.bottom()
        # The size hints of the individual rows are summed, because the hint
        # of the form widget is not valid until the event loop has run.
        for row in range(form.rowCount()):
            row_height = 0
            for column in range(form.columnCount()):
                item = form.itemAtPosition(row, column)
                if item is None:
                    continue
                widget = item.widget()
                if widget is None:
                    continue
                hint = widget.sizeHint()
                if not hint.isValid():
                    hint = widget.minimumSizeHint()
                row_height = max(row_height, hint.height())
                width = max(width, hint.width())
            height += row_height + form.verticalSpacing()
        if form.rowCount() > 0:
            height -= form.verticalSpacing()
        height += form.horizontalSpacing() * 0  # keep spacing symmetric
        width += form.horizontalSpacing() * (form.columnCount() - 1)
        return QtCore.QSize(max(width, 0), max(height, 0))

    def _available_height(self):
        """Returns the height that is available for the inspector, or None if
        the sketchpad widget has not been given a size yet.

        The inspector occupies a single row of the sketchpad layout, which
        spans the full height of the sketchpad widget.
        """
        if self.sketchpad_widget is None:
            return None
        height = self.sketchpad_widget.height()
        return height if height > 0 else None

    def refresh(self):
        """Refreshes the field values from the current selection or tool
        defaults, without rebuilding the form.

        This is used while the user drags or resizes an element, and after a
        property was changed through the inspector, so that the other fields
        stay in sync with the element. The form itself is not rebuilt, because
        the set of properties has not changed and rebuilding would destroy the
        field that the user is editing.
        """
        if self.sketchpad_widget is None or not self._built:
            return
        elements = self.sketchpad_widget.editor.selection
        for name, field in self._fields.items():
            # The field that the user is editing is left alone: rewriting its
            # value (even with identical text) would move the cursor to the
            # end of the field.
            if field.hasFocus():
                continue
            if isinstance(field, FontWidget):
                # The font widget is never refreshed from here: it is driven
                # by the user, and writing back into it while it is emitting
                # font_changed would re-enter its handlers.
                continue
            if elements and name not in elements[0].properties:
                continue
            if elements:
                value = elements[0].properties.get(name)
            elif self.sketchpad_widget.editor.tool is not None:
                value = self._tool_default(name)
            else:
                # Item settings are not refreshed from the selection.
                continue
            self._set_field_value(field, value)

    # --- Form building -----------------------------------------------------

    def _clear(self):
        """Removes all rows from the form."""
        self._fields = {}
        self._placeholder.hide()
        self._form_widget.show()
        while self._form.count():
            item = self._form.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _add_rows(self, properties, elements):
        """Adds one row per property to the form.

        Parameters
        ----------
        properties : list
            A list of Property objects.
        elements : list or None
            The selected elements, or None for tool and item defaults.
        """
        for row, prop in enumerate(properties):
            label = QtWidgets.QLabel(prop.label)
            field = self._create_field(prop)
            # The badge displays the raw value of variably-defined
            # properties (for example [width]) next to the disabled field.
            badge = QtWidgets.QLabel()
            badge.setObjectName('inspector-variable')
            badge.setToolTip(_(
                'This value is defined by a variable and cannot be edited '
                'here. To change it, edit the script of the element.'))
            badge.hide()
            field._variable_badge = badge
            # The value is set only after the badge exists, because setting a
            # variable-defined value shows the badge.
            self._init_field_value(field, prop, elements)
            self._form.addWidget(label, row, 0)
            self._form.addWidget(field, row, 1)
            self._form.addWidget(badge, row, 2)
            if prop.tooltip:
                label.setToolTip(prop.tooltip)
                field.setToolTip(prop.tooltip)
            self._fields[prop.name] = field
        if properties:
            self._placeholder.hide()
            self._form_widget.show()

    def _create_field(self, prop):
        """Creates an editor widget for a property.

        Parameters
        ----------
        prop : Property
            A property.

        Returns
        -------
        QWidget
            The editor widget.
        """
        kind = prop.widget_kind()
        if kind == 'choice':
            field = QtWidgets.QComboBox()
            for label, value in prop.options or []:
                field.addItem(label, value)
            field.currentIndexChanged.connect(self._apply_choice)
        elif kind == 'color':
            field = ColorEdit(self.main_window)
            field.initialize(
                experiment=self.sketchpad.experiment, parent=self)
            # ColorEdit only emits textEdited/ textChanged from apply(), which
            # is triggered by the color dialog and when the line edit is
            # finished (enter, focus out). Programmatic setText() does not
            # emit, so the _updating guard is not strictly needed, but the
            # handler is kept consistent with the other fields.
            field.textEdited.connect(self._apply_str)
        elif kind == 'text':
            field = QtWidgets.QPlainTextEdit()
            field.setFixedHeight(64)
            # The text is applied per keystroke, so that the canvas preview is
            # live. This is safe because apply_property() no longer rebuilds
            # the form (which would destroy the editor mid-typing).
            field.textChanged.connect(self._apply_text)
        elif kind == 'font':
            # The vertical variant fits the narrow inspector pane; the
            # horizontal variant is used in the general-properties tab.
            field = FontWidget(self.main_window)
            field.initialize(experiment=self.sketchpad.experiment, parent=self)
            # The font widget emits one signal for four properties; these are
            # mapped back onto the individual element keywords.
            field.font_changed.connect(self._apply_font)
        elif kind == 'file':
            field = QtWidgets.QWidget()
            layout = QtWidgets.QHBoxLayout(field)
            layout.setContentsMargins(0, 0, 0, 0)
            edit = QtWidgets.QLineEdit()
            edit.editingFinished.connect(self._apply_file)
            button = QtWidgets.QPushButton()
            button.setIcon(self.theme.qicon('document-open'))
            button.setFixedWidth(32)
            layout.addWidget(edit)
            layout.addWidget(button)
            button.clicked.connect(
                lambda checked=False, e=edit: self._pick_file(e))
            field.edit = edit
        elif kind == 'condition':
            field = ConditionalExpression(self.main_window)
            field.verb = 'show'
            field.setValidator(CondValidator(self.main_window,
                                             default='always'))
            field.editingFinished.connect(self._apply_condition)
        elif kind == 'int':
            field = QtWidgets.QSpinBox()
            # Without an explicit minimum, the range must allow negative
            # values, because coordinates are relative to the display center.
            field.setRange(
                int(prop.min) if prop.min is not None else -999999,
                int(prop.max) if prop.max is not None else 999999)
            if prop.suffix:
                field.setSuffix(prop.suffix)
            field.valueChanged.connect(self._apply_int)
        elif kind == 'float':
            field = QtWidgets.QDoubleSpinBox()
            field.setDecimals(2)
            field.setRange(prop.min if prop.min is not None else -999999.,
                           prop.max if prop.max is not None else 999999.)
            if prop.suffix:
                field.setSuffix(prop.suffix)
            field.valueChanged.connect(self._apply_float)
        elif kind == 'bool':
            field = QtWidgets.QCheckBox()
            field.toggled.connect(self._apply_bool)
        else:
            field = QtWidgets.QLineEdit()
            field.editingFinished.connect(self._apply_str)
        return field

    def _init_field_value(self, field, prop, elements):
        """Sets the initial value of a field.

        Parameters
        ----------
        field : QWidget
            The field.
        prop : Property
            The property that the field edits.
        elements : list or None
            The selected elements, or None for tool and item defaults.
        """
        self._updating = True
        try:
            if elements is None:
                # Tool defaults: values are taken from the sketchpad's current
                # tool settings, and fall back to the property default.
                value = self._tool_default(prop.name)
                if value is None:
                    value = '' if prop.widget_kind() == 'str' else None
                if isinstance(field, FontWidget):
                    self._set_font_field(field, None)
                else:
                    self._set_field_value(field, value)
            else:
                value = elements[0].properties.get(prop.name, None)
                if isinstance(field, FontWidget):
                    self._set_font_field(field, elements[0])
                else:
                    self._set_field_value(field, value)
        finally:
            self._updating = False

    def _set_font_field(self, field, element):
        """Sets the font widget to the font of an element, or to the tool
        defaults if no element is given. The widget is updated silently (it
        does not emit font_changed), so that showing a font never writes it
        back.

        Parameters
        ----------
        field : FontWidget
            The font widget.
        element : sketchpad element or None
            The element whose font is shown, or None for the tool defaults.
        """
        def get(name, fallback):
            if element is not None:
                return element.properties.get(name, fallback)
            return self._tool_default(name, fallback)

        size = get('font_size', 18)
        if not isinstance(size, int) or size <= 0:
            size = 18
        field.set_font(
            family=str(get('font_family', 'mono')),
            size=size,
            italic=yes_no_to_bool(get('font_italic', 'no')),
            bold=yes_no_to_bool(get('font_bold', 'no')))
        # A variable-defined value cannot be represented by the widget; the
        # raw values are shown as a tooltip instead.
        variable = [
            name for name in ('font_family', 'font_size', 'font_bold',
                              'font_italic')
            if element is not None and not _is_plain(element.properties.get(name))
        ]
        if variable:
            field.setToolTip(_('Variably defined: %s') % ', '.join(variable))
        else:
            field.setToolTip('')

    def _tool_default(self, name, fallback=None):
        """Returns the current tool default for a property name, or fallback if
        there is no default for it."""
        getter = 'current_%s' % name
        fnc = getattr(self.sketchpad_widget, getter, None)
        if fnc is not None:
            try:
                return fnc()
            except Exception:
                return fallback
        return fallback

    def _set_field_value(self, field, value):
        """Sets the value of a field, without emitting a change."""
        self._updating = True
        try:
            if isinstance(field, QtWidgets.QSpinBox):
                if _is_numeric(value):
                    field.setValue(int(value))
                    field.setEnabled(True)
                    _clear_variable(field)
                else:
                    field.setValue(0)
                    field.setEnabled(False)
                    _mark_variable(field, value)
            elif isinstance(field, QtWidgets.QDoubleSpinBox):
                if _is_numeric(value):
                    field.setValue(float(value))
                    field.setEnabled(True)
                    _clear_variable(field)
                else:
                    field.setValue(0.)
                    field.setEnabled(False)
                    _mark_variable(field, value)
            elif isinstance(field, QtWidgets.QComboBox):
                index = _combo_index(field, value)
                if index is None:
                    field.setCurrentIndex(-1)
                    field.setEnabled(False)
                    _mark_variable(field, value)
                else:
                    field.setCurrentIndex(index)
                    field.setEnabled(True)
                    _clear_variable(field)
            elif isinstance(field, QtWidgets.QCheckBox):
                field.setChecked(_is_truthy(value))
                field.setEnabled(value is not None)
            elif isinstance(field, ColorEdit):
                field.setText('' if value is None else str(value))
            elif isinstance(field, QtWidgets.QPlainTextEdit):
                text = '' if value is None else str(value)
                field.setPlainText(text.replace('<br />', '\n'))
            elif isinstance(field, FontWidget):
                # The font widget represents four properties at once (family,
                # size, bold, italic), which are set together through
                # set_font() by the font_family field (see refresh()).
                pass
            elif hasattr(field, 'edit') and isinstance(field.edit,
                                                        QtWidgets.QLineEdit):
                field.edit.setText('' if value is None else str(value))
            elif isinstance(field, QtWidgets.QLineEdit):
                if value is not None:
                    field.setText(str(value))
        finally:
            self._updating = False

    # --- Change handlers ----------------------------------------------------

    def _changed(self, name, value):
        """Emits a property change, unless the change was caused by the
        inspector itself updating a field."""
        if self._updating:
            return
        self.property_changed.emit(name, value)
        
    def _apply_choice(self, index):
        name = self._name_of(self.sender())
        if name:
            self._changed(name, self.sender().itemData(index))

    def _apply_int(self, value):
        name = self._name_of(self.sender())
        if name:
            self._changed(name, int(value))

    def _apply_float(self, value):
        name = self._name_of(self.sender())
        if name:
            self._changed(name, float(value))

    def _apply_bool(self, value):
        name = self._name_of(self.sender())
        if name:
            self._changed(name, bool(value))

    def _apply_str(self):
        if self._updating:
            return
        name = self._name_of(self.sender())
        if name:
            self._changed(name, self.sender().text())

    def _apply_text(self):
        name = self._name_of(self.sender())
        if not name or self._updating:
            return
        text = self.sender().toPlainText()
        # Newlines are stored as <br /> in the element script, and quotes are
        # not allowed in element scripts.
        text = text.replace('\r\n', '\n').replace('\n', '<br />')
        text = text.replace('"', '')
        self._changed(name, text)

    def _apply_file(self):
        field = self.sender().parentWidget()
        name = self._name_of(field)
        if name and not self._updating:
            self._changed(name, self.sender().text())

    def _apply_font(self, family, size, italic, bold):
        """Applies a font change. The font widget only represents the family,
        size, bold, and italic keywords; these are mapped back onto the
        individual element keywords, and applied together in one pass so that
        the canvas is redrawn (and recorded in the undo history) only once."""
        if self._updating:
            return
        changes = {
            'font_family': str(family),
            'font_size': int(size) if size >= 0 else None,
            'font_bold': bold,
            'font_italic': italic
        }
        # Only the keywords that actually changed are applied. The widget
        # always reports all four, but an unchanged value must not be
        # written: it may be variable-defined ([size]), which the widget
        # cannot represent and would otherwise overwrite.
        elements = self.sketchpad_widget.editor.selection
        for name in list(changes):
            value = changes[name]
            if value is None:
                del changes[name]
                continue
            if elements and name in elements[0].properties:
                current = elements[0].properties[name]
                if not _is_plain(current) or \
                        _same_value(current, value):
                    # Variable-defined, or unchanged
                    del changes[name]
        for name, value in changes.items():
            self._changed(name, value)

    def _apply_condition(self):
        name = self._name_of(self.sender())
        if name:
            self._changed(name, self.sender().text())

    def _name_of(self, widget):
        """Returns the property name that a widget edits."""
        for name, field in self._fields.items():
            if field is widget or \
                    (hasattr(field, 'edit') and field.edit is widget):
                return name
        return None

    def _pick_file(self, edit):
        """Lets the user pick a file from the pool or from disk."""
        from libqtopensesame.widgets import pool_widget

        _file = pool_widget.select_from_pool(
            self.main_window, parent=self.sketchpad_widget)
        if not _file:
            return
        edit.setText(_file)
        name = self._name_of(self.sender())
        if name:
            self._changed(name, _file)


def _mark_variable(field, value):
    """Marks a field as variable-defined.

    A value such as [width] cannot be represented by a numeric widget. The
    field is disabled and its tooltip shows the raw value, so that the user
    understands why the field cannot be edited.

    Parameters
    ----------
    field : QWidget
        The field widget.
    value
        The raw, variable-defined value.
    """
    if value is None:
        field.setToolTip(_('The value is not defined'))
        return
    field.setToolTip(_('Variably defined: %s') % value)
    badge = getattr(field, '_variable_badge', None)
    if badge is not None:
        badge.setText(str(value))
        badge.show()


def _clear_variable(field):
    """Clears the variable marker of a field, so that it looks normal again.

    Parameters
    ----------
    field : QWidget
        The field widget.
    """
    field.setToolTip('')
    badge = getattr(field, '_variable_badge', None)
    if badge is not None:
        badge.hide()


def _is_numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_plain(value):
    """Indicates whether a value is a plain (not variably defined) font
    property: a string without variable references, a number, or a yes/ no
    value."""
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return True
    return isinstance(value, str) and '[' not in value


def _same_value(old, new):
    """Indicates whether an element property value is equivalent to a value
    that the inspector is about to write. The script stores booleans as yes/
    no strings, but older experiments may contain Python booleans, and
    numbers may be stored as strings."""
    # Both values may be a bool or a yes/ no string ('no' is a trueish
    # string, so truthiness alone is not enough)
    if isinstance(old, (bool, str)) and str(old).lower() in ('yes', 'no', 'true', 'false') \
            or isinstance(new, bool):
        return _is_truthy(old) == _is_truthy(new)
    if _is_numeric(old) or _is_numeric(new):
        try:
            return float(old) == float(new)
        except (TypeError, ValueError):
            return False
    return str(old) == str(new)


def _is_truthy(value):
    if isinstance(value, str):
        return value in ('yes', '1', 'True')
    return bool(value)


def _combo_index(combobox, value):
    """Returns the index of a value in a combobox, or None."""
    for i in range(combobox.count()):
        if str(combobox.itemData(i)) == str(value):
            return i
    return None


# Alias for backwards compatibility
sketchpad_inspector = SketchpadInspector
