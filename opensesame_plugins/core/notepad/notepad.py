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

from libopensesame.item import Item


class Notepad(Item):
    reference_doc = """# Reference for the body of a notepad item (without `define`).
set description "A simple notepad to document your experiment"
__note__
The note text goes here.
__end__
"""

    # Included in the system diagnostics: it does nothing, but checks that
    # the plugin loads. See libopensesame.diagnostics.discovery.
    auto_diagnostics = True

    pass
