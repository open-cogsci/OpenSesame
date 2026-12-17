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
from qtpy import QtCore, QtGui, QtWidgets


class VariableInspectorCell(QtWidgets.QTableWidgetItem):
    """A cell for the variable-inspector table."""
    
    def __init__(self, text, info):
        """Constructor.

        Parameters
        ----------
        text : str
            The cell text.
        info : dict
            Variable info as returned by var_store.inspect().
        """
        a = QtCore.Qt.AlignLeft
        f = QtGui.QFont()
        if info['alive']:
            f.setBold(True)
        if not isinstance(text, str):
            try:
                len(text)
            except TypeError:
                if text is None:
                    text = ''
                elif isinstance(text, int) or isinstance(text, float):
                    text = str(text)
                    a = QtCore.Qt.AlignRight
                else:
                    text = safe_decode(text, errors='ignore')
            else:
                text = ','.join([safe_decode(s) for s in text])
        QtWidgets.QTableWidgetItem.__init__(self, text)
        self.setFont(f)
        self.setTextAlignment(a)
