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
from libopensesame.encoding import safe_decode
import os
import mimetypes
import textwrap
from qtpy import QtGui, QtCore, QtWidgets
from openexp import resources
from libopensesame.oslogging import oslogger
from libqtopensesame.widgets.item_view_button import item_view_button
from libqtopensesame.widgets.tree_item_item import tree_item_item
from libqtopensesame.widgets.qtitem_splitter import qtitem_splitter
from libqtopensesame.widgets import header_widget
from libqtopensesame.widgets.color_edit import ColorEdit
from libqtopensesame._input.pool_select import pool_select
from libqtopensesame._input.conditional_expression import ConditionalExpression
from libqtopensesame.misc.translate import translation_context
_ = translation_context('qtitem', category='core')


def requires_init(fnc):
    """A decorator that makes sure that an item's controls are initialized
    before a function is called.
    """
    def inner(self, *args, **kwargs):

        if self.container_widget is None:
            self.init_edit_widget()
        return fnc(self, *args, **kwargs)

    return inner


def wait_cursor(fnc):
    """A decorator that shows a waiting cursor during the function"""
    def inner(self, *args, **kwargs):

        if self.main_window.is_busy():
            return fnc(self, *args, **kwargs)
        self.main_window.set_busy(True)
        retval = fnc(self, *args, **kwargs)
        self.main_window.set_busy(False)
        return retval

    return inner


class QtItem:
    """Base class for the GUI controls of items, both built-in items and
    plugins.
    
    Parameters
    ----------
    plugin_file
        The location of the plugin script file, or None for built-in items.
        If a plugin file is specified, the plugin's help files, translation
        and icon are registered.
    """
    
    initial_view = 'controls'
    label_align = 'right'
    help_url = None
    lazy_init = True
    # Reference documentation for tools that edit items. OpenSesame script
    # examples are unindented item bodies without a `define` line; documents
    # can also contain explanatory text and API guides. None means that no
    # document is available. Items and plugins can override this attribute.
    reference_doc = None

    def __init__(self, plugin_file=None):
        """Constructor"""
        
        # Plugin-specific initialization. This needs to happen before the
        # controls are initialized below, because the controls (through the
        # header icon) depend on the icon that is set here.
        if plugin_file is not None:
            # These lines makes sure that the icons and help file are
            # recognized
            self.plugin_folder = os.path.dirname(plugin_file)
            for ext in ['.html', '.md']:
                basename = self.item_type + ext
                path = os.path.join(self.plugin_folder, 'locale',
                                    self.main_window._locale, basename)
                if os.path.exists(path):
                    resources[basename] = path
                    continue
                path = os.path.join(self.plugin_folder, basename)
                if os.path.exists(path):
                    resources[basename] = path
            # Install a translation file if there is one. Most plugins have
            # their translations as part of the OpenSesame main translations.
            # However, separate plugins can bring their own translation.
            # We search both resources/locale and locale for qm translation
            # files.
            qm_path = os.path.join(
                self.plugin_folder, 'resources', 'locale',
                f'{self.main_window.locale}.qm')
            if not os.path.exists(qm_path):
                qm_path = os.path.join(
                    self.plugin_folder, 'locale',
                    f'{self.main_window.locale}.qm')
            if os.path.exists(qm_path):
                if self.main_window.translators:
                    oslogger.info(f'installing translator {qm_path}')
                    self._translator = self.main_window.translators.pop()
                    self._translator.load(qm_path)
                    QtCore.QCoreApplication.installTranslator(self._translator)
                else:
                    oslogger.warning('no translators objects available')
            self.init_item_icon()
        else:
            self.qicon = None
        self.lock = False
        # The auto-widgets are stored in name -> (var, widget) dictionaries
        self.auto_line_edit = {}
        self.auto_combobox = {}
        self.auto_spinbox = {}
        self.auto_slider = {}
        self.auto_editor = {}
        self.auto_checkbox = {}
        # Lazy initialization means that the control widgets are initialized
        # only when they are shown for the first time. This dramatically speeds
        # up opening of files. However, with some items this is not currently
        # possible, because their widgets are also referred when they are not
        # shown. Currently this means the inline_script.
        if self.lazy_init:
            self.container_widget = None
        else:
            self.init_edit_widget()
        self._dirty = False
        self._shown = False
        self.maximized = False
        self.set_validator()
        oslogger.debug('created %s' % self.name)
        self.cached_script = self.to_string()
        
    @property
    def plugin_attribute(self):
        return self.plugin_manager[self.item_type].attribute
        
    @property
    def main_window(self):
        return self.experiment.main_window

    @property
    def overview_area(self):
        return self.experiment.main_window.ui.itemtree

    @property
    def theme(self):
        return self.experiment.main_window.theme

    @property
    def tabwidget(self):
        return self.experiment.main_window.tabwidget

    @property
    def extension_manager(self):
        return self.experiment.main_window.extension_manager

    @property
    def default_description(self):
        return _('Default description')

    def open_tab(self, select_in_tree=True, **kwargs):
        """Opens the tab if it wasn't yet open, and switches to it."""
        unsaved = self.main_window.unsaved_changes
        self.tabwidget.add(self.widget(), self.item_icon(), self.name)
        self.main_window.set_unsaved(unsaved)
        if select_in_tree:
            self.experiment.main_window.ui.itemtree.select_item(
                self.name,
                open_tab=False
            )

    def close_tab(self):
        """Closes the tab if it was open."""
        self.tabwidget.remove(self.widget())

    def set_focus(self):
        """Gives focus to the most important widget."""
        if hasattr(self, 'focus_widget') and self.focus_widget is not None:
            self.focus_widget.setFocus()

    def set_focus_widget(self, widget, override=False):
        """Sets the widget that receives focus when the tab is opened.

        Parameters
        ----------
        widget : QWidget, NoneType
            The widget to receive focus or `None` to reset.
        override : bool, optional
            Indicates whether the focus widget should be changed if there
            already is a focus widget.
        """
        if override or not hasattr(self, 'focus_widget') or \
                self.focus_widget is None:
            self.focus_widget = widget

    def update_item_icon(self):
        """Updates the item icon."""
        self.tabwidget.set_icon(self.widget(), self.item_icon())
        self.experiment.items.set_icon(self.name, self.item_icon())
        self.header_item_icon.setPixmap(
            self.theme.qpixmap(self.item_icon(), 32))

    def init_item_icon(self):
        """Builds the item icon from the icon specified by the plugin, which
        is either a theme icon or a pair of png files (small and large).
        """

        # If the icon is not a file, then it corresponds to a theme icon
        icon = self.plugin_manager[self.item_type].icon
        if not os.path.isfile(icon):
            self.qicon = self.theme.qicon(icon)
            return
        # Otherwise it is specified through two pngs, one for small and one for
        # large
        icon_large = self.plugin_manager[self.item_type].icon_large
        self.qicon = QtGui.QIcon()
        self.qicon.addFile(icon, QtCore.QSize(16, 16))
        self.qicon.addFile(icon_large, QtCore.QSize(32, 32))

    def item_icon(self):
        """
        returns:
                desc:	The name of the item icon or a QIcon.
                type:	unicode, QIcon
        """
        if self.qicon is not None:
            return self.qicon
        return self.item_type

    def show_tab(self):
        """Is called when the tab becomes visible, and updated the contents."""
        # The first time that the tab is shown, the view is determined. For
        # the controls view, nothing needs to be done, because this is the
        # default view after initialization.
        if not self._shown:
            self._shown = True
            self.main_window.ui.itemtree.inhibit_drag = True
            oslogger.debug('Invalid initial_view: %s' % self.initial_view)
            if self.initial_view == 'script':
                self.set_view_script()
            elif self.initial_view == 'split':
                self.set_view_split()
            elif self.initial_view != 'controls':
                oslogger.warning('Invalid initial_view: %s' %
                                 self.initial_view)
        self.extension_manager.fire('prepare_open_item', name=self.name)
        self.update_script()
        self.edit_widget()
        self.main_window.ui.itemtree.select_item(self.name, open_tab=False)
        self.extension_manager.fire('open_item', name=self.name)

    @requires_init
    def widget(self):
        """
        returns:
                desc:	The widget that is added to the tabwidget.
                type:	QWidget
        """
        return self.container_widget

    def init_edit_widget(self, stretch=True):
        """Builds the UI.

        Parameters
        ----------
        stretch : bool, optional
            Indicates whether a vertical stretch should be added to the bottom
            of the controls. This is necessary if the controls don't expand.
        """
        oslogger.debug('initializing controls for {}'.format(self.name))
        # Header widget
        self.header = header_widget.header_widget(self)
        self.header_hbox = QtWidgets.QHBoxLayout()
        self.header_item_icon = self.theme.qlabel(self.item_icon())
        self.header_hbox.addWidget(self.header_item_icon)
        self.header_hbox.addWidget(self.header)
        self.header_hbox.setContentsMargins(0, 0, 0, 0)
        self.header_hbox.setSpacing(12)
        # Maximize button
        self.button_toggle_maximize = QtWidgets.QPushButton(
            self.theme.qicon('view-fullscreen'), '')
        self.button_toggle_maximize.setToolTip(_('Toggle pop-out'))
        self.button_toggle_maximize.setIconSize(QtCore.QSize(16, 16))
        self.button_toggle_maximize.clicked.connect(self.toggle_maximize)
        self.header_hbox.addWidget(self.button_toggle_maximize)
        # View button
        self.button_view = item_view_button(self)
        self.header_hbox.addWidget(self.button_view)
        # Help button
        self.button_help = QtWidgets.QPushButton(
            self.theme.qicon("help"), "")
        self.button_help.setToolTip(
            _("Tell me more about the %s item") % self.item_type)
        self.button_help.setIconSize(QtCore.QSize(16, 16))
        self.button_help.clicked.connect(self.open_help_tab)
        self.header_hbox.addWidget(self.button_help)
        self.header_widget = QtWidgets.QWidget()
        self.header_widget.setLayout(self.header_hbox)
        # The edit_grid is the layout that contains the actual controls for the
        # items.
        self.edit_grid = QtWidgets.QFormLayout()
        if self.label_align == 'right':
            self.edit_grid.setLabelAlignment(QtCore.Qt.AlignRight)
        self.edit_grid.setFieldGrowthPolicy(
            QtWidgets.QFormLayout.FieldsStayAtSizeHint)
        self.edit_grid.setContentsMargins(0, 0, 0, 0)
        self.edit_grid.setVerticalSpacing(6)
        self.edit_grid.setHorizontalSpacing(12)
        self.edit_grid_widget = QtWidgets.QWidget()
        self.edit_grid_widget.setLayout(self.edit_grid)
        # The edit_vbox contains the edit_grid and the header widget
        self.edit_vbox = QtWidgets.QVBoxLayout()
        self.edit_vbox.addWidget(self.edit_grid_widget)
        self.edit_vbox.setContentsMargins(0, 0, 0, 0)
        self.edit_vbox.setSpacing(12)
        if stretch:
            self.edit_vbox.addStretch()
        self._edit_widget = QtWidgets.QWidget()
        self._edit_widget.setWindowIcon(self.theme.qicon(self.item_type))
        self._edit_widget.setLayout(self.edit_vbox)
        # The script widget is not initialized yet, to improve performance.
        # This will happen only when the script is shown.
        self._script_widget = None
        self._script_frame = QtWidgets.QWidget()
        # The container_widget is the top-level widget that is actually
        # inserted into the tab widget.
        self.splitter = qtitem_splitter(self)
        self.set_view_controls()
        self.splitter.splitterMoved.connect(self.splitter_moved)
        self.container_vbox = QtWidgets.QVBoxLayout()
        self.container_vbox.setContentsMargins(12, 12, 12, 12)
        self.container_vbox.setSpacing(18)
        self.container_vbox.addWidget(self.header_widget)
        self.container_vbox.addWidget(self.splitter)
        self.container_widget = QtWidgets.QWidget()
        self.container_widget.setLayout(self.container_vbox)
        self.container_widget.on_activate = self.show_tab
        self.container_widget.__item__ = self.name

    @wait_cursor
    def init_script_widget(self):

        from pyqt_code_editor.code_editors import create_editor

        oslogger.debug('initializing script widget for {}'.format(self.name))
        self._script_widget = create_editor(language='opensesame', parent=self.main_window)
        self._script_widget.focusOutEvent = self._script_focus_out
        self._script_button = QtWidgets.QPushButton(
            self.theme.qicon('dialog-apply'),
            _('Apply')
        )
        self._script_button.is_apply_button = True
        self._script_button.clicked.connect(
            self.apply_script_changes_and_switch_view
        )
        self._script_button_layout = QtWidgets.QHBoxLayout()
        self._script_button_layout.setContentsMargins(0, 0, 0, 0)
        self._script_button_layout.addStretch()
        self._script_button_layout.addWidget(self._script_button)
        self._script_button_widget = QtWidgets.QWidget()
        self._script_button_widget.setLayout(self._script_button_layout)
        self._script_layout = QtWidgets.QVBoxLayout()
        self._script_layout.addWidget(self._script_button_widget)
        self._script_layout.addWidget(self._script_widget)
        self._script_layout.setAlignment(QtCore.Qt.AlignRight)
        self._script_layout.setContentsMargins(0, 12, 0, 0)
        self._script_layout.setSpacing(12)
        self._script_frame.setLayout(self._script_layout)
        self.update_script(use_cache=False)

    def _script_focus_out(self, event):
        """Is called when the script editor loses focus, so that changes can
        be applied.

        Parameters
        ----------
        event
            a QFocusEvent
        """
        # When the apply button is pressed, the script is also applied. But this
        # also triggers a focusOutEvent. Hence, this check avoids applying the
        # script twice.
        w = self.main_window.focusWidget()
        if (
                not isinstance(w, QtWidgets.QPushButton) or
                not hasattr(w, 'is_apply_button')
        ):
            self.apply_script_changes()

    def splitter_moved(self, pos, index):
        """Is called when the splitter handle is manually moved.

        Parameters
        ----------
        pos : int
            The splitter-handle position.
        index : int
            The index of the splitter handle. Since there is only one handle,
            this is always 0.
        """
        sizes = self.splitter.sizes()
        self.edit_size = sizes[0]
        self.script_size = sizes[1]
        if self.script_size == 0:
            self.button_view.set_view_icon('controls')
        elif self.edit_size == 0:
            self.button_view.set_view_icon('script')
        else:
            self.button_view.set_view_icon('split')

    def set_view_controls(self):
        """Puts the splitter in control view."""
        self.splitter.setSizes([self.splitter.width(), 0])
        self.button_view.set_view_icon('controls')

    def set_view_script(self):
        """Puts the splitter in script view."""
        if self._script_widget is None:
            self.init_script_widget()
        self.splitter.setSizes([0, self.splitter.width()])
        self.button_view.set_view_icon('script')

    def set_view_split(self):
        """Puts the splitter in split view."""
        if self._script_widget is None:
            self.init_script_widget()
        width = self.splitter.width() // 2
        self.splitter.setSizes([width, width])
        self.button_view.set_view_icon('split')

    def update(self):
        """Updates both the script and the controls."""
        # Items are updated when they are shown in a tab, or as a maximized
        # window, or in a dockwidget. If items are not shown, we don't need to
        # update them, thus improving performance.
        if (
                not self.maximized and
                not self.extension_manager.provide(
                    'item_in_dockwidget',
                    name=self.name
                ) and
                self.tabwidget.current_item() != self.name
        ):
            return False
        self.update_script()
        self.edit_widget()
        return True

    def update_script(self, use_cache=True):
        """Regenerates the script and updates the script widget."""
        script = self.to_string()
        if use_cache and self.cached_script == script:
            return  # nothing changed
        self.cached_script = script
        # Normally, the script starts with a 'define' line and is indented by
        # a tab. We want to undo this, and present only unindented content.
        script = script[script.find('\t'):]
        script = textwrap.dedent(script)
        self.main_window.set_unsaved()
        if self._script_widget is not None:
            self._script_widget.setPlainText(script)
        self.extension_manager.fire('change_item', name=self.name)

    def edit_widget(self):
        """This function updates the controls based on the item state."""
        self.auto_edit_widget()
        self.header.refresh()

    def apply_edit_changes(self):
        """Applies changes to the graphical controls."""
        self.auto_apply_edit_changes()
        self.update_script()
        self.set_clean()
        return True

    def apply_script_changes(self):
        """Applies changes to the script."""
        if not self.validate_script():
            self.set_view_script()
            return
        new_script = self._script_widget.toPlainText()
        old_script = self.to_string()
        self.from_string(new_script)
        if old_script != new_script:
            self.main_window.set_unsaved()
            self.cached_script = new_script
        self.edit_widget()

    def apply_script_changes_and_switch_view(self):
        """Applies changes to the script if possible. If so, switches to the
        controls view.
        """
        if not self.validate_script():
            self.set_view_script()
            return
        self.apply_script_changes()
        self.set_view_controls()

    def validate_script(self):
        """Checks whether the script is syntactically valid. If not, the
        offending line is highlighted if QProgEdit supports setInvalid().

        Returns
        -------
        bool
        """
        script = self._script_widget.toPlainText()
        # First create a dummy item to see if the string can be parsed.
        try:
            self.validator(self.name, self.experiment, script)
            return True
        except Exception as e:
            # If an error occurs, we first parse the first line, then the first
            # and second, and so on, until we find the error.
            l = script.split('\n')
            for line_nr, line in enumerate(l):
                test_script = '\n'.join(l[:line_nr])
                try:
                    self.validator(self.name, self.experiment, test_script)
                except Exception as e_:
                    # Use QTextCursor to select the offending line
                    cursor = self._script_widget.textCursor()
                    cursor.movePosition(cursor.Start)
                    for i in range(line_nr - 1):
                        cursor.movePosition(cursor.Down)
                    cursor.movePosition(cursor.StartOfLine)
                    cursor.movePosition(cursor.EndOfLine, cursor.KeepAnchor)
                    self._script_widget.setTextCursor(cursor)
                    break
            self.extension_manager.fire(
                'notify',
                message=str(e),
                category='warning',
                always_show=True,
                timeout=None
            )
            return False

    def set_validator(self):
        """Sets the validator class, that is, the class that is used to parse
        scripts to see if they are syntactically correct. Currently, we use the
        class that defines from_string().
        """
        import inspect
        meth = self.from_string
        for cls in inspect.getmro(self.__class__):
            if meth.__name__ in cls.__dict__:
                break
        oslogger.debug('validator: %s' % cls)
        self.validator = cls

    def rename(self, from_name, to_name):
        """Handles renaming of an item (not necessarily the current item).

        Parameters
        ----------
        from_name : unicode
            The old item name.
        to_name : unicode
            The new item name
        """
        if self.name != from_name:
            return
        self.name = to_name
        if self.container_widget is None:
            return
        self.container_widget.__item__ = self.name
        self.header.set_name(to_name)
        index = self.tabwidget.indexOf(self.widget())
        if index is not None:
            self.tabwidget.setTabText(index, to_name)

    def open_help_tab(self):
        """Opens a help tab."""
        if self.help_url is None:
            self.tabwidget.open_help(self.item_type)
        else:
            self.tabwidget.open_osdoc(self.help_url)

    def toggle_maximize(self):
        """Toggles edit-widget maximization."""
        if not self.maximized:
            # Always ignore close events. This is necessary, because otherwise
            # the pop-out widget can be closed without re-enabling the main
            # window.
            self.main_window.block_close_event = True
            self.container_widget.closeEvent = lambda e: e.ignore()
            self.container_widget.setParent(None)
            self.container_widget.setWindowFlags(
                QtCore.Qt.WindowStaysOnTopHint |
                QtCore.Qt.WindowMaximizeButtonHint |
                QtCore.Qt.CustomizeWindowHint)
            self.container_widget.showMaximized()
            self.container_widget.show()
            self.button_toggle_maximize.setIcon(
                self.theme.qicon('view-restore'))
        else:
            self.main_window.block_close_event = False
            self.container_widget.setParent(self.main_window)
            self.open_tab()
            self.button_toggle_maximize.setIcon(
                self.theme.qicon('view-fullscreen'))
        self.maximized = not self.maximized
        self.button_help.setDisabled(self.maximized)
        self.main_window.setDisabled(self.maximized)

    def delete(self, item_name, item_parent=None, index=None):
        """Is called when an item is deleted (not necessarily the current
        one).

        Parameters
        ----------
        item_name : str
            The name of the item to be deleted.
        item_parent : str, optional
            The name of the parent item.
        index : int, optional
            The index of the item in the parent.
        """
        pass

    def build_item_tree(
            self,
            toplevel=None,
            items=[],
            max_depth=-1,
            extra_info=None
    ):
        """Constructs an item tree.

        Parameters
        ----------
        toplevel : tree_base_item, optional
            The toplevel widget.
        items    A list of item names that have already been added, to prevent
            recursion.

        Returns
        -------
        tree_item_item
        """
        widget = tree_item_item(self, extra_info=extra_info)
        items.append(self.name)
        if toplevel is not None:
            toplevel.addChild(widget)
        return widget

    def parents(self):
        """
        returns:
                desc:	A list of all parents (names) of the current item.
                type:	list
        """
        l = [self.name]
        for item in self.experiment.items:
            if self.experiment.items[item].is_child_item(self.name):
                l.append(item)
        return l

    def get_ready(self):
        """Applies pending changes to the controls, such as changes that have
        been made to the script or to an editor control.

        Returns
        -------
        bool
            True if some action has been taken, False if nothing was done.
        """
        for var, editor in self.auto_editor.items():
            if editor.document().isModified():
                oslogger.debug('applying pending editor changes')
                self.apply_edit_changes()
                return True
        if self._dirty:
            self.apply_edit_changes()
            return True
        return False

    def auto_edit_widget(self):
        """Updates the GUI controls based on the auto-widgets.

        Items that need to adjust control states, for example to disable a
        control based on the value of another control, should override this
        method, call ``super().auto_edit_widget()`` first, and then adjust the
        control states. The automatic update may enable controls when their
        values can be represented in the GUI.
        """
        for var, edit in self.auto_line_edit.items():
            if isinstance(var, int):
                continue
            if var in self.var:
                val = safe_decode(self.var.get(var, _eval=False))
            else:
                val = ''
            if val != edit.text():
                edit.setText(val)

        for var, combobox in self.auto_combobox.items():
            if isinstance(var, int):
                continue
            val = self.var.get(var, _eval=False, default='')
            i = combobox.findText(safe_decode(val))
            # Set the combobox to the select item
            if i >= 0:
                if i != combobox.currentIndex() or not combobox.isEnabled():
                    combobox.setDisabled(False)
                    combobox.setCurrentIndex(i)
            # If no value was specified, set the combobox to a blank item
            elif val == '':
                if combobox.currentIndex() >= 0 or not combobox.isEnabled():
                    combobox.setDisabled(False)
                    combobox.setCurrentIndex(-1)
            # If an unknown value has been specified, notify the user
            else:
                if combobox.isEnabled():
                    combobox.setDisabled(True)
                    self.extension_manager.fire(
                        'notify',
                        message=_('"%s" is set to a variable or unknown '
                                  'value and can only be edited through '
                                  'the script.') % var, category='info')

        for var, spinbox in list(self.auto_spinbox.items()) \
                + list(self.auto_slider.items()):
            if isinstance(var, int):
                continue
            if var in self.var:
                val = self.var.get(var, _eval=False)
                if type(val) in (float, int):
                    if spinbox.value() == val and spinbox.isEnabled():
                        continue
                    spinbox.setDisabled(False)
                    try:
                        spinbox.setValue(val)
                    except Exception as e:
                        self.main_window.notify(
                            _("Failed to set control '%s': %s") % (var, e))
                else:
                    if not spinbox.isEnabled():
                        continue
                    spinbox.setDisabled(True)
                    self.extension_manager.fire(
                        'notify',
                        message=_('"%s" is defined using variables and can '
                                  'only be edited through the script.') % var,
                        category='info')

        for var, checkbox in self.auto_checkbox.items():
            if isinstance(var, int):
                continue
            if var in self.var:
                val = self.var.get(var, _eval=False)
                if val in ['yes', 'no']:
                    checkbox.setDisabled(False)
                    checked = val == 'yes'
                    if checked != checkbox.isChecked():
                        checkbox.setChecked(checked)
                else:
                    checkbox.setDisabled(True)
                    self.extension_manager.fire(
                        'notify',
                        message=_('"%s" is defined using variables or has an '
                                  'invalid value, and can only be edited '
                                  'through the script.') % var,
                        category='info')

        for var, editor in self.auto_editor.items():
            if isinstance(var, int):
                continue
            val = safe_decode(self.var.get(var, _eval=False, default=''))
            if val != editor.toPlainText():
                editor.setPlainText(val)

    def auto_apply_edit_changes(self):
        """Applies the auto-widget controls."""
        for var, edit in self.auto_line_edit.items():
            if isinstance(var, int):
                continue
            if edit.isEnabled() and isinstance(var, str):
                val = edit.text().strip()
                if val:
                    self.var.set(var, val)
                    continue
                # If no text was entered, we use a default if available ...
                if hasattr(edit, 'default'):
                    self.var.set(var, edit.default)
                    continue
                # ... or unset the variable if no default is available.
                self.var.unset(var)

        for var, combobox in self.auto_combobox.items():
            if isinstance(var, int):
                continue
            if combobox.isEnabled() and isinstance(var, str):
                self.var.set(var, combobox.currentText())

        for var, spinbox in self.auto_spinbox.items():
            if isinstance(var, int):
                continue
            if spinbox.isEnabled() and isinstance(var, str):
                self.var.set(var, spinbox.value())

        for var, slider in self.auto_slider.items():
            if isinstance(var, int):
                continue
            if slider.isEnabled() and isinstance(var, str):
                self.var.set(var, slider.value())

        for var, checkbox in self.auto_checkbox.items():
            if isinstance(var, int):
                continue
            if checkbox.isEnabled() and isinstance(var, str):
                val = 'yes' if checkbox.isChecked() else 'no'
                self.var.set(var, val)

        for var, editor in self.auto_editor.items():
            if isinstance(var, int):
                continue
            if isinstance(var, str):
                self.var.set(var, editor.toPlainText())
        return True

    def auto_add_widget(self, widget, var=None, apply_func=None):
        """Adds a widget to the list of auto-widgets.

        Parameters
        ----------
        widget : QWidget
        var, optional
            The name of the experimental variable to be linked to the widget,
            or None to use an automatically chosen name.
        type"""
        # Use the object id as a fallback name
        if var is None:
            var = id(widget)
        if apply_func is None:
            apply_func = self.apply_edit_changes
        self.set_focus_widget(widget)
        if (
                isinstance(widget, QtWidgets.QSpinBox) or
                isinstance(widget, QtWidgets.QDoubleSpinBox)
        ):
            widget.editingFinished.connect(apply_func)
            widget.valueChanged.connect(self.set_dirty)
            self.auto_spinbox[var] = widget
        elif isinstance(widget, QtWidgets.QComboBox):
            widget.activated.connect(apply_func)
            self.auto_combobox[var] = widget
        elif (
                isinstance(widget, QtWidgets.QSlider) or
                isinstance(widget, QtWidgets.QDial)
        ):
            widget.valueChanged.connect(apply_func)
            self.auto_slider[var] = widget
        elif (
                isinstance(widget, QtWidgets.QLineEdit) or
                isinstance(widget, pool_select)
        ):
            widget.editingFinished.connect(apply_func)
            widget.textEdited.connect(self.set_dirty)
            self.auto_line_edit[var] = widget
        elif isinstance(widget, QtWidgets.QCheckBox):
            widget.clicked.connect(apply_func)
            self.auto_checkbox[var] = widget
        else:
            raise TypeError("Cannot auto-add widget of type %s" % widget)

    def add_control(self, label, widget, tooltip=None, min_width=200,
                    info=None):
        """Adds a generic control QWidget.

        Parameters
        ----------
        label
            A text label.
        widget
            A QWidget.
        tooltip, optional
            A tooltip text.
        min_width, optional
            A minimum width for the widget.
        info, optional
            Additional info, to be presented to the right of the control.
        """
        if tooltip is not None:
            try:
                widget.setToolTip(tooltip)
            except:
                pass
        if isinstance(min_width, int):
            widget.setMinimumWidth(min_width)
        row = self.edit_grid.rowCount()
        label = QtWidgets.QLabel(label)
        label.setAlignment(self.edit_grid.labelAlignment())
        if info is None:
            self.edit_grid.insertRow(row, label, widget)
        else:
            hbox = QtWidgets.QHBoxLayout()
            hbox.setContentsMargins(0, 0, 0, 0)
            hbox.setSpacing(12)
            hbox.addWidget(widget)
            info = QtWidgets.QLabel(info)
            info.setObjectName('control-info')
            hbox.addWidget(info)
            container = QtWidgets.QWidget()
            container.setLayout(hbox)
            self.edit_grid.insertRow(row, label, container)
        self.set_focus_widget(widget)

    def add_line_edit_control(self, var, label, validator=None, **kwdict):
        """Adds a QLineEdit control that is linked to a variable.

        Parameters
        ----------
        var
            The associated variable.
        label
            The label text.
        validator, optional
            A validator object.
        **kwdict : dict
            A keyword dict to be passed on to add_control().


        Returns
        -------
        A QLineEdit widget.
        """
        edit = QtWidgets.QLineEdit()
        edit.editingFinished.connect(self.apply_edit_changes)
        edit.textEdited.connect(self.set_dirty)
        edit.setMinimumWidth(200)
        if validator is not None:
            edit.setValidator(validator)
        self.add_control(label, edit, **kwdict)
        if var is not None:
            self.auto_line_edit[var] = edit
        return edit
    
    def add_conditional_expression_control(self, var, label, verb, **kwdict):
        """Adds a line-edit control that is linked to a variable and is
        customized for conditional expressions.

        Parameters
        ----------
        var
            The associated variable.
        label
            The label text.
        verb
            A verb that describes the expression, such as 'repeat' for a
            repeat-if expression.
        **kwdict : dict
            A keyword dict to be passed on to add_control().


        Returns
        -------
        ConditionalExpression
        """
        edit = ConditionalExpression(self.main_window)
        edit.verb = verb
        edit.editingFinished.connect(self.apply_edit_changes)
        edit.textEdited.connect(self.set_dirty)
        edit.setMinimumWidth(200)
        self.add_control(label, edit, **kwdict)
        if var is not None:
            self.auto_line_edit[var] = edit
        return edit

    def add_checkbox_control(self, var, label, **kwdict):
        """Adds a QCheckBox control that is linked to a variable.

        Parameters
        ----------
        var
            The associated variable.
        label
            The label text.
        **kwdict : dict
            A keyword dict to be passed on to add_control().


        Returns
        -------
        A QCheckBox widget.
        """
        checkbox = QtWidgets.QCheckBox(label)
        checkbox.clicked.connect(self.apply_edit_changes)
        self.add_control('', checkbox, **kwdict)
        if var is not None:
            self.auto_checkbox[var] = checkbox
        return checkbox

    def add_color_edit_control(self, var, label, **kwdict):
        """Adds a color_edit control.

        Parameters
        ----------
        var
            The associated variable.
        label
            The label text.
        **kwdict : dict
            A keyword dict to be passed on to add_control().


        Returns
        -------
        A color_edit widget.
        """
        edit = ColorEdit(self.main_window)
        edit.setMinimumWidth(200)
        edit.initialize(self.experiment)
        edit.textEdited.connect(self.apply_edit_changes)
        self.add_control(label, edit, **kwdict)
        if var is not None:
            self.auto_line_edit[var] = edit
        return edit

    def add_combobox_control(self, var, label, options, **kwdict):
        """Adds a QComboBox control that is linked to a variable.

        Parameters
        ----------
        var
            The associated variable.
        label
            The label text.
        options
            A list of options.
        **kwdict : dict
            A keyword dict to be passed on to add_control().


        Returns
        -------
        A QComboBox widget.
        """
        combobox = QtWidgets.QComboBox()
        combobox.setMinimumWidth(200)
        for o in options:
            combobox.addItem(o)
        combobox.activated.connect(self.apply_edit_changes)
        self.add_control(label, combobox, **kwdict)
        if var is not None:
            self.auto_combobox[var] = combobox
        return combobox

    def add_doublespinbox_control(self, *args, **kwdict):
        """Adds a QDoubleSpinBox. See _add_spinbox_control()."""
        return self._add_spinbox_control(QtWidgets.QDoubleSpinBox, *args,
                                         **kwdict)

    def add_spinbox_control(self, *args, **kwdict):
        """Adds a QSpinBox. See _add_spinbox_control()."""
        return self._add_spinbox_control(QtWidgets.QSpinBox, *args, **kwdict)

    def _add_spinbox_control(self, cls, var, label, min_val, max_val,
                             prefix='', suffix='', **kwdict):
        """Adds a QSpinBox or QDoubleSpinBox control that is linked to a
        variable.

        Parameters
        ----------
        var
            The associated variable.
        label
            The label text.
        min_val
            A minimum value.
        max_val
            A maximum value.
        **kwdict : dict
            A keyword dict to be passed on to add_control().


        Returns
        -------
        A QSpinBox widget.
        """
        spinbox = cls()
        spinbox.setMinimum(min_val)
        spinbox.setMaximum(max_val)
        spinbox.editingFinished.connect(self.apply_edit_changes)
        spinbox.valueChanged.connect(self.set_dirty)
        spinbox.setMinimumWidth(200)
        if prefix != '':
            spinbox.setPrefix(prefix)
        if suffix != '':
            spinbox.setSuffix(suffix)
        self.add_control(label, spinbox, **kwdict)
        if var is not None:
            self.auto_spinbox[var] = spinbox
        return spinbox

    def add_slider_control(self, var, label, min_val, max_val, left_label='',
                           right_label='', **kwdict):
        """
        Adds a QSlider control that is linked to a variable.

        arguments:
                var:		The associated variable.
                label:		The label text.
                min_val:	A minimum value.
                max_val:	A maximum value.

        Keyword arguments:
                left_label:		A label for the left side.
                right_label:	A label for the right side.

        keyword-dict:
                kwdict:		A keyword dict to be passed on to add_control().

        returns:
                A QSlider widget.
        """
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        slider.setFocusPolicy(QtCore.Qt.NoFocus)
        slider.setGeometry(30, 40, 100, 30)
        slider.setRange(min_val, max_val)
        slider.setSingleStep(1000)
        # Take care of layout
        layout = QtWidgets.QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        if left_label:
            llabel = QtWidgets.QLabel()
            llabel.setText(left_label)
            layout.addWidget(llabel)
        layout.addWidget(slider)
        if right_label:
            rlabel = QtWidgets.QLabel()
            rlabel.setText(right_label)
            layout.addWidget(rlabel)
        slider.sliderMoved.connect(self.apply_edit_changes)
        if var is not None:
            self.auto_slider[var] = slider
        widget = QtWidgets.QWidget()
        widget.setLayout(layout)
        self.add_control(label, widget, **kwdict)
        return slider

    def add_filepool_control(self, var, label, **kwdict):
        """Adds a control to select a file from the file pool, and is linked
        to a variable.

        Parameters
        ----------
        var
            The associated variable.
        label
            The label text.
        click_func, optional
            A custom function to be called when a file is selected. If no
            click_func is specified, file selection will be handled
            automatically. (default=None)
        **kwdict : dict
            A keyword dict to be passed on to add_control().


        Returns
        -------
        A PoolSelect widget that contains the path of the selected file.
        """
        from libqtopensesame._input.pool_select import PoolSelect
        edit = PoolSelect(self.main_window)
        edit.editingFinished.connect(self.apply_edit_changes)
        edit.textEdited.connect(self.set_dirty)
        if var is not None:
            self.auto_line_edit[var] = edit
        self.add_control(label, edit, **kwdict)
        return edit
        
    def add_editor_control(self, var, label, syntax=False, language='python'):
            """Adds an editor that is linked to a variable.

            Parameters
            ----------
            var
                The associated variable.
            label
                The label text.
            syntax:	bool, optional
                	A boolean indicating whether Python syntax highlighting should be
                activated.
            language: str, optional
                The name of a programming language.

            Returns
            -------
            An editor widget.
            """
            from pyqt_code_editor.code_editors import create_editor
        
            if syntax:
                editor = create_editor(language=language, parent=self.main_window)
            else:
                editor = create_editor(language='text', parent=self.main_window)
            
            editor.lost_focus.connect(self._editor_focus_out)
            if var is not None:
                self.auto_editor[var] = editor
            # This is a horrible hack to avoid the situation in which newly created
            # editors are closed on the open_experiment event, which should only
            # close editors linked to the old experiment. This only affects editors
            # that bypass the lazy-init system, and for these editors the close()
            # function should be bypassed exactly once.
            if not self.lazy_init:
                def ignore_close_once(editor):
                    def inner():
                        oslogger.debug(
                            'ignoring close() once for {}'.format(editor)
                        )
                        editor.close = orig_close
                    orig_close = editor.close
                    return inner
                editor.close = ignore_close_once(editor)
            self.edit_vbox.addWidget(editor)
            self.set_focus_widget(editor)
            return editor
            
    def _editor_focus_out(self, event):
        self.apply_edit_changes()

    def add_text(self, msg):
        """Adds a non-interactive QLabel for description purposes.

        Parameters
        ----------
        msg
            A text message.

        Returns
        -------
        A QLabel.
        """
        label = QtWidgets.QLabel(msg)
        label.setWordWrap(True)
        label.setOpenExternalLinks(True)
        self.edit_vbox.addWidget(label)
        return label

    def add_widget(self, w):
        """Adds a QWidget to the controls.

        Parameters
        ----------
        w : QWidget
            A widget.

        Returns
        -------
        QWidget
            The widget.
        """
        self.edit_vbox.addWidget(w)
        return w

    def add_stretch(self):
        """Pads empty space below the controls."""
        self.edit_vbox.addStretch()

    def set_dirty(self):
        """Indicates that the item's controls have changed since being last
        applied.
        """
        self._dirty = True

    def set_clean(self):
        """Indicates that the item's controls have all been applied."""
        self._dirty = False

    def children(self):
        """
        returns:
                desc:	A list of children, including grand children, and so on.
                type:	list
        """
        return []

    def direct_children(self):
        """
        returns:
                desc:	A list of direct children, which does not include grand
                                children, and so on.
                type:	list
        """
        return []

    def is_child_item(self, item_name):
        """Checks if an item is somewhere downstream from the current item in
        the experimental hierarchy.

        Parameters
        ----------
        item_name : unicode
            The name of the child item.

        Returns
        -------
        bool
            True if the current item is offspring of the item, False otherwise.
        """
        return False

    def insert_child_item(self, item_name, index=0):
        """Inserts a child item, if applicable to the item type.

        Parameters
        ----------
        item_name : unicode
            The name of the child item.
        index : int, optional
            The index of the child item.
        """
        pass

    def remove_child_item(self, item_name, index=0):
        """Removes a child item, if applicable to the item type.

        Parameters
        ----------
        item_name : unicode
            The name of the child item.
        index : int, optional
            The index of the child item, if applicable. A negative value
            indicates all instances.
        """
        pass
    
    def enable_child_item(self, item_name, index=0, enabled=True):
        """Enables a child item, if applicable to the item type.

        Parameters
        ----------
        item_name : unicode
            The name of the child item.
        index : int, optional
            The index of the child item, if applicable. A negative value
            indicates all instances.
        enabled : bool, optional
        """
        pass


# Alias for backwards compatibility
qtitem = QtItem
