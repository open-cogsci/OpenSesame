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

System information for the system diagnostics.

No Qt, and no backend is imported: the orchestrator must stay free of both.
Versions of optional packages come from `importlib.metadata`, which reads
the installed metadata without importing the package, so a broken PsychoPy
install cannot take the diagnostics down.

Privacy: the report is pasted in public. The home directory is replaced by
`~`, and only the environment variables on `ENV_ALLOWLIST` are included.
Never add user names, host names or free-form environment dumps here.
"""

from __future__ import annotations

import importlib.metadata
import os
import platform
import sys

from libopensesame import metadata

# Environment variables that affect rendering, audio and timing. These are
# safe to share (they contain no identifying information) and useful in a
# bug report. Anything else is left out on purpose.
ENV_ALLOWLIST = (
    'SDL_VIDEODRIVER',
    'SDL_AUDIODRIVER',
    'SDL_VIDEO_WINDOW_POS',
    'QT_QPA_PLATFORM',
    'QT_SCALE_FACTOR',
    'QT_AUTO_SCREEN_SCALE_FACTOR',
    'QT_SCREEN_SCALE_FACTORS',
    'XDG_SESSION_TYPE',
    'XDG_CURRENT_DESKTOP',
    'XDG_SESSION_DESKTOP',
    'DISPLAY',
    'WAYLAND_DISPLAY',
    'PYGAME_HIDE_SUPPORT_PROMPT',
    'OPENSESAME_RESOURCES_PATH',
)

# Packages whose version belongs in a report. The display-name is what the
# report prints; the lookup name is the PyPI distribution name.
PACKAGES = (
    ('pygame', 'pygame-ce', 'pygame'),
    ('psychopy', 'psychopy', None),
    ('pyglet', 'pyglet', None),
    ('expyriment', 'expyriment', None),
    ('numpy', 'numpy', None),
    ('scipy', 'scipy', None),
    ('PyQt6', 'PyQt6', 'PyQt6'),
    ('PyQt5', 'PyQt5', 'PyQt5'),
    ('PySide6', 'PySide6', 'PySide6'),
    ('PySide2', 'PySide2', 'PySide2'),
)

NOT_INSTALLED = 'not installed'


def anonymize(path: str) -> str:
    """Replaces the home directory in a path with `~`.

    Parameters
    ----------
    path : str
        A path, or any string that may contain one.

    Returns
    -------
    str
    """
    home = os.path.expanduser('~')
    if home and home not in ('~', '/'):
        path = path.replace(home, '~')
    return path


def package_version(distribution: str, fallback: str | None = None) -> str | None:
    """The installed version of a distribution, without importing it.

    Parameters
    ----------
    distribution : str
        The PyPI distribution name.
    fallback : str, optional
        A second distribution name to try if the first is not installed.
        Used for packages that are distributed under more than one name
        (`pygame` versus `pygame-ce`).

    Returns
    -------
    str or None
        The version, or `None` if the package is not installed.
    """
    for name in (distribution, fallback):
        if not name:
            continue
        try:
            return importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            continue
    return None


def python_version() -> str:
    """The Python version, for example `3.12.1`.

    Returns
    -------
    str
    """
    return platform.python_version()


def os_name() -> str:
    """A human-readable OS name, for example `Linux` or `Windows 11`.

    Returns
    -------
    str
    """
    system = platform.system()
    if system == 'Linux':
        # pretty_name is something like "Ubuntu 24.04.1 LTS". It is read
        # from /etc/os-release through the stdlib and does not identify the
        # user.
        try:
            from distro import distro

            return f'Linux ({distro.name()} {distro.version()})'
        except ImportError:
            pass
        try:
            with open('/etc/os-release', encoding='utf-8') as fd:
                for line in fd:
                    if line.startswith('PRETTY_NAME='):
                        return 'Linux ({})'.format(
                            line.split('=', 1)[1].strip().strip('"')
                        )
        except OSError:
            pass
        return 'Linux'
    if system == 'Windows':
        return f'Windows ({platform.release()})'
    if system == 'Darwin':
        return f'macOS ({platform.mac_ver()[0]})'
    return system or 'unknown'


def architecture() -> str:
    """The machine architecture, for example `x86_64` or `arm64`.

    Returns
    -------
    str
    """
    return platform.machine() or 'unknown'


def environment() -> dict[str, str]:
    """The allow-listed environment variables that are set.

    Returns
    -------
    dict
    """
    return {key: os.environ[key] for key in ENV_ALLOWLIST if key in os.environ}


def session_type() -> str | None:
    """The display-server session type on Linux (`x11`, `wayland`, ...).

    Returns
    -------
    str or None
        `XDG_SESSION_TYPE` if it is set, otherwise `None`.
    """
    return os.environ.get('XDG_SESSION_TYPE') or None


def collect() -> dict:
    """Collects everything that goes into a report.

    Returns
    -------
    dict
        A JSON-able dict with `opensesame_version`, `opensesame_codename`,
        `python_version`, `os`, `architecture`, `session_type`,
        `packages` and `environment`.
    """
    packages = {}
    for display, lookup, fallback in PACKAGES:
        version = package_version(lookup, fallback)
        packages[display] = version if version is not None else NOT_INSTALLED
    return {
        'opensesame_version': metadata.__version__,
        'opensesame_codename': metadata.codename,
        'python_version': python_version(),
        'python_implementation': platform.python_implementation(),
        'os': os_name(),
        'architecture': architecture(),
        'session_type': session_type(),
        'packages': packages,
        'environment': environment(),
        'frozen': bool(getattr(sys, 'frozen', False)),
    }
