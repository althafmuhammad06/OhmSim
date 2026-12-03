"""Circuit file I/O, undo/redo history, and educational demo presets."""

from circuit_sim.io.history import HistoryEntry, HistoryManager
from circuit_sim.io.presets import (
    DEMO_PRESETS,
    get_demo_circuit,
    get_demo_scope_nodes,
)
from circuit_sim.io.serializer import (
    SCHEMA_VERSION,
    circuit_from_dict,
    circuit_to_dict,
    load_circuit,
    save_circuit,
)

__all__ = [
    "DEMO_PRESETS",
    "HistoryEntry",
    "HistoryManager",
    "SCHEMA_VERSION",
    "circuit_from_dict",
    "circuit_to_dict",
    "get_demo_circuit",
    "get_demo_scope_nodes",
    "load_circuit",
    "save_circuit",
]
