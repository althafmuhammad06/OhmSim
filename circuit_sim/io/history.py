"""Snapshot-based Undo/Redo history manager for Circuit objects."""

import copy
from dataclasses import dataclass
from typing import Any

from circuit_sim.io.serializer import circuit_from_dict, circuit_to_dict
from circuit_sim.models import Circuit


@dataclass(frozen=True)
class HistoryEntry:
    """A single serialized circuit snapshot with a human-readable action label."""

    snapshot: dict[str, Any]
    description: str


class HistoryManager:
    """Manages undo and redo history using serialized Circuit snapshots.

    Independent of the GUI so it can be unit-tested directly and reused
    for any circuit editing action (place, move, wire, delete, edit, etc.).
    """

    def __init__(
        self, initial_circuit: Circuit, max_history: int = 50
    ) -> None:
        if max_history < 2:
            raise ValueError(f"max_history must be at least 2, got {max_history}.")
        self.max_history: int = max_history
        self._states: list[HistoryEntry] = []
        self._index: int = -1
        self.reset(initial_circuit)

    def reset(
        self, circuit: Circuit, description: str = "Initial state"
    ) -> None:
        """Clear all history and set the given circuit as the new baseline."""
        self._states = [
            HistoryEntry(
                snapshot=circuit_to_dict(circuit),
                description=description,
            )
        ]
        self._index = 0

    @property
    def can_undo(self) -> bool:
        """Return True if at least one previous state is available."""
        return self._index > 0

    @property
    def can_redo(self) -> bool:
        """Return True if at least one undone state can be re-applied."""
        return self._index < len(self._states) - 1

    def push(self, circuit: Circuit, description: str) -> bool:
        """Record a new snapshot after an edit, clearing any redo history.

        Returns False and skips recording if the circuit state is identical
        to the current snapshot (no-op edit).
        """
        new_snapshot = circuit_to_dict(circuit)
        if self._index >= 0 and new_snapshot == self._states[self._index].snapshot:
            return False

        # Any new action after an undo discards the redo branch.
        del self._states[self._index + 1 :]
        self._states.append(HistoryEntry(snapshot=new_snapshot, description=description))

        if len(self._states) > self.max_history:
            self._states.pop(0)

        self._index = len(self._states) - 1
        return True

    def undo(self) -> tuple[Circuit, str] | None:
        """Step back one snapshot and return (restored_circuit, undone_action_label).

        Returns None safely when there is nothing to undo.
        """
        if not self.can_undo:
            return None
        undone_label = self._states[self._index].description
        self._index -= 1
        restored = circuit_from_dict(copy.deepcopy(self._states[self._index].snapshot))
        return (restored, undone_label)

    def redo(self) -> tuple[Circuit, str] | None:
        """Step forward one snapshot and return (restored_circuit, redone_action_label).

        Returns None safely when there is nothing to redo.
        """
        if not self.can_redo:
            return None
        self._index += 1
        entry = self._states[self._index]
        restored = circuit_from_dict(copy.deepcopy(entry.snapshot))
        return (restored, entry.description)
