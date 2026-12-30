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

from libopensesame.encoding import safe_decode
import os
import re
import os.path
import platform
import sys
import site
from libopensesame.oslogging import oslogger


def change_working_dir():
    """A horrifyingly ugly hack to change the working directory under Windows"""
    import libqtopensesame.qtopensesame

    if os.name == 'nt':
        try:
            # Extract the part of the description containing the path
            s = str(libqtopensesame.qtopensesame)
            i = s.find("from '") + 6
            j = s.find("'>'") - 1
            s = s[i:j]
            # Go up the tree until the path of the current script
            while not os.path.exists(
                os.path.join(s, 'opensesame')
            ) and not os.path.exists(os.path.join(s, 'opensesame.exe')):
                s = os.path.dirname(s)
            os.chdir(s)
            if s not in sys.path:
                sys.path.append(s)
        except Exception as e:
            oslogger.debug('failed to change working directory: %s' % e)


def messagebox(title, msg):
    """
    Presents a simple tk messagebox

    Arguments:
    title -- the title of the messagebox
    msg -- the message
    """
    import tkinter as Tkinter

    root = Tkinter.Tk()
    root.title(title)
    l = Tkinter.Label(
        root, text=msg, justify=Tkinter.LEFT, padx=8, pady=8, wraplength=300
    )
    l.pack()
    b = Tkinter.Button(root, text='Ok', command=root.quit)
    b.pack(side=Tkinter.RIGHT)
    root.mainloop()


def strip_tags(s):
    """
    Strip html tags from a string and convert breaks to newlines.

    Arguments:
    s -- the string to be stripped

    Returns:
    The stripped string
    """
    import re

    return re.compile(r'<.*?>').sub(
        '', str(s).replace('<br />', '\n').replace('<br>', '\n')
    )


def home_folder():
    """
    Determines the home folder.

    Returns:
    A path to the home folder.
    """
    import platform

    if platform.system() == 'Windows':
        home_folder = os.environ['APPDATA']
    elif platform.system() == 'Darwin':
        home_folder = os.environ['HOME']
    elif platform.system() == 'Linux':
        home_folder = os.environ['HOME']
    else:
        home_folder = os.environ['HOME']
    return safe_decode(home_folder, enc=sys.getfilesystemencoding())


def opensesame_folder():
    """
    Determines the folder that contains the OpenSesame executable. This is only
    applicable under Windows.

    Returns:
    The OpenSesame folder or None if the os is not Windows.
    """
    # Determines the directory name of the script or the directory name
    # of the executable
    #
    # There are two scenarios:
    #
    # - OpenSesame is run from source, in which case we go to the OpenSesame
    #   folder by going a levels up from the __file__ folder.
    # - OpenSesame is run in Anaconda, in which case we need to go two levels
    #   up to get out of the site-packages folder.
    if platform.system() == 'Darwin':
        return os.getcwd()
    if platform.system() == 'Windows':
        # To get the opensesame folder, simply jump to levels up
        path = safe_decode(os.path.dirname(__file__), enc=sys.getfilesystemencoding())
        # The current should not be the site-packages folder, which
        # happens on Anaconda if launched in multiprocess mode.
        path = os.path.normpath(os.path.join(path, '..'))
        if path.endswith('Lib\\site-packages'):
            path = os.path.normpath(os.path.join(path, '..', '..'))
        return path
    return None


def open_url(url):
    """
    Open a URL in an OS specific way. The URL can be a file, website, etc.

    Arguments:
    url -- a url
    """
    oslogger.info('opening %s' % url)
    if url.startswith('http://') or url.startswith('https://'):
        import webbrowser

        webbrowser.open(url)
        return
    import platform
    import subprocess

    if platform.system() == 'Linux':
        pid = subprocess.Popen(['xdg-open', url]).pid
    elif platform.system() == 'Darwin':
        pid = subprocess.Popen(['open', url]).pid
    elif platform.system() == 'Windows':
        try:
            os.startfile(url)
        except:
            oslogger.error("Failed to open '%s'" % url)
    else:
        oslogger.error("Failed to open '%s'" % url)


def strip_html(s):
    """
    Strips basic HTML tags from a string.

    Arguments:
    s		--	A string to strip.

    Returns:
    A stripped string.
    """
    s = s.replace('<br />', '\n')
    for tag in ['<i>', '</i>', '<b>', '</b>']:
        s = s.replace(tag, '')
    return s


def escape_html(s):
    """
    Escapes a string so that it can be displayed as HTML. This is useful for
    example for tracebacks, which use <> characters.

    Arguments:
    s	--	A string to escape. We assume Unicode input. str objects may cause
                    decoding errors.

    Returns:
    An escaped string.
    """
    # Note that we need to replace the '&' first, otherwise we'll start escaping
    # the escaped characters.
    l = [
        ('&', '&amp;'),
        (' ', '&nbsp;'),
        ('\t', '&nbsp;&nbsp;&nbsp;&nbsp;'),
        ('<', '&lt;'),
        ('>', '&gt;'),
    ]
    for orig, new in l:
        s = s.replace(orig, new)
    return s


snake_case_pattern = re.compile(r'(?<!^)(?=[A-Z])')


def snake_case(s):
    """Turns CamelCase to snake_case"""
    return snake_case_pattern.sub('_', s).lower()


def camel_case(s):
    """Turns snake_case to CamelCase"""
    return ''.join(x.capitalize() or '_' for x in s.split('_'))


# Build a list of base folders, that is, folders that can have
# opensesame_resources, opensesame_plugins, or opensesame_extensions as
# subfolders. Which folders are available depends on the environment, but the
# following folders are scanned:
#
# - The working directory (cwd)
# - The folder that contains libopensesame (parent_folder)
# - The share folder within an Anaconda/ Miniconda environment
# - The userbase folder:
# 		- ~/.local (on Ubuntu 16.04)
# - The user site-packages folder:
# 		- ~/.local/lib/python[X]/site-packages (on Ubuntu 16.04)
# - The global site-packages folders (on Ubuntu 16.04):
# 		- /usr/local/lib/python3.5/dist-packages
# 		- /usr/lib/python3/dist-packages
# 		- /usr/lib/python3.5/dist-packages
# - /usr/local/share
# - /usr/share

cwd = os.getcwd()
parent_folder = safe_decode(
    os.path.dirname(os.path.dirname(__file__)), enc=sys.getfilesystemencoding()
)
base_folders = [cwd, parent_folder]
# Locate Anaconda/Miniconda share
base_folders.append(
    os.path.join(
        safe_decode(
            os.path.dirname(os.path.dirname(sys.executable)),
            enc=sys.getfilesystemencoding(),
        ),
        'share',
    )
)
if hasattr(site, 'getuserbase'):
    base_folders.append(
        os.path.join(
            safe_decode(site.getuserbase(), enc=sys.getfilesystemencoding()), 'share'
        )
    )
if hasattr(site, 'getusersitepackages'):
    base_folders.append(
        os.path.join(
            safe_decode(site.getusersitepackages(), enc=sys.getfilesystemencoding()),
            'share',
        )
    )
if hasattr(site, 'getsitepackages'):
    base_folders += [
        os.path.join(safe_decode(folder, enc=sys.getfilesystemencoding()), 'share')
        for folder in site.getsitepackages()
    ]
base_folders += ['/usr/local/share', '/usr/share']
base_folders = list(filter(os.path.exists, base_folders))
resource_folders = [os.path.join(path, 'opensesame_resources') for path in base_folders]
if 'OPENSESAME_RESOURCES_PATH' in os.environ:
    resource_folders.append(os.environ['OPENSESAME_RESOURCES_PATH'])


def yes_no_to_bool(val):
    """Converts a yes/no experiment variable to a boolean.

    Experiment variables are generally the strings 'yes' or 'no', but some
    experiments were saved with Python booleans (True/False) because of a
    bug in the General tab. This function treats 'yes', 'true' and True
    (case-insensitively) as True, and everything else as False.

    Parameters
    ----------
    val
        The variable value.
    """
    return str(val).lower() in ('yes', 'true')
