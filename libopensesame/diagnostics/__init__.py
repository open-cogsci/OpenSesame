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

System diagnostics: runs every opted-in item on every backend, and checks
the display, on the user's own system. Not to be confused with the unit
tests (`tests/`), which run in CI.
"""

from pathlib import Path

from libopensesame.diagnostics.model import Kind, Result, Status
from libopensesame.diagnostics.timing import FlipClass, analyze_flip_timing
from openexp import resources

# Files that the item harness puts in the file pool (the sampler's
# diagnostics.wav) are looked up through openexp.resources, so the folder
# must be registered. This is the same mechanism that plugins use.
resources.add_resource_folder(Path(__file__).parent / 'resources')

__all__ = ['FlipClass', 'Kind', 'Result', 'Status', 'analyze_flip_timing']
