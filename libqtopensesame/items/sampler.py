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
from libopensesame.sampler import Sampler as SamplerRuntime
from libqtopensesame.items.qtitem import QtItem
from libqtopensesame.validators import DurationValidator
from libqtopensesame.misc.translate import translation_context
_ = translation_context('sampler', category='item')


class Sampler(SamplerRuntime, QtItem):

    """GUI controls for the sampler item."""
    description = _('Plays a sound file in .wav or .ogg format')
    help_url = 'manual/stimuli/sound'
    lazy_init = True

    def __init__(self, name, experiment, string=None):
        """See item."""
        SamplerRuntime.__init__(self, name, experiment, string)
        QtItem.__init__(self)

    def init_edit_widget(self):
        """See qtitem."""
        QtItem.init_edit_widget(self)
        self.add_filepool_control('sample', _('Sound file'),
                                  info=_('In .ogg or .wav format'))
        self.add_doublespinbox_control('volume', _('Volume'),
                                       min_val=0, max_val=1,
                                       suffix=_(' x original'))
        self.add_line_edit_control('pan', _('Panning'),
                                   info=_('Positive values toward the right; "left" or "right" for full panning'))
        self.add_doublespinbox_control('pitch', _('Pitch'), min_val=0,
                                       max_val=1000, suffix=_(' x original'))
        self.add_spinbox_control('stop_after', _('Stop after'),
                                 min_val=0, max_val=10000000, suffix=_(' ms'))
        self.add_spinbox_control('fade_in', _('Fade in'),
                                 min_val=0, max_val=10000000, suffix=_(' ms'))
        self.add_line_edit_control('duration', _('Duration'),
                                   info=_('In milliseconds, "sound", "keypress", or "mouseclick"'),
                                   validator=DurationValidator(self, default='sound'))


# Alias for backwards compatibilit
sampler = Sampler
