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
from libopensesame.encoding import safe_decode, safe_open
from qtpy import QtGui, QtCore, QtWidgets
from qtpy.QtCore import Qt
from openexp import resources
from libqtopensesame.misc.base_component import BaseComponent
from libqtopensesame.misc.config import cfg
from libqtopensesame.misc.experiment_settings import get_experiment_settings
from libqtopensesame.items.experiment import Experiment
from libopensesame import metadata
from libopensesame.exceptions import OSException, UnexpectedError
from libopensesame.oslogging import oslogger
import os
import sys
import warnings
import platform
import traceback
import subprocess
from libqtopensesame.misc.translate import translation_context
from pyqt_code_editor import watchdog, settings
from pyqt_code_editor.worker import manager
_ = translation_context('qtopensesame', category='core')
oslogger.start('gui')

SAVE_FILE_FILTER = 'OpenSesame files (*.osexp)'
OPEN_FILE_FILTER = (
    'OpenSesame files (*.osexp *.opensesame.tar.gz *.opensesame);;'
    'Python scripts (*.py);;'
    'R scripts (*.R);;'
    'All files (*.*)')


class QtOpenSesame(QtWidgets.QMainWindow, BaseComponent):
    """The main class of the OpenSesame GUI.
    
    Parameters
    ----------
    app : QApplication
    parent : QObject, optional
    """
    mode = 'default'  # deprecated
    
    def __init__(self, app, parent=None):
        """Constructor. This does very little, except prepare the app to be 
        shown as rapidly as possible. The actual GUI initialization is handled
        by resume_init().
        """
        if sys.platform == 'darwin':
            # Workaround for Qt issue on OS X that causes QMainWindow to
            # hide when adding QToolBar, see
            # https://bugreports.qt-project.org/browse/QTBUG-4300
            QtWidgets.QMainWindow.__init__(
                self,
                parent,
                QtCore.Qt.MacWindowToolBarButtonHint
            )
        else:
            QtWidgets.QMainWindow.__init__(self, parent)
        settings.set_font_family()  # detect best font
        self._locale = None
        self.app = app
        self.first_show = True
        self.current_path = None
        self.version = metadata.__version__
        self.codename = metadata.codename
        self.lock_refresh = False
        self.unsaved_changes = False
        self.block_close_event = False
        self.parse_command_line()
        self.restore_config()

    def resume_init(self):
        """Resume GUI initialization"""
        import opensesame_extensions
        from libopensesame import misc
        from libopensesame.plugin_manager import PluginManager
        from libqtopensesame.misc import theme
        from libqtopensesame.widgets.pool_widget import PoolWidget
        from libqtopensesame.extensions import ExtensionManager
        import random

        # Make sure that icons are shown in context menu, regardless of the
        # system settings. This is necessary, because Ubuntu doesn't show menu
        # icons by default.
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_DontShowIconsInMenus,
                                            False)
        # Initialize random number generator
        random.seed()
        # Check the filesystem encoding for debugging purposes
        oslogger.debug(f'filesystem encoding: {sys.getfilesystemencoding()}')
        # self.restore_config()
        self.set_style()
        self.set_warnings()
        # Setup the UI
        self.load_ui('misc.main_window')
        self.theme = theme.theme(self, self.options._theme)
        self.ui.itemtree.setup(self)
        self.ui.tabwidget.main_window = self
        # Determine the home folder
        self.home_folder = misc.home_folder()
        # Create .opensesame folder if it doesn't exist yet
        if not os.path.exists(os.path.join(self.home_folder, ".opensesame")):
            os.mkdir(os.path.join(self.home_folder, ".opensesame"))
        # Set the window message
        self._read_only = False
        self.window_message(_("New experiment"))
        # Set the window icon
        self.setWindowIcon(self.theme.qicon("opensesame"))
        # Make the connections
        self.ui.itemtree.structure_change.connect(self.update_overview_area)
        self.ui.action_quit.triggered.connect(self.close)
        self.ui.action_open.triggered.connect(self.open_file)
        self.ui.action_save.triggered.connect(self.save_file)
        self.ui.action_save_as.triggered.connect(self.save_file_as)
        self.ui.action_new_window.triggered.connect(self.new_window)
        self.ui.action_run.triggered.connect(self.run_experiment)
        self.ui.action_run_in_window.triggered.connect(
            self.run_experiment_in_window)
        self.ui.action_run_quick.triggered.connect(self.run_quick)
        self.ui.action_stop.triggered.connect(self.stop_experiment)
        self.ui.action_close_current_tab.triggered.connect(
            self.ui.tabwidget.close_current)
        self.ui.action_close_all_tabs.triggered.connect(
            self.ui.tabwidget.close_all)
        self.ui.action_close_other_tabs.triggered.connect(
            self.ui.tabwidget.close_other)
        self.ui.action_onetabmode.triggered.connect(
            self.ui.tabwidget.toggle_onetabmode)
        self.ui.action_show_overview.triggered.connect(self.toggle_overview)
        self.ui.action_show_pool.triggered.connect(
            self.toggle_pool)
        self.ui.action_preferences.triggered.connect(
            self.ui.tabwidget.open_preferences)
        # Setup the overview area. The toggle actions of the toolbar are
        # kept in sync with the actual visibility of their docks, so that
        # the icons also reflect a dock that was closed through its own
        # close button, or hidden by a restored window state.
        self.ui.dock_overview.visibilityChanged.connect(
            self.ui.action_show_overview.setChecked)
        self.ui.dock_pool.visibilityChanged.connect(
            self.ui.action_show_pool.setChecked)
        self.ui.dock_overview.show()
        self.ui.dock_pool.hide()
        self.ui.pool_widget = PoolWidget(self)
        self.ui.dock_pool.setWidget(self.ui.pool_widget)
        # Initialize keyboard shortcuts
        self.ui.shortcut_itemtree = self._kb_shortcut(self.focus_overview_area)
        self.ui.shortcut_tabwidget = self._kb_shortcut(self.ui.tabwidget.focus)
        self.ui.shortcut_pool = self._kb_shortcut(self.focus_file_pool)
        # Add shortcuts to tooltips
        self._tooltip_shortcut(self.action_open)
        self._tooltip_shortcut(self.action_save)
        self._tooltip_shortcut(self.action_save_as)
        self._tooltip_shortcut(self.action_run)
        self._tooltip_shortcut(self.action_run_in_window)
        self._tooltip_shortcut(self.action_run_quick)
        self._tooltip_shortcut(self.action_close_other_tabs)
        self._tooltip_shortcut(self.action_onetabmode)
        self._tooltip_shortcut(self.action_show_pool)
        self._tooltip_shortcut(self.action_show_overview)
        # Create the initial experiment, which is the default template.
        with safe_open(resources['templates/default.osexp'], 'r') as fd:
            self.experiment = Experiment(self, 'New experiment', fd.read())
        self.experiment.pool.clean_up_leftover_folders()
        self.experiment.build_item_tree()
        self.ui.itemtree.default_fold_state()
        # Miscellaneous initialization
        self.restore_state()
        self.update_recent_files()
        self.set_unsaved(False)
        self.init_custom_fonts()
        self._unloaded_extension_manager = PluginManager(opensesame_extensions)
        self.extension_manager = ExtensionManager(self)
        self.extension_manager.register_extension(self.ui.toolbar_items)
        self.extension_manager.fire('startup')
        self._start_pyqt_code_editor_worker_pool()

    def _tooltip_shortcut(self, action):
        """Adds a shortcut between parentheses to the tooltip of an action.

        Parameters
        ----------
        action
            A QAction
        """
        if not action.shortcut() or action.toolTip()[-1] == ')':
            return
        action.setToolTip(
            '{} ({})'.format(action.toolTip(), action.shortcut().toString())
        )

    def _kb_shortcut(self, target):
        """Builds a simple keyboard shortcut. The key sequence is specified
        later, while restoring the settings.

        Parameters
        ----------
        target
            The target function.
        """
        return QtWidgets.QShortcut(QtGui.QKeySequence(), self, target)

    def focus_overview_area(self):
        """Shows and focuses the overview area."""
        self.ui.itemtree.setFocus()
        self.ui.dock_overview.setVisible(True)

    def focus_file_pool(self):
        """Shows and focuses the file pool."""
        self.ui.pool_widget.setFocus()
        self.ui.dock_pool.setVisible(True)

    def init_custom_fonts(self):
        """Registers the custom OpenSesame fonts, so that they are properly
        displayed in the sketchpad widget.
        """
        from libqtopensesame.widgets.font_widget import font_widget
        # The last element of font_list is the "other" entry
        for font in font_widget.font_list[:-1] + [
                'RobotoCondensed-Regular',
                'RobotoSlab-Regular',
                'RobotoMono-Regular',
                'Roboto-Regular'
        ]:
            try:
                ttf = resources[f'{font}.ttf']
            except FileNotFoundError:
                oslogger.error('failed to find %s' % font)
            else:
                oslogger.debug('registering %s (%s)' % (font, ttf))
                id = QtGui.QFontDatabase.addApplicationFont(ttf)
                families = QtGui.QFontDatabase.applicationFontFamilies(id)
                if families:
                    QtGui.QFont.insertSubstitution(font, families[0])

    def parse_command_line(self):
        """Parse command line options"""
        import optparse

        parser = optparse.OptionParser(
            "usage: opensesame [experiment] [options]",
            version="%s '%s'" % (self.version, self.codename))
        parser.set_defaults(debug=False)
        group = optparse.OptionGroup(parser, "Miscellaneous options")
        group.add_option(
            "-c",
            "--config",
            action="store",
            dest="_config",
            help=(
                "Set a configuration option, e.g, '--config auto_update_check="
                "False;scintilla_font_size=10'. For a complete list of "
                "configuration options, please refer to the source of config.py."
            )
        )
        group.add_option(
            "-p",
            "--profile",
            action="store",
            dest="_config_profile",
            help=("Specify a profile with its own configuration")
        )
        group.add_option(
            "-t",
            "--theme",
            action="store",
            dest="_theme",
            help="Specify a GUI theme"
        )
        group.add_option(
            "-d",
            "--debug",
            action="store_true",
            dest="debug",
            help="Print lots of debugging messages to the standard output"
        )
        group.add_option(
            "--start-clean",
            action="store_true",
            dest="start_clean",
            help="Do not load configuration and do not restore window geometry"
        )
        group.add_option(
            "--locale",
            action="store_true",
            dest="locale",
            help="Specify localization"
        )
        group.add_option(
            "--performance-profile",
            action="store_true",
            dest="profile",
            help="Profile OpenSesame performance (for developers)"
        )
        group.add_option(
            '-w',
            "--warnings",
            action="store_true",
            dest="warnings",
            help="Show elaborate warnings"
        )
        parser.add_option_group(group)
        self.options, args = parser.parse_args(sys.argv)

    def set_warnings(self):
        """Sets a custom warning function, if specified on the command line."""
        if '-w' not in sys.argv and '--warnings' not in sys.argv:
            return
        warnings.simplefilter('always')
        import traceback

        def warn_with_traceback(message, category, filename, lineno, line=None):
            print('***startwarning***')
            traceback.print_stack()
            print(
                warnings.formatwarning(
                    message,
                    category,
                    filename,
                    lineno,
                    line
                )
            )
            print('***endwarning***')

        warnings.showwarning = warn_with_traceback

    def restore_config(self):
        """Restores the configuration settings, but doesn't apply anything"""
        if self.options.start_clean:
            return
        cfg.restore(
            self.mode
            if self.options._config_profile is None
            else self.options._config_profile
        )

    def restore_state(self):
        """Restore the current window to the saved state"""
        # Force configuration options that were set via the command line
        cfg.parse_cmdline_args(self.options._config)
        self.recent_files = []
        if self.options.start_clean:
            oslogger.info('Not restoring state')
            self.theme.set_toolbar_size(cfg.toolbar_size)
            return
        self.resize(cfg.size)
        self.move(cfg.pos)
        # Set the keyboard shortcuts
        self.ui.shortcut_itemtree.setKey(QtGui.QKeySequence(
            cfg.shortcut_itemtree))
        self.ui.shortcut_tabwidget.setKey(QtGui.QKeySequence(
            cfg.shortcut_tabwidget))
        self.ui.shortcut_pool.setKey(QtGui.QKeySequence(cfg.shortcut_pool))

        # Unpack the string with recent files and only remember those that exist
        recent_files = cfg.recent_files
        if hasattr(recent_files, "split"):
            for path in recent_files.split(";;"):
                if os.path.exists(path):
                    oslogger.debug("adding recent file '%s'" % path)
                    self.recent_files.append(path)
                else:
                    oslogger.debug("missing recent file '%s'" % path)
        # On Mac OS we always enable one-tab mode to deal with an issue in
        # Qt that makes the tabbar grow too large.
        if platform.system() == 'Darwin':
            cfg.onetabmode = True
            self.ui.action_onetabmode.setVisible(False)
        self.ui.action_onetabmode.setChecked(cfg.onetabmode)
        self.ui.tabwidget.toggle_onetabmode()
        if cfg.toolbar_text:
            self.ui.toolbar_main.setToolButtonStyle(
                QtCore.Qt.ToolButtonTextUnderIcon)
        else:
            self.ui.toolbar_main.setToolButtonStyle(
                QtCore.Qt.ToolButtonIconOnly)
        self.theme.set_toolbar_size(cfg.toolbar_size)

    def restore_window_state(self):
        """
        This is done separately from the rest of the restoration, because if we
        don't wait until the end, the window gets distorted again.
        """
        if self.options.start_clean:
            oslogger.info('Not restoring window state')
            return
        self.restoreState(cfg._initial_window_state)
        self.restoreGeometry(cfg._initial_window_geometry)
        # The toolbars must always be visible: a saved state
        # in which they were hidden (or floating somewhere off screen) is
        # never what the user wants, and without them there is no way back.
        for toolbar in (self.ui.toolbar_main, self.ui.toolbar_items):
            toolbar.setVisible(True)
            self.addToolBar(
                self.toolBarArea(toolbar) or Qt.TopToolBarArea, toolbar)

    def save_state(self):
        """Restores the state of the current window"""
        settings.save()
        cfg.size = self.size()
        cfg.pos = self.pos()
        cfg._initial_window_geometry = self.saveGeometry()
        cfg._initial_window_state = self.saveState()
        cfg.toolbar_text = self.ui.toolbar_main.toolButtonStyle() == \
            QtCore.Qt.ToolButtonTextUnderIcon
        cfg.recent_files = ";;".join(self.recent_files)
        cfg.save()

    def is_busy(self):
        """
        returns:
                True if the cursor has a busy state, False otherwise
        """
        return QtWidgets.QApplication.overrideCursor() is not None

    def set_busy(self, state=True):
        """
        Show/ hide the busy notification

        Keywords arguments:
        state -- indicates the busy status (default=True)
        """
        if state:
            QtWidgets.QApplication.setOverrideCursor(QtGui.QCursor(
                QtCore.Qt.WaitCursor))
        else:
            QtWidgets.QApplication.restoreOverrideCursor()
        QtWidgets.QApplication.processEvents()

    def set_style(self):
        """Apply the application style"""
        if cfg.style in QtWidgets.QStyleFactory.keys():
            self.setStyle(QtWidgets.QStyleFactory.create(cfg.style))
            oslogger.debug("using style '%s'" % cfg.style)
        else:
            cfg.style = ''

    @property
    def locale(self):

        if self._locale:
            return self._locale
        # If a locale has been explicitly specified, use it; otherwise, use the
        # system default locale.
        locale = (cfg.locale if cfg.locale else QtCore.QLocale().bcp47Name())
        # If a locale has been specified on the command line, it overrides.
        for i, argv in enumerate(sys.argv[:-1]):
            if argv == '--locale':
                locale = safe_decode(sys.argv[i + 1])
        try:
            qm = resources[f'locale/{locale}.qm']
        except FileNotFoundError:
            oslogger.warning(f'no translation file found for {locale}')
            pass
        self._locale = locale
        return self._locale

    def set_locale(self, translators):
        """"Sets the application language.

        Parameters
        ----------
        translators: list of QTranslator
            For some reason, the QTranslator object needs to be created in the
            main function. Therefore it is passed as an argument.
        """
        try:
            qm = resources[f'locale/{self.locale}.qm']
        except FileNotFoundError:
            return
        self.translators = translators
        self._main_translator = self.translators.pop()
        self._main_translator.load(qm)
        QtWidgets.QApplication.installTranslator(self._main_translator)

    def set_unsaved(self, unsaved_changes=True):
        """Sets the unsaved changes status.

        Parameters
        ----------
        unsaved_changes : bool, optional
            Indicates if there are unsaved changes.
        """
        self.unsaved_changes = unsaved_changes
        self.window_message()

    def window_message(self, msg=None):
        """Display a message in the window border, including an unsaved
        message indicator.

        Parameters
        ----------
        msg : str, NoneType, optional
            A message, or None to refresh the window message.
        """
        if msg is not None:
            self.window_msg = msg
        flags = ''
        if self.unsaved_changes:
            flags += ' *'
        if self.read_only:
            flags += _(' [read only]')
        self.setWindowTitle(self.window_msg + '%s - OpenSesame' % flags)

    def update_overview_area(self):
        """Refreshes the overview area."""
        self.experiment.build_item_tree()
        item = self.tabwidget.current_item()
        if item is not None:
            self.experiment.items[item].update()

    def update_preferences_tab(self):
        """
        If the preferences tab is open, make sure that its controls are updated
        to match potential changes to the preferences
        """
        w = self.ui.tabwidget.get_widget('__preferences__')
        if w is not None:
            w.set_controls()

    def show_text_in_toolbar(self):
        """
        Set the toolbar style (text/ icons only) based on the menu action status
        """
        if self.ui.action_show_text_in_toolbar.isChecked():
            style = QtCore.Qt.ToolButtonTextUnderIcon
        else:
            style = QtCore.Qt.ToolButtonIconOnly
        self.ui.toolbar_main.setToolButtonStyle(style)

    def toggle_overview(self, dummy=None):
        """
        Set the visibility of the overview area based on the state of the
        toolbar action

        Keyword arguments:
        dummy -- a dummy argument passed by the signal handler (default=None)
        """
        self.ui.dock_overview.setVisible(
            not self.ui.dock_overview.isVisible())

    def toggle_pool(self, make_visible=None):
        """
        Refresh the file pool

        Keyword arguments:
        make_visible -- an optional boolean that sets the visibility of the file
                                        pool (default = None)
        """
        if make_visible in (True, False):
            # Called with an explicit visibility (not through the triggered
            # signal, which passes the checked state of the action): the
            # action is not the source of truth here, the dock is.
            self.ui.dock_pool.setVisible(make_visible)
        else:
            self.ui.dock_pool.setVisible(not self.ui.dock_pool.isVisible())
        if self.ui.dock_pool.isVisible():
            self.ui.pool_widget.setFocus()
            self.ui.pool_widget.refresh()

    def save_unsaved_changes(self):
        """Checks whether there are unsaved changes. If so, the user can
        choose to discard or save these changes, or to cancel.

        Returns
        -------
        bool
            False if the user has cancelled, True otherwise.
        """
        from libqtopensesame._input.confirmation import confirmation
        if not self.unsaved_changes:
            return True
        resp = confirmation(
            self,
            msg=_('Your experiment contains unsaved changes. Do you want to save your experiment?'),
            title=_('Save changes?'), allow_cancel=True,
            default='cancel').show()
        if resp is None:
            return False
        if resp:
            self.save_file()
        return True

    def closeEvent(self, e):
        """Process a request to close the application.

        Parameters
        ----------
        e : QCloseEvent
        """
        if self.block_close_event:
            e.ignore()
            return
        if not self.save_unsaved_changes():
            e.ignore()
            return
        watchdog.shutdown()
        self.save_state()
        self.experiment.pool.clean_up()
        self.extension_manager.fire('close')
        e.accept()

    def update_recent_files(self):
        """Recreate the list with recent documents"""
        from libqtopensesame.actions import recent_action

        # Add the current path to the front of the list
        if self.current_path is not None and os.path.exists(self.current_path):
            if self.current_path in self.recent_files:
                self.recent_files.remove(self.current_path)
            self.recent_files.insert(0, self.current_path)

        # Trim the list
        self.recent_files = self.recent_files[:5]

        # Build the menu
        self.ui.menu_recent_files.clear()
        if len(self.recent_files) == 0:
            a = QtWidgets.QAction(
                _("(No recent files)"),
                self.ui.menu_recent_files
            )
            a.setDisabled(True)
            self.ui.menu_recent_files.addAction(a)
        else:
            for path in self.recent_files:
                self.ui.menu_recent_files.addAction(
                    recent_action.recent_action(
                        path,
                        self,
                        self.ui.menu_recent_files
                    )
                )

    def open_experiment(self, exp, path=None, add_to_recent=True):
        """Opens an experiment from an Experiment object (as opposed to from 
        disk).
        
        Parameters
        ----------
        exp : Experiment
        path : str or None, optional
            The path that is associated with the experiment or None if the
            experiment does not exist on disk.
        add_to_recent : bool, optional
            Indicates whether the experiment should be added to the recent
            files.
        """
        self.experiment.pool.clean_up()
        self.experiment = exp
        self.experiment.build_item_tree()
        self.ui.itemtree.default_fold_state()
        self.ui.tabwidget.open_general()
        if add_to_recent and path is not None:
            self.current_path = path
            self.read_only = not os.access(path, os.W_OK)
            self.window_message(self.current_path)
            self.update_recent_files()
            cfg.default_logfile_folder = os.path.dirname(self.current_path)
        else:
            self.window_message("New experiment")
            self.current_path = None        
        self.set_unsaved(False)
        self.ui.pool_widget.refresh()
        self.extension_manager.fire('open_experiment', path=path)
        # Missing plugins are loaded as missing_item types. If this happens,
        # notify the user.
        for item in self.experiment.items.values():
            if item.item_type == 'missing_item':
                self.current_path = None
                self.window_message("New experiment")
                self.extension_manager.fire('notify',
                    message=_("This experiment uses one or more plugins that are not available on your system"),
                    category='warning', always_show=True, timeout=0)
                break
        self.set_busy(False)

    def open_file(self, dummy=None, path=None, add_to_recent=True):
        """Opens an experiment file.

        Parameters
        ----------
        dummy, optional
            Dummy argument passed by event handler.
        path : str, NoneType, optional
            The path to the file. If None, a file dialog is presented.
        add_to_recent : bool, optional
            Indicates whether the file should be added to the list of recent
            experiments.
        """
        from libopensesame.osexpfile import osexpreader

        if not self.save_unsaved_changes():
            self.ui.tabwidget.open_general()
            return
        if path is None:
            path = QtWidgets.QFileDialog.getOpenFileName(
                self.ui.centralwidget,
                _("Open file"),
                filter=OPEN_FILE_FILTER,
                directory=cfg.file_dialog_path
            )
        # In PyQt5, the QFileDialog.getOpenFileName returns a tuple instead of
        # a string, of which the first position contains the path. check for that
        # here.
        if isinstance(path, tuple):
            path = path[0]
        file_handler = self.extension_manager.provide(
            'file_handler',
            path=path
        )
        if file_handler:
            file_handler(path)
            return
        if path is None or not osexpreader.valid_extension(path):
            return
        self.set_busy()
        self.ui.tabwidget.close_all(avoid_empty=False)
        if add_to_recent:
            cfg.file_dialog_path = os.path.dirname(path)
        try:
            exp = Experiment(self, "Experiment", path,
                             experiment_path=os.path.dirname(path))
        except OSException as e:
            self.tabwidget.open_markdown(e.markdown(include_source=False))
            traceback.print_exc()
            self.set_busy(False)
            return
        self.open_experiment(exp, path, add_to_recent)

    def save_file(self):
        """Saves the current experiment.

        Parameters
        ----------
        dummy, optional
            A dummy argument passed by the signal handler.
        remember : bool, optional
            Indicates whether the file should be included in the list of recent
            files.
        catch : bool, optional
            Indicates whether exceptions should be caught and displayed in a
            notification.
        """
        if self.current_path is None:
            self.save_file_as()
            return
        self.extension_manager.fire('save_experiment', path=self.current_path)
        # Indicate that we're busy
        self.set_busy(True)
        QtWidgets.QApplication.processEvents()
        # Get ready
        try:
            self.get_ready()
        except OSException as e:
            self.notify(
                _("The following error occurred while trying to save:<br/>%s")
                % e
            )
            self.set_busy(False)
            return
        # Try to save the experiment if it doesn't exist already
        try:
            self.experiment.save(self.current_path, overwrite=True)
            self.set_busy(False)
        except Exception as e:
            self.notify(
                _("Failed to save file. Error: %s")
                % safe_decode(e)
            )
            self.set_busy(False)
            return
        self.update_recent_files()
        self.set_unsaved(False)
        self.window_message(self.current_path)
        self.set_busy(False)

    def save_file_as(self):
        """Saves the current experiment after asking for a file name."""
        # Choose a default file name based on the experiment title
        if self.current_path is None:
            cfg.file_dialog_path = os.path.join(
                os.path.dirname(cfg.file_dialog_path),
                self.experiment.syntax.sanitize(
                    self.experiment.var.title,
                    strict=True,
                    allow_vars=False
                )
            )
        else:
            cfg.file_dialog_path = self.current_path
        path = QtWidgets.QFileDialog.getSaveFileName(
            self.ui.centralwidget,
            _('Save as…'),
            directory=cfg.file_dialog_path,
            filter=SAVE_FILE_FILTER
        )
        # In PyQt5, the QFileDialog.getOpenFileName returns a tuple instead of
        # a string, of which the first position contains the path.
        if isinstance(path, tuple):
            path = path[0]
        if not path:
            return
        if not path.lower().endswith('.osexp'):
            path += '.osexp'
        cfg.file_dialog_path = os.path.dirname(path)
        self.current_path = path
        self.read_only = False
        cfg.default_logfile_folder = os.path.dirname(self.current_path)
        self.save_file()

    def regenerate(self, script):
        """Regenerates the current experiment from script, and updates the
        GUI. Returns a markdown error message if an error occurred, otherwise
        returns None.
        """
        self.extension_manager.fire('prepare_regenerate')
        try:
            exp = Experiment(self, name=self.experiment.var.title,
                             string=script,
                             pool_folder=self.experiment.pool.folder(),
                             experiment_path=self.experiment.experiment_path,
                             resources=self.experiment.resources)
        except OSException as e:
            err_msg = e.markdown(include_source=True)
            self.tabwidget.open_markdown(err_msg)
            return err_msg
        self.experiment = exp
        self.tabwidget.close_all()
        self.experiment.build_item_tree()
        self.extension_manager.fire('regenerate')

    def update_resolution(self, width, height):
        """Updates the resolution in a way that preserves display centering.
        This is kind of a quick hack. First generate the script, change the
        resolution in the script and then re-parse the script.

        Parameters
        ----------
        width
            The display width in pixels.
        height
            The display height in pixels.
        """
        oslogger.debug("changing resolution to %d x %d" % (width, height))
        try:
            script = self.experiment.to_string()
        except Exception as e:
            if not isinstance(e, OSException):
                e = OSException(
                    'Failed to change the display resolution',
                    exception=e
                )
            md = _(
                '# Error\n\nFailed to change display resolution for the '
                'following reason:\n\n- '
            ) + e.markdown()
            self.tabwidget.open_markdown(md)
            return
        old_cmd = self.experiment.syntax.create_cmd(
            'set', ['height', self.experiment.var.height])
        new_cmd = self.experiment.syntax.create_cmd(
            'set', ['height', height])
        script = script.replace(old_cmd, new_cmd)
        old_cmd = self.experiment.syntax.create_cmd(
            'set', ['width', self.experiment.var.width])
        new_cmd = self.experiment.syntax.create_cmd('set', ['width', width])
        script = script.replace(old_cmd, new_cmd)
        try:
            tmp = Experiment(self, name=self.experiment.var.title,
                             string=script,
                             pool_folder=self.experiment.pool.folder(),
                             experiment_path=self.experiment.experiment_path,
                             resources=self.experiment.resources)
        except OSException as error:
            self.notify(_("Could not parse script: %s") % error)
            self.edit_script.edit.setText(self.experiment.to_string())
            return
        self.experiment = tmp
        self.ui.tabwidget.close_other()
        self.update_overview_area()
        self.extension_manager.fire('regenerate')

    def get_ready(self):
        """Give all items the opportunity to get ready for running or saving"""
        # Redo the get_ready loop until no items report having done
        # anything
        redo = True
        done = []
        while redo:
            redo = False
            for item in self.experiment.items:
                if item not in done:
                    done.append(item)
                    if self.experiment.items[item].get_ready():
                        oslogger.debug("'%s' did something" % item)
                        redo = True
                        break

    def stop_experiment(self):
        """Stops the running experiment. The first stop sends a keyboard
        interrupt to the experiment kernel. A second stop kills the kernel
        right away; if the kernel does not respond to the interrupt within
        the grace period, it is killed as well (and restarted in place).

        The stop action stays enabled, so that a second press can force the
        stop; it is disabled again when the run ends (see enable).
        """
        self.extension_manager.fire('stop_experiment')

    def run_experiment(self, dummy=None, quick=False):
        """
        Runs the current experiment.

        An extension can override the default JupyterConsole execution by
        providing a callable through `experiment_run_handler`. If no callable
        is provided, the experiment is run in JupyterConsole.

        Parameters
        ----------
        dummy
            A dummy argument that is passed by signaler.
                                        (default=None)
        quick : bool, optional
            A boolean to indicate whether default should be used for the
            log-file and subject number. Mostly useful while testing the
            experiment.
        """
        self.get_ready()
        handler = self.extension_manager.provide('experiment_run_handler')
        if handler is not None:
            self._run_with_handler(handler, quick=quick)
            return
        self.enable(False)
        print('\n')
        # The run is asynchronous: the jupyter_console extension enables the
        # GUI again when the experiment has ended (see its _finish_experiment).
        self.extension_manager.fire('run_experiment_in_jupyter', quick=quick)

    def _run_with_handler(self, handler, quick=False):
        """Runs the current experiment through a synchronous custom handler.

        The handler is called on the GUI thread with the `fullscreen`,
        `subject_nr`, and `logfile` keyword arguments. It must return None or
        an OSException. The main window retains responsibility for collecting
        the run settings, firing the regular run events, and re-enabling the
        GUI.

        Parameters
        ----------
        handler : callable
            The custom experiment runner.
        quick : bool, optional
            Whether to use default settings for the log-file and subject
            number.
        """
        self.enable(False)
        print('\n')
        try:
            settings = get_experiment_settings(self, quick=quick)
            if settings is None:
                self.extension_manager.fire('run_experiment_canceled')
                return
            self.extension_manager.fire(
                'run_experiment', fullscreen=settings['fullscreen'])
            try:
                ret_val = handler(**settings)
                if ret_val is not None and not isinstance(ret_val, OSException):
                    raise TypeError(
                        'Experiment run handlers must return None or an '
                        'OSException'
                    )
            except OSException as e:
                ret_val = e
            except Exception as e:  # noqa: BLE001  (reported to the user)
                oslogger.error('Experiment run handler failed: %s', e,
                               exc_info=True)
                # Construct this inside the except block to retain the
                # traceback for AfterExperiment.
                ret_val = UnexpectedError(str(e))
            self.extension_manager.fire('end_experiment', ret_val=ret_val)
        finally:
            # A cancelled or failed handler must not leave the GUI disabled.
            self.enable(True)

    def notify(self, msg, title=None, icon=None, **kwargs):
        self.extension_manager.fire('notify', message=msg, **kwargs)

    def run_experiment_in_window(self):
        """Runs the experiment in a window"""
        self.run_experiment(fullscreen=False)

    def run_quick(self):
        """Run the experiment without asking for subject nr and logfile"""
        self.run_experiment(quick=True)

    def enable(self, enabled=True):
        """Enable or disable parts of the GUI (i.e. those parts that should be
        disabled when the experiment is running.

        Parameters
        ----------
        enabled : bool
        """
        if not enabled:
            manager.suspend()
        self.block_close_event = not enabled
        self.ui.dock_overview.setEnabled(enabled)
        self.ui.centralwidget.setEnabled(enabled)
        for action in self.ui.toolbar_main.actions():
            # The stop action is the only one that stays usable while an
            # experiment runs
            action.setEnabled(
                not enabled
                if action.objectName() == 'action_stop'
                else enabled
            )
        self.ui.toolbar_items.setEnabled(enabled)
        self.ui.menubar.setEnabled(enabled)
        self.ui.dock_pool.setEnabled(enabled)
        self.ui.dock_overview.setEnabled(enabled)
        if enabled:
            manager.resume()
            self._start_pyqt_code_editor_worker_pool()
                
    def _start_pyqt_code_editor_worker_pool(self):
        # New versions of pyqt_code_editor also have a function to start the
        # worker pool in advance.
        try:
            manager.start_worker_pool()
        except AttributeError:
            oslogger.warning('failed to start worker pool (please update pyqt_code_editor)')
        
    def new_window(self):
        """Launches a new instance of the application"""
        subprocess.Popen([sys.executable] + sys.argv)

    def _id(self):
        """
        Returns
        -------
        str
            A unique id string for this instance of OpenSesame. This allows us
            to distinguish between different instances of the program that may
            be running simultaneously.
        """
        _id = safe_decode(
            repr(QtWidgets.QApplication.instance()), enc=self.enc)
        return _id

    @property
    def read_only(self):
        """Getter property for toggling the save action when setting."""
        return self._read_only

    @read_only.setter
    def read_only(self, read_only):
        """Setter property for toggling the save action."""
        self._read_only = read_only
        self.ui.action_save.setEnabled(not read_only)


# Alias for backwards compatibility
qtopensesame = QtOpenSesame
