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

Result model for the system diagnostics.

A diagnostics run produces a flat list of `Result` objects. Each result is
one cell of the report: an item on one backend, a backend as a whole, or a
display check on one backend. The model is deliberately dumb. It knows
nothing about processes, backends or Qt, and everything it holds is JSON-
serializable so that results can cross a process boundary as JSON Lines.
"""

from __future__ import annotations

import dataclasses
import enum
import json
from collections.abc import Iterable
from typing import Any

# Bumped whenever the meaning of a field changes, so that a future "compare
# with a previous run" can refuse to compare incompatible files.
SCHEMA_VERSION = 1


class Kind(str, enum.Enum):
    """What a result refers to."""

    ITEM = 'item'          # one item on one backend
    BACKEND = 'backend'    # a backend as a whole (initialization, shutdown)
    DISPLAY = 'display'    # the display check on one backend


class Status(str, enum.Enum):
    """The outcome of a result.

    The names are also what the report prints, so they must stay stable.
    """

    PASSED = 'PASSED'
    EXCEPTION = 'EXCEPTION'
    CRASHED = 'CRASHED'
    TIMEOUT = 'TIMEOUT'
    SKIPPED = 'SKIPPED'
    UNAVAILABLE = 'UNAVAILABLE'
    ABORTED = 'ABORTED'

    @property
    def is_failure(self) -> bool:
        """A result that the exit code of the CLI treats as a failure.

        `SKIPPED` is not a failure: an item that needs optional hardware or
        an optional package is not broken. `ABORTED` is not a failure either,
        because the user asked for it.
        """
        return self in (Status.EXCEPTION, Status.CRASHED, Status.TIMEOUT,
                        Status.UNAVAILABLE)


# The keys that every result has, in the order they are written. Keeping the
# order stable makes JSONL files diff-able.
FIELDS = (
    'schema', 'kind', 'backend', 'item', 'status', 'message', 'traceback',
    'duration_s', 'warnings', 'note', 'details', 'exception',
)


@dataclasses.dataclass
class Result:
    """A single diagnostics result.

    Parameters
    ----------
    kind : Kind
        What the result refers to: an item, a backend, or the display.
    status : Status
        The outcome.
    backend : str or None
        The backend name, for example `legacy`. `None` for results that are
        not tied to a backend.
    item : str or None
        The item type, for example `keyboard_response`. `None` for backend
        and display results.
    message : str
        A one-line human-readable description. Shown in the report table.
    traceback : str or None
        The Python traceback, for an `EXCEPTION`.
    duration_s : float or None
        How long the thing took, in seconds.
    warnings : list of str
        Warnings that were emitted while the thing ran.
    note : str or None
        The item's `auto_diagnostics_note`, if it has one. Qualifies a
        `PASSED`, for example "Dummy mode: no hardware was exercised".
    details : dict
        Free-form, JSON-able details. For a display result this holds the
        timing statistics; for a crash it holds the exit code and the log
        tail.
    exception : dict or None
        A JSON-able description of the exception, in the format of
        `libopensesame.experiment_result.describe_exception()`.
    """

    kind: Kind
    status: Status
    backend: str | None = None
    item: str | None = None
    message: str = ''
    traceback: str | None = None
    duration_s: float | None = None
    warnings: list[str] = dataclasses.field(default_factory=list)
    note: str | None = None
    details: dict[str, Any] = dataclasses.field(default_factory=dict)
    exception: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        # Accept plain strings, so that results can be rebuilt from JSON
        # without the caller having to know the enums. The lookup is case-
        # insensitive, so that hand-written JSON is forgiven.
        if not isinstance(self.kind, Kind):
            self.kind = _enum_value(Kind, self.kind)
        if not isinstance(self.status, Status):
            self.status = _enum_value(Status, self.status)
        if self.warnings is None:
            self.warnings = []
        if self.details is None:
            self.details = {}
        if self.message is None:
            self.message = ''

    @property
    def is_failure(self) -> bool:
        return self.status.is_failure

    def to_dict(self) -> dict[str, Any]:
        """A JSON-able dict with every field, in a stable order.

        Returns
        -------
        dict
        """
        d = {'schema': SCHEMA_VERSION}
        for field in FIELDS[1:]:
            value = getattr(self, field)
            if isinstance(value, enum.Enum):
                value = value.value
            d[field] = value
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Result:
        """Rebuilds a result from `to_dict()` output.

        Unknown fields are ignored and missing fields take their default, so
        that a result written by a newer schema can still be read.

        Parameters
        ----------
        d : dict
            A dict as produced by `to_dict()`.

        Returns
        -------
        Result
        """
        known = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in known})

    def to_jsonl(self) -> str:
        """One line of JSON, without a trailing newline.

        Returns
        -------
        str
        """
        return json.dumps(self.to_dict(), ensure_ascii=False, default=str)

    @classmethod
    def from_jsonl(cls, line: str) -> Result:
        """Parses one line of `to_jsonl()` output.

        Parameters
        ----------
        line : str
            One JSON object.

        Returns
        -------
        Result
        """
        return cls.from_dict(json.loads(line))

    # Convenience constructors for the common shapes.

    @classmethod
    def item_result(cls, item: str, status: Status, backend: str,
                    **kwargs: Any) -> Result:
        return cls(kind=Kind.ITEM, item=item, status=status, backend=backend,
                   **kwargs)

    @classmethod
    def backend_result(cls, backend: str, status: Status,
                       **kwargs: Any) -> Result:
        return cls(kind=Kind.BACKEND, backend=backend, status=status,
                   **kwargs)

    @classmethod
    def display_result(cls, backend: str, status: Status,
                       **kwargs: Any) -> Result:
        return cls(kind=Kind.DISPLAY, backend=backend, status=status,
                   **kwargs)


def _enum_value(cls, value):
    """Looks up an enum member by value, case-insensitively.

    Parameters
    ----------
    cls : type
        An enum class whose members are strings.
    value : str
        The value to look up.

    Returns
    -------
    The enum member.
    """
    if isinstance(value, str):
        for member in cls:
            if member.value.lower() == value.lower():
                return member
    raise ValueError(f'{value!r} is not a valid {cls.__name__}')


def write_jsonl(results: Iterable[Result], path: str) -> None:
    """Writes results to a file, one JSON object per line.

    Parameters
    ----------
    results : iterable of Result
        The results to write.
    path : str
        The target file.
    """
    with open(path, 'w', encoding='utf-8') as fd:
        fd.writelines(result.to_jsonl() + '\n' for result in results)


def read_jsonl(path: str) -> list[Result]:
    """Reads results from a JSON Lines file. Blank lines are skipped.

    Parameters
    ----------
    path : str
        A file written by `write_jsonl()` or by a diagnostics child process.

    Returns
    -------
    list of Result
    """
    results = []
    with open(path, encoding='utf-8') as fd:
        for line in fd:
            line = line.strip()
            if line:
                results.append(Result.from_jsonl(line))
    return results


def summarize(results: Iterable[Result]) -> dict[str, int]:
    """Counts the results per status.

    Parameters
    ----------
    results : iterable of Result

    Returns
    -------
    dict
        A dict with every `Status` name as a key and a count as value.
    """
    counts = {status.name: 0 for status in Status}
    for result in results:
        counts[result.status.name] += 1
    return counts
