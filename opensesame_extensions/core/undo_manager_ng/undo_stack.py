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

from dataclasses import dataclass, field


# The default maximum combined size of the undo history, in characters. The
# extension passes the configured value (cfg.max_undo_memory, in bytes)
# explicitly, so that the stack itself does not depend on the configuration
# to be usable.
DEFAULT_MAX_SIZE = 10 * 1024 * 1024


@dataclass(frozen=True)
class ChangeSet:
    """A single undo entry: the state of the experiment before and after a
    change, both as full experiment scripts."""

    before: str
    after: str
    label: str = ''
    coalesce_key: str = ''

    @property
    def size(self):
        """The approximate memory usage of this entry in bytes."""
        return (
            len(self.before)
            + len(self.after)
            + len(self.label)
            + len(self.coalesce_key)
        )


class UndoStack:
    """A linear undo/ redo history of ChangeSet objects.

    An index points at the entry that was last applied. Undo restores the
    `before` state of the entry at the index and moves the index back; redo
    moves the index forward and restores the `after` state of the entry that
    it then points at.

    The history is capped by the combined size of its entries (in
    characters), rather than by the number of entries, so that the memory
    usage is bounded irrespective of the size of the experiment.
    """

    def __init__(self, max_size=None):
        """Constructor.

        Parameters
        ----------
        max_size : int, callable, NoneType, optional
            The maximum combined size of the history in characters. If a
            callable is given (this is what the extension uses), it is called
            every time the history is trimmed, so that a change of the
            configuration takes effect immediately. If None,
            DEFAULT_MAX_SIZE is used.
        """
        self._entries = []
        self._index = -1
        self._max_size = max_size

    def __len__(self):
        """The number of entries in the history, including entries that have
        been undone and can be redone."""
        return len(self._entries)

    def __bool__(self):
        return bool(self._entries)

    @property
    def max_size(self):
        if self._max_size is None:
            return DEFAULT_MAX_SIZE
        if callable(self._max_size):
            return max(int(self._max_size()), 1)
        return self._max_size

    @property
    def size(self):
        """The combined size of all entries in the history."""
        return sum(entry.size for entry in self._entries)

    @property
    def index(self):
        """The index of the entry that was last applied, or -1 if no entry
        has been applied."""
        return self._index

    def can_undo(self):
        return self._index >= 0

    def can_redo(self):
        return self._index < len(self._entries) - 1

    def clear(self):
        self._entries = []
        self._index = -1

    def push(self, before, after, label='', coalesce_key=''):
        """Adds a change to the history.

        If `coalesce_key` is given and matches the key of the entry at the
        current index, the new entry is merged into it (the before state of
        the old entry is kept, the after state of the new entry is taken), so
        that a sequence of related changes can be undone in one go. This
        never happens across an undo boundary: after an undo, the entry at
        the index has already been undone, so the new entry replaces the redo
        branch instead of being merged.

        Parameters
        ----------
        before : str
            The script of the experiment before the change.
        after : str
            The script of the experiment after the change.
        label : str, optional
            A short human-readable description of the change.
        coalesce_key : str, optional
            A key that identifies the kind of change and the item that it
            applies to.

        Returns
        -------
        bool
            True if the entry was merged into the previous entry, False if it
            was appended as a new entry.
        """
        if before == after:
            # Nothing changed, so there is nothing to undo.
            return False
        coalesce = (
            bool(coalesce_key)
            and self.can_undo()
            and self._entries[self._index].coalesce_key == coalesce_key
        )
        if coalesce:
            entry = self._entries[self._index]
            if entry.after == after:
                return True
            self._entries[self._index] = ChangeSet(
                before=entry.before,
                after=after,
                label=label or entry.label,
                coalesce_key=coalesce_key,
            )
            return True
        # Any new entry invalidates the redo branch.
        del self._entries[self._index + 1 :]
        self._entries.append(
            ChangeSet(
                before=before, after=after, label=label, coalesce_key=coalesce_key
            )
        )
        self._index = len(self._entries) - 1
        self._trim()
        return False

    def _trim(self):
        """Removes the oldest entries until the history fits within the
        maximum size."""
        # The most recent entry is never removed, even if it is larger than
        # the maximum size on its own, so that the last change can always be
        # undone.
        while len(self._entries) > 1 and self.size > self.max_size:
            self._entries.pop(0)
            self._index -= 1

    def undo(self):
        """Returns the entry that should be undone, and moves the index back.

        Returns
        -------
        ChangeSet, NoneType
            The ChangeSet to undo (whose `before` state should be restored),
            or None if there is nothing to undo.
        """
        if not self.can_undo():
            return None
        entry = self._entries[self._index]
        self._index -= 1
        return entry

    def redo(self):
        """Returns the entry that should be redone, and moves the index
        forward.

        Returns
        -------
        ChangeSet, NoneType
            The ChangeSet to redo (whose `after` state should be restored), or
            None if there is nothing to redo.
        """
        if not self.can_redo():
            return None
        self._index += 1
        return self._entries[self._index]

    def peek(self, direction='undo'):
        """Returns the entry that would be undone or redone next, without
        changing the history.

        Parameters
        ----------
        direction : str, optional
            'undo' or 'redo'.

        Returns
        -------
        ChangeSet, NoneType
        """
        if direction == 'undo':
            if self.can_undo():
                return self._entries[self._index]
            return None
        if direction == 'redo':
            if self.can_redo():
                return self._entries[self._index + 1]
            return None
        raise ValueError(f'Invalid direction: {direction}')

    def undo_labels(self):
        """Returns the labels of all entries, oldest first."""
        return [entry.label for entry in self._entries]

    def __iter__(self):
        return iter(self._entries)
