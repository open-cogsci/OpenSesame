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

from libopensesame.mouse_response import MouseResponse


class TouchResponse(MouseResponse):
    reference_doc = """# Reference for touch_response (unindented item body, without `define`).
# Divides the display into a grid and encodes clicks as 1-based cell numbers,
# counted left-to-right and top-to-bottom. With 2 columns and 2 rows:
# 1 2
# 3 4
set description "A grid-based response item, convenient for touch screens"
set _ncol 2
set _nrow 2
set timeout infinite
set show_cursor yes
# Optional expected cell number(s), semicolon-separated.
set correct_response "1"
# Optional allowed cell numbers; empty accepts every cell.
set allowed_responses "1;2;3;4"
# Inherits mouseclick/mouserelease, flush, and linked-sketchpad behavior from
# mouse_response. The grid replaces the raw button response with the cell number;
# cursor_x, cursor_y, response_time, and feedback variables are also updated.
set event_type "mouseclick"
set flush yes
set linked_sketchpad ""
"""

    # Set explicitly (not inherited from MouseResponse), so that a change to
    # MouseResponse's diagnostics does not silently change TouchResponse's.
    # See libopensesame.diagnostics.discovery.
    auto_diagnostics = {'timeout': 100}

    def reset(self):

        self.var._ncol = 2
        self.var._nrow = 1
        super().reset()

    def process_response(self, response_args):
        response, pos, t1 = response_args
        if pos is not None:
            x, y = pos
            _x = x + self.experiment.var.width / 2
            _y = y + self.experiment.var.height / 2
            col = _x // (self.experiment.var.width / self.var._ncol)
            row = _y // (self.experiment.var.height / self.var._nrow)
            response = row * self.var._ncol + col + 1
        super().process_response((response, pos, t1))
