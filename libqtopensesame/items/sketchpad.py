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

from libopensesame.sketchpad import Sketchpad as SketchpadRuntime
from libqtopensesame.items.qtitem import QtItem
from libqtopensesame.items.feedpad import Feedpad
from libqtopensesame.misc.translate import translation_context

_ = translation_context('sketchpad', category='item')


class Sketchpad(Feedpad, QtItem, SketchpadRuntime):
    """The sketchpad controls are implemented in feedpad."""

    reference_doc = """# Reference for the body of a sketchpad or feedback item (without `define`).
# A sketchpad is prepared before the run phase and is suitable for time-critical
# stimuli. Feedback is prepared during the run phase, so it can present response
# variables, but is not suitable for time-critical stimuli.
set description "Displays visual stimuli"
# Duration in milliseconds, "keypress", or "mouseclick". Use 0 before a
# separate response item to start response collection immediately.
set duration 0

# Every element also accepts z_index, show_if, and name keywords.
# Style keywords depend on the element type; unsupported keywords are errors.

# draw line x1 y1 x2 y2 [color=...] [penwidth=...]
draw line x1=-200 y1=200 x2=0 y2=0 color=red penwidth=3
# draw ellipse x y w h [fill=0|1] [color=...] [penwidth=...]
draw ellipse x=-150 y=-150 w=80 h=60 fill=1 color=purple
# draw rect x y w h [fill=0|1] [color=...] [penwidth=...]
draw rect x=160 y=50 w=40 h=30 fill=0 color=darkred penwidth=3
# draw image x y file [center=0|1] [scale=...] [rotation=...]
# The image file must exist in the file pool.
draw image x=0 y=0 file="image.png" center=1 scale=1.0 rotation=0
# draw circle x y r [fill=0|1] [color=...] [penwidth=...]
draw circle x=100 y=-100 r=30 fill=1 color=orange
# draw arrow x1 y1 x2 y2 [arrow_body_length=...] [arrow_body_width=...] [arrow_head_width=...] [color=...] [penwidth=...] [fill=0|1]
draw arrow x1=-150 y1=150 x2=-50 y2=100 color=red penwidth=2 arrow_head_width=25
# draw textline x y text [center=0|1] [color=...] [font_family=...] [font_size=...] [font_bold=yes|no] [font_italic=yes|no] [html=yes|no]
draw textline x=-100 y=200 text="All visual elements" color=darkblue font_size=18
# draw fixdot [x] [y] [style=default|large-filled|medium-filled|small-filled|large-open|medium-open|small-open|large-cross|medium-cross|small-cross] [color=...]
draw fixdot x=0 y=0 style=default color=black
# draw gabor x y [orient=...] [freq=...] [env=gaussian|linear|circular|rectangular] [size=...] [stdev=...] [phase=...] [color1=...] [color2=...] [bgmode=...]
draw gabor x=150 y=-50 orient=45 freq=0.1 size=60 env=gaussian color1=green color2=black
# draw noise x y [env=gaussian|linear|circular|rectangular] [size=...] [stdev=...] [color1=...] [color2=...] [bgmode=...]
draw noise x=-50 y=100 env=gaussian size=40 color1=white color2=black

# Expressions in quotes are evaluated as f-strings.
draw textline x="{-1.5 * target_pos}" y=200 text="x" color=darkblue font_size=18
draw image x=0 y=0 file="stimulus-{stim_nr}.png" center=1 scale=1.0 rotation=0
"""
    description = _('Displays stimuli')

    def __init__(self, name, experiment, string=None):

        SketchpadRuntime.__init__(self, name, experiment, string)
        QtItem.__init__(self)

    def init_edit_widget(self):
        """Initializes the widget."""
        Feedpad.init_edit_widget(self)


# Alias for backwards compatibility
sketchpad = Sketchpad
