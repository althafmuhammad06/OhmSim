"""Modified Nodal Analysis (MNA) DC steady-state circuit solver."""

from dataclasses import dataclass, field

from circuit_sim.engine.diagnostics import validate_circuit
from circuit_sim.engine.mna_core import (
    ACTIVE_CURRENT_THRESHOLD,
    CLOSED_BRANCH_RESISTANCE,
    FLOATING_NODE_GMIN,
    SHORT_CIRCUIT_CURRENT_A,
    VOLTAGE_TOL,
    is_component_connected,
    solve_nonlinear_step,
)
from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
    Circuit,
    DCVoltageSource,
    Diode,
    Ground,
    Inductor,
    Lamp,
    LED,
    Resistor,
    Switch,
)


def _source_dc_value(source: DCVoltageSource | ACVoltageSource) -> float:
    """Return the DC operating-point voltage of a DC or AC voltage source."""
    if isinstance(source, ACVoltageSource):
        return source.dc_offset
    return source.voltage


@dataclass
class ComponentReading:
    """Computed electrical values for a single component (DC or AC steady-state)."""

    component_id: str
    voltage_drop: float
    current: float
    power: float
    state: str
    average_voltage: float = 0.0
    average_current: float = 0.0
    peak_voltage: float = 0.0
    peak_current: float = 0.0
    is_ac: bool = False


@dataclass
class SimulationResult:
    """Output returned by the DC (or base transient) simulation engine."""

    converged: bool
    node_voltages: dict[str, float] = field(default_factory=dict)
    component_readings: dict[str, ComponentReading] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    iterations: int = 0
    analysis_mode: str = "DC"


class DCSolver:
    """Pure-Python DC steady-state solver using Modified Nodal Analysis (MNA)."""

    def __init__(self, max_iterations: int = 50) -> None:
        self.max_iterations: int = max_iterations

    def solve(self, circuit: Circuit) -> SimulationResult:
        """Solve DC node voltages, branch currents, and component states."""
        circuit.reset_simulation_states()
        report = validate_circuit(circuit)

        if not report.is_valid:
            return SimulationResult(
                converged=False,
                warnings=list(report.warnings),
                errors=list(report.errors),
            )

        warnings = list(report.warnings)

        ac_sources = [
            comp.component_id
            for comp in circuit.components.values()
            if isinstance(comp, ACVoltageSource) and is_component_connected(comp)
        ]
        if ac_sources:
            names = ", ".join(sorted(ac_sources))
            warnings.append(
                f"AC source(s) ({names}) present: DC solver evaluates DC offset only "
                f"(use TransientSolver from Milestone 6b for AC waveform analysis)."
            )

        source_voltages = {
            comp_id: _source_dc_value(comp)
            for comp_id, comp in circuit.components.items()
            if isinstance(comp, (DCVoltageSource, ACVoltageSource))
            and is_component_connected(comp)
        }

        (
            converged,
            node_voltages,
            source_currents,
            diode_states,
            iterations_used,
            error_msg,
        ) = solve_nonlinear_step(
            circuit=circuit,
            source_voltages=source_voltages,
            max_iterations=self.max_iterations,
            initial_diode_states=None,
            cap_companions=None,
            ind_companions=None,
        )

        if not converged:
            return SimulationResult(
                converged=False,
                node_voltages=node_voltages,
                warnings=warnings,
                errors=[error_msg],
                iterations=iterations_used,
            )

        readings = self._compute_component_readings(
            circuit, node_voltages, source_currents, diode_states, warnings
        )

        return SimulationResult(
            converged=True,
            node_voltages=node_voltages,
            component_readings=readings,
            warnings=warnings,
            errors=[],
            iterations=iterations_used,
            analysis_mode="DC",
        )

    def _compute_component_readings(
        self,
        circuit: Circuit,
        node_voltages: dict[str, float],
        source_currents: dict[str, float],
        diode_states: dict[str, bool],
        warnings: list[str],
    ) -> dict[str, ComponentReading]:
        """Calculate voltage drop, current, power, and readable state per component."""
        readings: dict[str, ComponentReading] = {}

        for comp_id, comp in circuit.components.items():
            if isinstance(comp, Ground):
                comp.voltage_drop = 0.0
                comp.current = 0.0
                comp.state = "REFERENCE"
                readings[comp_id] = ComponentReading(comp_id, 0.0, 0.0, 0.0, "REFERENCE")
                continue

            if not is_component_connected(comp):
                comp.voltage_drop = 0.0
                comp.current = 0.0
                comp.state = "UNCONNECTED"
                readings[comp_id] = ComponentReading(
                    comp_id, 0.0, 0.0, 0.0, "UNCONNECTED"
                )
                continue

            v_drop = 0.0
            current = 0.0
            state = "IDLE"

            if isinstance(comp, Lamp):
                v_a = node_voltages[comp.get_terminal("a").node_id or "GND"]
                v_b = node_voltages[comp.get_terminal("b").node_id or "GND"]
                v_drop = v_a - v_b
                current = v_drop / comp.resistance
                power_val = abs(v_drop * current)
                ratio = power_val / comp.rated_power
                comp.brightness = ratio
                if ratio > 1.5:
                    state = "OVERLOAD"
                    warnings.append(
                        f"Overload on {comp_id}: {power_val:.2f} W exceeds "
                        f"rated {comp.rated_power:g} W ({comp.rated_voltage:g} V)."
                    )
                elif ratio >= 0.35:
                    state = "LIT"
                elif ratio >= 0.05:
                    state = "DIM"
                else:
                    state = "OFF"

            elif isinstance(comp, Resistor):
                v_a = node_voltages[comp.get_terminal("a").node_id or "GND"]
                v_b = node_voltages[comp.get_terminal("b").node_id or "GND"]
                v_drop = v_a - v_b
                current = v_drop / comp.resistance
                state = "ACTIVE" if abs(current) > ACTIVE_CURRENT_THRESHOLD else "IDLE"

            elif isinstance(comp, Capacitor):
                v_a = node_voltages[comp.get_terminal("a").node_id or "GND"]
                v_b = node_voltages[comp.get_terminal("b").node_id or "GND"]
                v_drop = v_a - v_b
                current = 0.0
                state = "DC_OPEN"

            elif isinstance(comp, Inductor):
                v_a = node_voltages[comp.get_terminal("a").node_id or "GND"]
                v_b = node_voltages[comp.get_terminal("b").node_id or "GND"]
                v_drop = v_a - v_b
                current = v_drop / CLOSED_BRANCH_RESISTANCE
                state = "DC_SHORT"

            elif isinstance(comp, Switch):
                v_a = node_voltages[comp.get_terminal("a").node_id or "GND"]
                v_b = node_voltages[comp.get_terminal("b").node_id or "GND"]
                v_drop = v_a - v_b
                if comp.is_closed:
                    current = v_drop / CLOSED_BRANCH_RESISTANCE
                    state = "CLOSED"
                else:
                    current = 0.0
                    state = "OPEN"

            elif isinstance(comp, (DCVoltageSource, ACVoltageSource)):
                v_pos = node_voltages[comp.get_terminal("pos").node_id or "GND"]
                v_neg = node_voltages[comp.get_terminal("neg").node_id or "GND"]
                v_drop = v_pos - v_neg
                dc_val = _source_dc_value(comp)
                if comp.internal_resistance == 0.0:
                    current = source_currents.get(comp_id, 0.0)
                else:
                    current = (dc_val - v_drop) / comp.internal_resistance
                state = "DC_OFFSET" if isinstance(comp, ACVoltageSource) else "ACTIVE"

            elif isinstance(comp, LED):
                v_a = node_voltages[comp.get_terminal("anode").node_id or "GND"]
                v_c = node_voltages[comp.get_terminal("cathode").node_id or "GND"]
                v_drop = v_a - v_c
                is_on = diode_states.get(comp_id, False)
                current = (
                    max(0.0, (v_drop - comp.forward_voltage) / comp.on_resistance)
                    if is_on
                    else 0.0
                )
                if current > comp.max_current:
                    state = "OVERCURRENT"
                    warnings.append(
                        f"Overcurrent on {comp_id}: {current * 1000:.2f} mA exceeds "
                        f"rated maximum of {comp.max_current * 1000:.1f} mA."
                    )
                elif current >= comp.min_current:
                    state = "LIT"
                elif current > 1e-6:
                    state = "DIM"
                elif v_drop < -VOLTAGE_TOL:
                    state = "REVERSE_BIASED"
                else:
                    state = "OFF"

            elif isinstance(comp, Diode):
                v_a = node_voltages[comp.get_terminal("anode").node_id or "GND"]
                v_c = node_voltages[comp.get_terminal("cathode").node_id or "GND"]
                v_drop = v_a - v_c
                is_on = diode_states.get(comp_id, False)
                current = (
                    max(0.0, (v_drop - comp.forward_voltage) / comp.on_resistance)
                    if is_on
                    else 0.0
                )
                if is_on and current > ACTIVE_CURRENT_THRESHOLD:
                    state = "FORWARD_BIASED"
                elif v_drop < -VOLTAGE_TOL:
                    state = "REVERSE_BIASED"
                else:
                    state = "CUTOFF"

            if abs(current) > SHORT_CIRCUIT_CURRENT_A:
                warnings.append(
                    f"Possible short circuit: {comp_id} current is {abs(current):.2f} A "
                    f"(exceeds {SHORT_CIRCUIT_CURRENT_A:g} A)."
                )

            power = v_drop * current
            comp.voltage_drop = v_drop
            comp.current = current
            comp.state = state

            readings[comp_id] = ComponentReading(
                component_id=comp_id,
                voltage_drop=v_drop,
                current=current,
                power=power,
                state=state,
                average_voltage=v_drop,
                average_current=current,
                peak_voltage=abs(v_drop),
                peak_current=abs(current),
                is_ac=False,
            )

        return readings


__all__ = [
    "CLOSED_BRANCH_RESISTANCE",
    "ComponentReading",
    "DCSolver",
    "FLOATING_NODE_GMIN",
    "SimulationResult",
]
