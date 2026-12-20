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
import json
from libopensesame.exceptions import OSException, UnexpectedError, UserAborted


def describe_exception(e):
    """Describes an exception as a JSON-able dict, so that the GUI can
    rebuild it (see exception_from_description). The GUI does not share
    objects with the kernel that runs the experiment.

    Parameters
    ----------
    e : Exception
        The exception to describe.

    Returns
    -------
    dict
        A dict with a `type` (the name of the exception class), and `msg`
        and, for an OSException, the `item` and `phase` it occurred in.
    """
    description = {'type': type(e).__name__, 'msg': str(e)}
    for attr in ('item', 'phase'):
        if hasattr(e, attr):
            description[attr] = getattr(e, attr)
    return description


def exception_from_description(description):
    """Rebuilds an exception from its description (see describe_exception).

    Parameters
    ----------
    description : dict, NoneType
        A description, or None (no exception).

    Returns
    -------
    OSException or NoneType
    """
    if not description:
        return None
    cls = {
        'UserAborted': UserAborted,
        'UserKilled': UserAborted,
        'UnexpectedError': UnexpectedError,
    }.get(description.get('type'))
    if cls is UserAborted:
        e = UserAborted(description.get('msg') or 'The experiment was aborted')
    elif cls is UnexpectedError:
        e = UnexpectedError(description.get('msg') or
                            'An unexpected error occurred')
    else:
        e = OSException(description.get('msg') or 'The experiment ended')
    e.item = description.get('item', 'unknown')
    e.phase = description.get('phase', 'unknown')
    return e
