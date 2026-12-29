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

"""Deprecated: use `libopensesame.encoding` instead.

This module is kept only so that plugins written for OpenSesame <= 4 continue
to import. It will be removed in a future version.
"""
import warnings

from libopensesame.encoding import (
    safe_decode,
    safe_encode,
    safe_open,
    safe_read,
    safe_yaml_load,
)

warnings.warn(
    'libopensesame.py3compat is deprecated, use libopensesame.encoding instead',
    DeprecationWarning,
    stacklevel=2,
)

# Removed names that old plugins may still import through `import *` or by
# name. They are kept (with their old values) for backwards compatibility.
safe_str = safe_decode
basestring = str
py3 = True

__all__ = [
    'basestring',
    'py3',
    'safe_decode',
    'safe_encode',
    'safe_open',
    'safe_read',
    'safe_str',
    'safe_yaml_load',
]
