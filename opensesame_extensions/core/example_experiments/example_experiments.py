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
from libqtopensesame.extensions import BaseExtension
from libopensesame.experiment import Experiment
from libopensesame.oslogging import oslogger


class ExampleExperiments(BaseExtension):

    def event_startup(self):
        self.initialized = False

    def add_experiment(self, path):
        """Processes one experiment.

        Parameters
        ----------
        path : str
            The experiment folder name.
        """
        src = os.path.join(self.example_folder, path, 'experiment.osexp')
        if not os.path.exists(src):
            return
        try:
            e = Experiment('dummy', src, experiment_path=os.path.dirname(src))
        except Exception as e:
            oslogger.warning(f'failed to load experiment: {e}')
            return
        d = e.front_matter
        # We need to use forward slashes, also on Windows, otherwise it leads
        # to an invalid URL when prefixed with opensesame://
        d['src'] = src.replace('\\', '/')
        if 'Title' not in d:
            d['Title'] = 'No title'
        if 'Description' not in d:
            d['Description'] = 'No description'
        self.experiments.append(d)

    def initialize(self):
        """Initializes the plug-in by building a Markdown page with examples.
        """
        self.set_busy()
        self.example_folder = os.path.join(self.extension_folder, 'examples')
        self.experiments = []
        for path in sorted(os.listdir(self.example_folder)):
            self.add_experiment(path)
        self.generate_markdown()
        self.set_busy(False)

    def generate_markdown(self):
        """Generates a Markdown string of all experiment info."""
        self.md = '# Example experiments\n\n'
        for d in self.experiments:
            self.md += (
                '[%(Title)s](opensesame://%(src)s)  \n'
                '*%(Description)s*  \n'
            ) % d
            if 'Citation' in d:
                self.md += '\n* <small>%s</small>\n' % d['Citation']
            self.md += '\n<hr />\n'

    def activate(self):
        """Shows the list of example experiments."""
        if not self.initialized:
            self.initialize()
        self.tabwidget.open_markdown(self.md, icon='help-contents',
                                     title='Example experiments')
