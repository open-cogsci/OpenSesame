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
import sys
import logging
import logging.handlers


MAXBYTES = 10 * 1024 ** 2
BACKUPCOUNT = 1


class OSLogger:

    """Implements application logging through the Python logging module."""
    def start(self, name='default'):
        """When the module is imported, an uninitialized singleton instance of
        OSLogger is created. OSLogger.start() is then called to Initialize the
        actual logger.
        """
        self._name = name
        self._formatter = logging.Formatter(
            '[%(asctime)s:%(module)s:%(lineno)s:%(levelname)s] %(message)s'
        )
        self._logger = logging.getLogger(name)
        self._logger.propagate = False
        self.add_handler(self.StreamHandler(sys.stdout))
        if self.debug_mode:
            self._logger.setLevel(logging.DEBUG)
            try:
                self.add_handler(self.RotatingFileHandler())
            except PermissionError:
                self.error('failed to set RotatingFileHandler')
        else:
            self._logger.setLevel(logging.INFO)

    def RotatingFileHandler(self, path=None, level=logging.DEBUG):
        """A factory that returns an instance of a RotatingFileHandler.

        Parameters
        ----------
        path, optional
            A logfile path or `None` to use the default path.
        level, optional
            A logging level.

        Returns
        -------
        A RotatingFileHandler.
        """
        if path is None:
            from libopensesame import misc
            path = os.path.join(
                misc.home_folder(),
                '.opensesame',
                'debug.log'
            )
        self.info('debug info in %s' % path)
        h = logging.handlers.RotatingFileHandler(
            path,
            maxBytes=MAXBYTES,
            backupCount=BACKUPCOUNT,
            encoding='utf-8'
        )
        h.setLevel(level)
        h.setFormatter(self._formatter)
        return h

    def StreamHandler(self, stream, level=logging.INFO):
        """A factory that returns an instance of a StreamHandler.

        Parameters
        ----------
        stream, optional
            A file-like object.
        level, optional
            A logging level.

        Returns
        -------
        A StreamHandler.
        """
        h = logging.StreamHandler(stream=stream)
        h.setLevel(level)
        h.setFormatter(self._formatter)
        return h

    def add_handler(self, handler):
        """Adds a handler."""
        self._logger.addHandler(handler)

    def remove_handler(self, handler):
        """Removes a handler."""
        self._logger.removeHandler(handler)

    @property
    def debug_mode(self):

        return '--debug' in sys.argv or '-d' in sys.argv

    @property
    def debug(self):

        return self._logger.debug

    @property
    def info(self):

        return self._logger.info

    @property
    def warning(self):

        return self._logger.warning

    @property
    def error(self):

        return self._logger.error

    @property
    def critical(self):

        return self._logger.critical

    @property
    def name(self):

        return self._logger.name

    @name.setter
    def name(self, name):

        self._logger.name = name

    @property
    def started(self):

        return hasattr(self, '_logger')


# A singleton instance
oslogger = OSLogger()
