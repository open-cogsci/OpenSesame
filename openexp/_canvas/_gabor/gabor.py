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

from openexp._canvas._element.element import Element


class Gabor(Element):
    def __init__(
        self,
        canvas,
        x=0,
        y=0,
        orient=0,
        freq=0.05,
        env='gaussian',
        size=96,
        stdev=12,
        phase=0,
        col1='white',
        col2='black',
        bgmode='avg',
    ):

        Element.__init__(
            self,
            canvas,
            x=x,
            y=y,
            orient=orient,
            freq=freq,
            env=env,
            size=size,
            stdev=stdev,
            phase=phase,
            col1=col1,
            col2=col2,
            bgmode=bgmode,
        )

    @property
    def rect(self):
        return self.x - self.size // 2, self.y - self.size // 2, self.size, self.size
