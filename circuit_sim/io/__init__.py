"""Circuit file I/O and educational demo presets."""

from circuit_sim.io.presets import DEMO_PRESETS, get_demo_circuit
from circuit_sim.io.serializer import (
    SCHEMA_VERSION,
    circuit_from_dict,
    circuit_to_dict,
    load_circuit,
    save_circuit,
)

__all__ = [
    "DEMO_PRESETS",
    "SCHEMA_VERSION",
    "circuit_from_dict",
    "circuit_to_dict",
    "get_demo_circuit",
    "load_circuit",
    "save_circuit",
]
