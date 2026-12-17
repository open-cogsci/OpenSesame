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
import os
import sys
from openexp import resources
from libopensesame import misc, metadata
from libqtopensesame.extensions import BaseExtension
from libqtopensesame.misc.translate import translation_context
from libqtopensesame.misc import template_info
_ = translation_context('get_started', category='extension')


class GetStarted(BaseExtension):
    """Shows the get-started tab and opens an experiment on startup, if one
    was passed on the command line.
    """
    
    def activate(self):
        # Initialize templates
        templates = []
        for i, (path, desc) in enumerate(template_info.templates):
            try:
                path = resources[path]
            except:
                continue
            if not i:
                cls = 'important-button'
            else:
                cls = 'button'
            # We need to use forward slashes, also on Windows, otherwise it
            # leads to an invalid URL when prefixed with opensesame://
            path = os.path.abspath(path).replace('\\', '/')
            md = '<a href="opensesame://%s" class="%s">%s</a><br />' \
                % (path, cls, desc)
            templates.append(md)
        # Initialize recent experiments
        if not self.main_window.recent_files:
            recent = []
        else:
            recent = [_('Continue with a recent experiment:')+'<br />']
            for i, path in enumerate(self.main_window.recent_files):
                cls = 'important-button' if not i else 'button'
                md = '<a href="opensesame://event.open_recent_%d" class="%s">%s</a><br />' % \
                    (i, cls, self._unambiguous_path(path))
                recent.append(md)
        # Create markdown
        with safe_open(self.ext_resource('get_started.md')) as fd:
            md = fd.read()
        md = md % {
            'version': metadata.__version__,
            'codename': metadata.codename,
            'templates': '  \n'.join(templates),
            'recent_experiments': '  \n'.join(recent)
        }
        self.tabwidget.open_markdown(md, title=_('Get started!'),
                                     icon='document-new')

    def _unambiguous_path(self, path):
        """If the path basename is unique among the resent experiments, this
        is used. Otherwise, the full path is used.

        Parameters
        ----------
        path
            The path to shorten unambiguously.

        Returns
        -------
        The unambiguously shortened path.
        """
        basename = os.path.basename(path)
        basenames = \
            [os.path.basename(_path)
             for _path in self.main_window.recent_files]
        return path if basenames.count(basename) > 1 else basename

    def event_open_recent_0(self):
        self.main_window.open_file(path=self.main_window.recent_files[0])

    def event_open_recent_1(self):
        self.main_window.open_file(path=self.main_window.recent_files[1])

    def event_open_recent_2(self):
        self.main_window.open_file(path=self.main_window.recent_files[2])

    def event_open_recent_3(self):
        self.main_window.open_file(path=self.main_window.recent_files[3])

    def event_open_recent_4(self):
        self.main_window.open_file(path=self.main_window.recent_files[4])

    @BaseExtension.as_thread(wait=500)
    def event_startup(self):
        # Open an experiment if it has been specified as a command line
        # argument and suppress the new wizard in that case.
        if len(sys.argv) >= 2 and os.path.isfile(sys.argv[1]):
            path = safe_decode(sys.argv[1], enc=sys.getfilesystemencoding(),
                               errors='ignore')
            self.main_window.open_file(path=path)
            return
        self.activate()
