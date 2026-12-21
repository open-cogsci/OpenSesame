#!/usr/bin/env python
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
import platform
import unittest
from unittest.mock import patch

from libopensesame import metadata
from libopensesame.diagnostics import sysinfo


class CheckSysinfo(unittest.TestCase):

    """
    desc:
        Checks that system information is collected without Qt and without
        leaking private information.
    """

    def test_anonymize(self):
        """The home directory is replaced by ~ everywhere in the string."""
        home = os.path.expanduser('~')
        self.assertEqual(sysinfo.anonymize(home + '/git/x.py'), '~/git/x.py')
        self.assertEqual(sysinfo.anonymize(f'see {home} and {home}'),
                         'see ~ and ~')
        self.assertEqual(sysinfo.anonymize('/usr/share/x'), '/usr/share/x')
        self.assertEqual(sysinfo.anonymize(''), '')

    def test_package_version(self):
        """Versions come from the metadata, with a fallback name, and a
        missing package gives None."""
        # numpy is a hard dependency of OpenSesame
        self.assertIsNotNone(sysinfo.package_version('numpy'))
        self.assertIsNone(sysinfo.package_version('not-a-real-package-xyz'))
        # pygame is distributed as pygame-ce or pygame
        self.assertIsNotNone(sysinfo.package_version('pygame', 'pygame-ce'))

    def test_environment_allowlist(self):
        """Only allow-listed variables are reported."""
        env = {
            'SDL_VIDEODRIVER': 'dummy',
            'HOME': '/home/secret',
            'USER': 'secret',
            'HOSTNAME': 'secret',
            'XDG_SESSION_TYPE': 'wayland',
            'SDL_AUDIODRIVER': 'dummy',
            'PATH': '/bin',
        }
        with patch.dict(os.environ, env, clear=True):
            reported = sysinfo.environment()
            self.assertEqual(reported, {
                'SDL_VIDEODRIVER': 'dummy',
                'SDL_AUDIODRIVER': 'dummy',
                'XDG_SESSION_TYPE': 'wayland',
            })
            self.assertEqual(sysinfo.session_type(), 'wayland')
        for forbidden in ('HOME', 'USER', 'HOSTNAME', 'PATH', 'LOGNAME',
                          'USERNAME'):
            self.assertNotIn(forbidden, sysinfo.ENV_ALLOWLIST)

    def test_collect(self):
        """collect() returns a JSON-able dict with the expected keys, and no
        user or host name anywhere in it."""
        info = sysinfo.collect()
        for key in ('opensesame_version', 'opensesame_codename',
                    'python_version', 'os', 'architecture', 'packages',
                    'environment'):
            self.assertIn(key, info)
        self.assertEqual(info['opensesame_version'], metadata.__version__)
        self.assertEqual(info['python_version'], platform.python_version())
        self.assertEqual(info['architecture'], platform.machine())
        # Not installed packages are reported as such, not as None
        for name, version in info['packages'].items():
            self.assertTrue(version is None or isinstance(version, str),
                            msg=name)
        # Nothing private leaks
        text = str(info)
        home = os.path.expanduser('~')
        if home not in ('~', '/'):
            self.assertNotIn(home, text)
        for var in ('USER', 'LOGNAME', 'HOSTNAME'):
            if os.environ.get(var):
                self.assertNotIn(os.environ[var], text)
        # And it is JSON-serializable
        import json
        json.dumps(info)

    def test_os_name(self):
        """The OS name starts with the platform system, so a reader knows
        what they are looking at."""
        system = platform.system()
        if system:
            self.assertTrue(sysinfo.os_name().startswith(system))


if __name__ == '__main__':
    unittest.main()
