"""JSON serialization and deserialization for Circuit objects."""

import json
from pathlib import Path
from typing import Any

from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
    Circuit,
    Component,
    DCVoltageSource,
    DEFAULT_WIRE_COLOR,
    Diode,
    Ground,
    Inductor,
    Lamp,
    LED,
    Resistor,
    Switch,
)

SCHEMA_VERSION: int = 2
SUPPORTED_SCHEMA_VERSIONS: frozenset[int] = frozenset({1, 2})


def _serialize_component(comp: Component) -> dict[str, Any]:
    """Convert a Component instance into a JSON-compatible dictionary."""
    base: dict[str, Any] = {
        "component_id": comp.component_id,
        "name": comp.name,
        "grid_x": comp.grid_x,
        "grid_y": comp.grid_y,
        "rotation": comp.rotation,
    }

    if isinstance(comp, Lamp):
        # Check Lamp before Resistor because Lamp subclasses Resistor.
        base["type"] = "lamp"
        base["properties"] = {
            "rated_voltage": comp.rated_voltage,
            "rated_power": comp.rated_power,
        }
    elif isinstance(comp, Resistor):
        base["type"] = "resistor"
        base["properties"] = {"resistance": comp.resistance}
    elif isinstance(comp, Capacitor):
        base["type"] = "capacitor"
        base["properties"] = {"capacitance": comp.capacitance}
    elif isinstance(comp, Inductor):
        base["type"] = "inductor"
        base["properties"] = {"inductance": comp.inductance}
    elif isinstance(comp, DCVoltageSource):
        base["type"] = "dc_source"
        base["properties"] = {
            "voltage": comp.voltage,
            "source_type": comp.source_type,
            "internal_resistance": comp.internal_resistance,
        }
    elif isinstance(comp, ACVoltageSource):
        base["type"] = "ac_source"
        base["properties"] = {
            "amplitude": comp.amplitude,
            "frequency": comp.frequency,
            "waveform": comp.waveform,
            "dc_offset": comp.dc_offset,
            "phase_deg": comp.phase_deg,
            "internal_resistance": comp.internal_resistance,
        }
    elif isinstance(comp, Ground):
        base["type"] = "ground"
        base["properties"] = {}
    elif isinstance(comp, Switch):
        base["type"] = "switch"
        base["properties"] = {"is_closed": comp.is_closed}
    elif isinstance(comp, LED):
        # Check LED before Diode because LED subclasses Diode.
        base["type"] = "led"
        base["properties"] = {
            "color": comp.color,
            "forward_voltage": comp.forward_voltage,
            "min_current": comp.min_current,
            "max_current": comp.max_current,
            "on_resistance": comp.on_resistance,
        }
    elif isinstance(comp, Diode):
        base["type"] = "diode"
        base["properties"] = {
            "diode_type": comp.diode_type,
            "forward_voltage": comp.forward_voltage,
            "on_resistance": comp.on_resistance,
        }
    else:
        raise TypeError(f"Unsupported component class: {type(comp).__name__}")

    return base


def _deserialize_component(item: dict[str, Any]) -> Component:
    """Reconstruct a validated Component instance from a parsed JSON dictionary."""
    try:
        comp_type = item["type"]
        comp_id = str(item["component_id"])
        name = str(item.get("name", comp_id))
        grid_x = int(item.get("grid_x", 0))
        grid_y = int(item.get("grid_y", 0))
        rotation = int(item.get("rotation", 0))
        props = dict(item.get("properties", {}))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid component entry in circuit file: {exc}") from exc

    common = {
        "component_id": comp_id,
        "name": name,
        "grid_x": grid_x,
        "grid_y": grid_y,
        "rotation": rotation,
    }

    if comp_type == "lamp":
        return Lamp(
            rated_voltage=float(props.get("rated_voltage", 10.0)),
            rated_power=float(props.get("rated_power", 1.0)),
            **common,
        )
    if comp_type == "resistor":
        return Resistor(resistance=float(props["resistance"]), **common)
    if comp_type == "capacitor":
        return Capacitor(capacitance=float(props["capacitance"]), **common)
    if comp_type == "inductor":
        return Inductor(inductance=float(props["inductance"]), **common)
    if comp_type == "dc_source":
        return DCVoltageSource(
            voltage=float(props["voltage"]),
            source_type=str(props.get("source_type", "battery")),
            internal_resistance=float(props.get("internal_resistance", 0.0)),
            **common,
        )
    if comp_type == "ac_source":
        return ACVoltageSource(
            amplitude=float(props.get("amplitude", 10.0)),
            frequency=float(props.get("frequency", 50.0)),
            waveform=str(props.get("waveform", "sine")),
            dc_offset=float(props.get("dc_offset", 0.0)),
            phase_deg=float(props.get("phase_deg", 0.0)),
            internal_resistance=float(props.get("internal_resistance", 0.0)),
            **common,
        )
    if comp_type == "ground":
        return Ground(**common)
    if comp_type == "switch":
        return Switch(is_closed=bool(props.get("is_closed", False)), **common)
    if comp_type == "led":
        return LED(
            color=str(props.get("color", "red")),
            forward_voltage=float(props["forward_voltage"])
            if "forward_voltage" in props
            else None,
            min_current=float(props.get("min_current", 0.001)),
            max_current=float(props.get("max_current", 0.025)),
            on_resistance=float(props.get("on_resistance", 1.0)),
            **common,
        )
    if comp_type == "diode":
        return Diode(
            diode_type=str(props.get("diode_type", "silicon")),
            forward_voltage=float(props["forward_voltage"])
            if "forward_voltage" in props
            else None,
            on_resistance=float(props.get("on_resistance", 1.0)),
            **common,
        )

    raise ValueError(f"Unknown component type '{comp_type}' in circuit file.")


def circuit_to_dict(circuit: Circuit) -> dict[str, Any]:
    """Serialize a Circuit into a schema-versioned dictionary."""
    return {
        "schema_version": SCHEMA_VERSION,
        "name": circuit.name,
        "components": [
            _serialize_component(comp) for comp in circuit.components.values()
        ],
        "wires": [
            {
                "start_component_id": wire.start_component_id,
                "start_terminal": wire.start_terminal,
                "end_component_id": wire.end_component_id,
                "end_terminal": wire.end_terminal,
                "color": wire.color,
                "waypoints": [[gx, gy] for gx, gy in wire.waypoints],
            }
            for wire in circuit.wires.values()
        ],
    }


def circuit_from_dict(data: dict[str, Any]) -> Circuit:
    """Build a Circuit from a parsed JSON dictionary (supports Schema v1 and v2)."""
    if not isinstance(data, dict):
        raise ValueError("Circuit JSON root must be an object.")

    version = data.get("schema_version")
    if version not in SUPPORTED_SCHEMA_VERSIONS:
        supported = ", ".join(str(v) for v in sorted(SUPPORTED_SCHEMA_VERSIONS))
        raise ValueError(
            f"Unsupported circuit schema_version: {version!r} "
            f"(supported versions: {supported})."
        )

    components_raw = data.get("components")
    wires_raw = data.get("wires")
    if not isinstance(components_raw, list) or not isinstance(wires_raw, list):
        raise ValueError("Circuit file must contain 'components' and 'wires' lists.")

    circuit = Circuit(name=str(data.get("name", "Loaded Circuit")))

    for item in components_raw:
        if not isinstance(item, dict):
            raise ValueError("Each entry in 'components' must be an object.")
        circuit.add_component(_deserialize_component(item))

    for wire_item in wires_raw:
        if not isinstance(wire_item, dict):
            raise ValueError("Each entry in 'wires' must be an object.")
        try:
            raw_waypoints = wire_item.get("waypoints", [])
            if not isinstance(raw_waypoints, list):
                raise ValueError("Wire 'waypoints' must be a list of [x, y] pairs.")
            waypoints: list[tuple[int, int]] = []
            for pt in raw_waypoints:
                if not isinstance(pt, (list, tuple)) or len(pt) != 2:
                    raise ValueError(f"Invalid waypoint entry: {pt!r}")
                waypoints.append((int(pt[0]), int(pt[1])))

            color = str(wire_item.get("color", DEFAULT_WIRE_COLOR))
            circuit.connect(
                str(wire_item["start_component_id"]),
                str(wire_item["start_terminal"]),
                str(wire_item["end_component_id"]),
                str(wire_item["end_terminal"]),
                color=color,
                waypoints=waypoints,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid wire entry in circuit file: {exc}") from exc

    return circuit


def save_circuit(circuit: Circuit, filepath: str | Path) -> None:
    """Write a Circuit to disk as formatted UTF-8 JSON."""
    path = Path(filepath)
    payload = circuit_to_dict(circuit)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def load_circuit(filepath: str | Path) -> Circuit:
    """Read and validate a Circuit JSON file from disk."""
    path = Path(filepath)
    try:
        raw_text = path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"File is not valid JSON: {exc}") from exc
    return circuit_from_dict(data)
