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
import re
import sys
import tempfile
from qtpy import QtCore, QtWidgets
from libqtopensesame.misc.config import cfg
from libopensesame.oslogging import oslogger
from libopensesame.encoding import safe_decode
from libqtopensesame.misc.translate import translation_context
_ = translation_context('experiment_settings', category='core')


class ExperimentSettingsDialog(QtWidgets.QDialog):
    """A dialog for collecting experiment settings (subject number, logfile,
    fullscreen).
    """

    def __init__(self, parent, default_subject_nr, default_logfile,
                 default_fullscreen):
        super().__init__(parent)
        self.setWindowTitle(_('Experiment Settings'))
        # Hide window decoration
        self.setWindowFlags(QtCore.Qt.Dialog | QtCore.Qt.FramelessWindowHint)
        self.setModal(True)

        # Create widgets
        layout = QtWidgets.QVBoxLayout()

        # Subject number
        subject_layout = QtWidgets.QHBoxLayout()
        subject_label = QtWidgets.QLabel(_('Subject number:'))
        subject_label.setFixedWidth(120)
        self.subject_spinbox = QtWidgets.QSpinBox()
        self.subject_spinbox.setMinimum(0)
        self.subject_spinbox.setMaximum(9999)
        self.subject_spinbox.setValue(default_subject_nr)
        self.subject_spinbox.valueChanged.connect(self._on_subject_changed)
        subject_layout.addWidget(subject_label)
        subject_layout.addWidget(self.subject_spinbox)

        # Logfile
        logfile_layout = QtWidgets.QHBoxLayout()
        logfile_label = QtWidgets.QLabel(_('Logfile:'))
        logfile_label.setFixedWidth(120)
        self.logfile_edit = QtWidgets.QLineEdit(default_logfile)
        self.browse_button = QtWidgets.QPushButton(_('Browse...'))
        self.browse_button.clicked.connect(self._browse_logfile)
        self.browse_button.setFixedWidth(80)
        logfile_layout.addWidget(logfile_label)
        logfile_layout.addWidget(self.logfile_edit)
        logfile_layout.addWidget(self.browse_button)

        # Fullscreen
        fullscreen_layout = QtWidgets.QHBoxLayout()
        self.fullscreen_checkbox = QtWidgets.QCheckBox(_('Fullscreen'))
        self.fullscreen_checkbox.setChecked(default_fullscreen)
        fullscreen_layout.addWidget(self.fullscreen_checkbox)

        # Buttons
        button_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)

        # Add everything to layout
        layout.addLayout(subject_layout)
        layout.addLayout(logfile_layout)
        layout.addLayout(fullscreen_layout)
        layout.addWidget(button_box)

        self.setLayout(layout)

        # Store the logfile directory for updating when subject changes
        self._logfile_dir = os.path.dirname(default_logfile)
        self._logfile_extension = os.path.splitext(default_logfile)[1] or '.csv'

        # Size the dialog to fit its contents exactly
        self.adjustSize()
        self.setFixedSize(self.size())

    def _on_subject_changed(self, value):
        """Update the logfile name when subject number changes."""
        logfile = os.path.join(
            self._logfile_dir,
            f'subject-{value}{self._logfile_extension}'
        )
        self.logfile_edit.setText(logfile)

    def _browse_logfile(self):
        """Open a file dialog to browse for logfile location."""
        file_filter = f'Log files (*{self._logfile_extension});;All files (*.*)'
        logfile, __ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            _("Choose location for logfile"),
            self.logfile_edit.text(),
            filter=file_filter
        )
        if logfile:
            self.logfile_edit.setText(logfile)
            self._logfile_dir = os.path.dirname(logfile)
            self._logfile_extension = os.path.splitext(logfile)[1] \
                or self._logfile_extension

    def get_values(self):
        """Return the values from the dialog."""
        return {'subject_nr': self.subject_spinbox.value(),
                'logfile': self.logfile_edit.text(),
                'fullscreen': self.fullscreen_checkbox.isChecked()}


# The extensions that a logfile may have
VALID_LOGFILE_EXTENSIONS = '.csv', '.txt', '.dat', '.log', '.json'


def next_subject_number():
    """Find the next available subject number by looking at existing logfiles.

    Returns
    -------
    int
        The next available subject number.
    """
    try:
        # Look for files matching subject-N.* pattern
        pattern = re.compile(r'subject-(\d+)\.')
        existing_numbers = []

        if os.path.exists(cfg.default_logfile_folder):
            for filename in os.listdir(cfg.default_logfile_folder):
                match = pattern.match(filename)
                if match:
                    existing_numbers.append(int(match.group(1)))

        # If we found existing numbers, return the highest + 1
        if existing_numbers:
            return max(existing_numbers) + 1

        return 1

    except Exception as e:
        oslogger.warning(f'Failed to determine next subject number: {e}')
        return 1


def quick_settings():
    """Default settings for quick run mode: a fixed subject number and a
    throwaway logfile.

    Returns
    -------
    dict
        Settings dictionary with subject_nr, logfile, and fullscreen.
    """
    subject_nr = 999
    logfile = os.path.join(cfg.default_logfile_folder, cfg.quick_run_logfile)
    # Try to write to the default location
    try:
        with open(logfile, 'w'):
            pass
        os.remove(logfile)
    except Exception:
        # Fall back to temp directory
        oslogger.warning(f'Failed to open {logfile}')
        logfile = os.path.join(
            safe_decode(tempfile.gettempdir(),
                        enc=sys.getfilesystemencoding()),
            safe_decode(tempfile.gettempprefix(),
                        enc=sys.getfilesystemencoding()) + 'quickrun.csv'
        )
        oslogger.warning(f'Using temporary file {logfile}')
    return {'subject_nr': subject_nr,
            'logfile': logfile,
            'fullscreen': False}


def get_experiment_settings(main_window, quick=False):
    """Gets the subject number, logfile, and fullscreen setting through a
    unified dialog or quick defaults.

    Parameters
    ----------
    main_window : QtOpenSesame
    quick : bool, optional
        Whether to use default settings without showing a dialog.

    Returns
    -------
    dict or None
        A dictionary with 'subject_nr', 'logfile', and 'fullscreen' keys,
        or None if cancelled.
    """
    if quick:
        return quick_settings()

    # Normal mode - show dialog with intelligent defaults
    default_subject_nr = next_subject_number()
    default_logfile = os.path.normpath(os.path.join(
        cfg.default_logfile_folder,
        f'subject-{default_subject_nr}.csv'
    ))

    dialog = ExperimentSettingsDialog(
        main_window.ui.centralwidget,
        default_subject_nr,
        default_logfile,
        cfg.run_fullscreen
    )

    if dialog.exec_() != QtWidgets.QDialog.Accepted:
        return None

    values = dialog.get_values()

    # Validate and clean up logfile
    logfile = values['logfile']

    # Add extension if missing
    if os.path.splitext(logfile)[1].lower() not in VALID_LOGFILE_EXTENSIONS:
        logfile += '.csv'
        values['logfile'] = logfile

    # Check if writable
    try:
        with open(logfile, 'w'):
            pass
        os.remove(logfile)
    except Exception:
        main_window.notify(
            _("The logfile '%s' is not writable. Please choose "
              "another location for the logfile.") % logfile
        )
        return None

    # Remember settings for next time
    cfg.default_logfile_folder = os.path.dirname(logfile)
    cfg.run_fullscreen = values['fullscreen']

    return values
