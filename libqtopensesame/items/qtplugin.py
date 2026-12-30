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

from libqtopensesame.items.qtitem import QtItem

# Historically, built-in items inherited from QtItem, whereas plugins
# inherited from QtPlugin (a subclass of QtItem). Nowadays, almost all items
# are plugins and the functionality of both classes has been merged into
# QtItem. The QtPlugin name is kept as an alias for backwards compatibility.
QtPlugin = QtItem
qtplugin = QtItem
