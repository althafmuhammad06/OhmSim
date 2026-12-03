"""Modified Nodal Analysis (MNA) DC circuit solver with diode/LED iteration."""

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from circuit_sim.engine.diagnostics import validate_circuit
from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
    Circuit,
    Component,
    DCVoltageSource,
    Diode,
    Ground,
    Inductor,
    LED,
    Resistor,
    Switch,
)

# Small realistic resistance for closed switches and DC steady-state inductors.
CLOSED_BRANCH_RESISTANCE: float = 1e-3  # 1 milliohm

# Tiny stabilization conductance applied ONLY to floating nodes (no DC path to GND).
FLOATING_NODE_GMIN: float = 1e-10  # 10 gigaohm to ground

# Safety threshold for flagging accidental short circuits in warnings.
SHORT_CIRCUIT_CURRENT_A: float = 100.0

# Numerical tolerances.
VOLTAGE_TOL: float = 1e-6
CURRENT_TOL: float = 1e-9
ACTIVE_CURRENT_THRESHOLD: float = 1e-7


def _source_dc_value(source: DCVoltageSource | ACVoltageSource) -> float:
    """Return the DC operating-point voltage of a DC or AC voltage source."""
    if isinstance(source, ACVoltageSource):
        return source.dc_offset
    return source.voltage


@dataclass
class ComponentReading:
    """Computed DC electrical values for a single component."""

    component_id: str
    voltage_drop: float
    current: float
    power: float
    state: str


@dataclass
class SimulationResult:
    """Output returned by the DC simulation engine."""

    converged: bool
    node_voltages: dict[str, float] = field(default_factory=dict)
    component_readings: dict[str, ComponentReading] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    iterations: int = 0


class DCSolver:
    """Pure-Python DC steady-state solver using Modified Nodal Analysis (MNA).

    Educational modeling notes:
        - Resistors obey ideal Ohm's law (V = I * R).
        - Capacitors act as open circuits in DC steady state.
        - Inductors act as low-resistance shorts (1 mOhm) in DC steady state.
        - Switches act as open circuits (OPEN) or 1 mOhm shorts (CLOSED).
        - AC sources evaluate at their DC offset during DC operating-point analysis.
        - Diodes and LEDs use an iterative piecewise-linear threshold model
          (Vf in series with on_resistance when conducting; open when blocking).
    """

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
            if isinstance(comp, ACVoltageSource) and self._is_connected(comp)
        ]
        if ac_sources:
            names = ", ".join(sorted(ac_sources))
            warnings.append(
                f"AC source(s) ({names}) present: DC solver evaluates DC offset only "
                f"(time-varying transient analysis arrives in Milestone 6b)."
            )

        # Collect connected diode/LED components that need ON/OFF state iteration.
        diodes = [
            comp
            for comp in circuit.components.values()
            if isinstance(comp, Diode) and self._is_connected(comp)
        ]

        # Initial guess: start with all diodes OFF.
        diode_states: dict[str, bool] = {d.component_id: False for d in diodes}
        seen_state_tuples: set[tuple[bool, ...]] = set()

        node_voltages: dict[str, float] = {}
        source_currents: dict[str, float] = {}
        iterations_used = 0
        converged = False

        for iteration in range(1, self.max_iterations + 1):
            iterations_used = iteration
            state_tuple = tuple(diode_states[d.component_id] for d in diodes)
            seen_state_tuples.add(state_tuple)

            try:
                node_voltages, source_currents = self._solve_linear_mna(
                    circuit, diode_states
                )
            except np.linalg.LinAlgError:
                return SimulationResult(
                    converged=False,
                    warnings=warnings,
                    errors=[
                        "Circuit matrix is singular and cannot be solved. "
                        "Check for short-circuited or conflicting parallel voltage sources."
                    ],
                    iterations=iterations_used,
                )

            if not diodes:
                converged = True
                break

            # Verify whether every diode's assumed ON/OFF state matches the solution.
            inconsistent: list[str] = []
            for diode in diodes:
                v_a = node_voltages.get(diode.get_terminal("anode").node_id or "", 0.0)
                v_c = node_voltages.get(diode.get_terminal("cathode").node_id or "", 0.0)
                v_drop = v_a - v_c
                is_on = diode_states[diode.component_id]

                if is_on:
                    i_diode = (v_drop - diode.forward_voltage) / diode.on_resistance
                    if i_diode < -CURRENT_TOL:
                        inconsistent.append(diode.component_id)
                else:
                    if v_drop > diode.forward_voltage + VOLTAGE_TOL:
                        inconsistent.append(diode.component_id)

            if not inconsistent:
                converged = True
                break

            candidate = dict(diode_states)
            for comp_id in inconsistent:
                candidate[comp_id] = not candidate[comp_id]

            candidate_tuple = tuple(candidate[d.component_id] for d in diodes)
            if candidate_tuple in seen_state_tuples:
                first_id = inconsistent[0]
                diode_states[first_id] = not diode_states[first_id]
            else:
                diode_states = candidate

        if not converged:
            return SimulationResult(
                converged=False,
                node_voltages=node_voltages,
                warnings=warnings,
                errors=[
                    f"Diode states did not converge within {self.max_iterations} iterations."
                ],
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
        )

    def _is_connected(self, component: Component) -> bool:
        """Return True if all terminals of the component belong to electrical nodes."""
        return all(term.node_id is not None for term in component.terminals.values())

    def _find_grounded_nodes(
        self, circuit: Circuit, diode_states: dict[str, bool]
    ) -> set[str]:
        """Use BFS from GND to find all nodes with a DC conducting path to ground."""
        adjacency: dict[str, set[str]] = {}

        def add_edge(n1: str | None, n2: str | None) -> None:
            if n1 is None or n2 is None or n1 == n2:
                return
            adjacency.setdefault(n1, set()).add(n2)
            adjacency.setdefault(n2, set()).add(n1)

        for comp in circuit.components.values():
            if not self._is_connected(comp):
                continue

            if isinstance(comp, Resistor):
                add_edge(comp.get_terminal("a").node_id, comp.get_terminal("b").node_id)
            elif isinstance(comp, Inductor):
                add_edge(comp.get_terminal("a").node_id, comp.get_terminal("b").node_id)
            elif isinstance(comp, Switch) and comp.is_closed:
                add_edge(comp.get_terminal("a").node_id, comp.get_terminal("b").node_id)
            elif isinstance(comp, (DCVoltageSource, ACVoltageSource)):
                add_edge(
                    comp.get_terminal("pos").node_id, comp.get_terminal("neg").node_id
                )
            elif isinstance(comp, Diode) and diode_states.get(comp.component_id, False):
                add_edge(
                    comp.get_terminal("anode").node_id,
                    comp.get_terminal("cathode").node_id,
                )

        visited: set[str] = {"GND"}
        queue: deque[str] = deque(["GND"])
        while queue:
            current = queue.popleft()
            for neighbor in adjacency.get(current, ()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        return visited

    def _solve_linear_mna(
        self, circuit: Circuit, diode_states: dict[str, bool]
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Assemble and solve the linear MNA matrix A*x = b for fixed diode states."""
        non_ground_nodes = sorted(
            node_id for node_id in circuit.nodes if node_id != "GND"
        )
        node_index = {node_id: idx for idx, node_id in enumerate(non_ground_nodes)}
        num_nodes = len(non_ground_nodes)

        # Ideal voltage sources (internal_resistance == 0) add extra current variables.
        ideal_sources = [
            comp
            for comp in circuit.components.values()
            if isinstance(comp, (DCVoltageSource, ACVoltageSource))
            and comp.internal_resistance == 0.0
            and self._is_connected(comp)
        ]
        num_sources = len(ideal_sources)
        matrix_size = num_nodes + num_sources

        if matrix_size == 0:
            return {"GND": 0.0}, {}

        a_mat = np.zeros((matrix_size, matrix_size), dtype=float)
        b_vec = np.zeros(matrix_size, dtype=float)

        def stamp_conductance(n1: str | None, n2: str | None, g_val: float) -> None:
            i = node_index.get(n1) if n1 is not None else None
            j = node_index.get(n2) if n2 is not None else None
            if i is not None:
                a_mat[i, i] += g_val
            if j is not None:
                a_mat[j, j] += g_val
            if i is not None and j is not None:
                a_mat[i, j] -= g_val
                a_mat[j, i] -= g_val

        # Stamp passive and nonlinear (linearized) two-terminal components.
        for comp in circuit.components.values():
            if not self._is_connected(comp):
                continue

            if isinstance(comp, Resistor):
                stamp_conductance(
                    comp.get_terminal("a").node_id,
                    comp.get_terminal("b").node_id,
                    1.0 / comp.resistance,
                )
            elif isinstance(comp, Inductor):
                stamp_conductance(
                    comp.get_terminal("a").node_id,
                    comp.get_terminal("b").node_id,
                    1.0 / CLOSED_BRANCH_RESISTANCE,
                )
            elif isinstance(comp, Switch) and comp.is_closed:
                stamp_conductance(
                    comp.get_terminal("a").node_id,
                    comp.get_terminal("b").node_id,
                    1.0 / CLOSED_BRANCH_RESISTANCE,
                )
            elif (
                isinstance(comp, (DCVoltageSource, ACVoltageSource))
                and comp.internal_resistance > 0.0
            ):
                p_node = comp.get_terminal("pos").node_id
                n_node = comp.get_terminal("neg").node_id
                g_int = 1.0 / comp.internal_resistance
                i_norton = _source_dc_value(comp) * g_int
                stamp_conductance(p_node, n_node, g_int)
                if p_node in node_index:
                    b_vec[node_index[p_node]] += i_norton
                if n_node in node_index:
                    b_vec[node_index[n_node]] -= i_norton
            elif isinstance(comp, Diode) and diode_states.get(comp.component_id, False):
                a_node = comp.get_terminal("anode").node_id
                c_node = comp.get_terminal("cathode").node_id
                g_on = 1.0 / comp.on_resistance
                stamp_conductance(a_node, c_node, g_on)
                if a_node in node_index:
                    b_vec[node_index[a_node]] += g_on * comp.forward_voltage
                if c_node in node_index:
                    b_vec[node_index[c_node]] -= g_on * comp.forward_voltage

        # Stamp ideal voltage sources (current convention: positive = delivered out of pos).
        for src_offset, source in enumerate(ideal_sources):
            row = num_nodes + src_offset
            p_node = source.get_terminal("pos").node_id
            n_node = source.get_terminal("neg").node_id
            if p_node in node_index:
                p_idx = node_index[p_node]
                a_mat[p_idx, row] -= 1.0
                a_mat[row, p_idx] += 1.0
            if n_node in node_index:
                n_idx = node_index[n_node]
                a_mat[n_idx, row] += 1.0
                a_mat[row, n_idx] -= 1.0
            b_vec[row] += _source_dc_value(source)

        # Anchor floating nodes (isolated by open switches, capacitors, or off diodes).
        grounded_nodes = self._find_grounded_nodes(circuit, diode_states)
        for node_id, idx in node_index.items():
            if node_id not in grounded_nodes:
                a_mat[idx, idx] += FLOATING_NODE_GMIN

        solution = np.linalg.solve(a_mat, b_vec)

        node_voltages: dict[str, float] = {"GND": 0.0}
        for node_id, idx in node_index.items():
            val = float(solution[idx])
            node_voltages[node_id] = 0.0 if abs(val) < 1e-12 else val

        source_currents: dict[str, float] = {}
        for src_offset, source in enumerate(ideal_sources):
            curr = float(solution[num_nodes + src_offset])
            source_currents[source.component_id] = 0.0 if abs(curr) < 1e-12 else curr

        return node_voltages, source_currents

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

            if not self._is_connected(comp):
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

            if isinstance(comp, Resistor):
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
            )

        return readings
