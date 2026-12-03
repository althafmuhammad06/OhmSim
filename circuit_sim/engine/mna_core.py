"""Shared Modified Nodal Analysis (MNA) linear stamping and diode iteration core."""

from collections import deque

import numpy as np

from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
    Circuit,
    Component,
    DCVoltageSource,
    Diode,
    Inductor,
    Resistor,
    Switch,
)

# Small realistic resistance for closed switches and DC steady-state inductors.
CLOSED_BRANCH_RESISTANCE: float = 1e-3  # 1 milliohm

# Tiny stabilization conductance applied ONLY to floating nodes (no conducting path to GND).
FLOATING_NODE_GMIN: float = 1e-10  # 10 gigaohm to ground

# Safety threshold for flagging accidental short circuits in warnings.
SHORT_CIRCUIT_CURRENT_A: float = 100.0

# Numerical tolerances.
VOLTAGE_TOL: float = 1e-6
CURRENT_TOL: float = 1e-9
ACTIVE_CURRENT_THRESHOLD: float = 1e-7

VoltageSource = DCVoltageSource | ACVoltageSource


def is_component_connected(component: Component) -> bool:
    """Return True if all terminals of `component` belong to electrical nodes."""
    return all(term.node_id is not None for term in component.terminals.values())


def find_grounded_nodes(
    circuit: Circuit,
    diode_states: dict[str, bool],
    include_capacitors: bool = False,
) -> set[str]:
    """Use BFS from GND to find all nodes with a conducting path to ground.

    In DC steady state, capacitors are open (`include_capacitors=False`).
    In transient analysis, capacitors stamp a finite Backward Euler conductance
    G_eq = C / dt (`include_capacitors=True`).
    """
    adjacency: dict[str, set[str]] = {}

    def add_edge(n1: str | None, n2: str | None) -> None:
        if n1 is None or n2 is None or n1 == n2:
            return
        adjacency.setdefault(n1, set()).add(n2)
        adjacency.setdefault(n2, set()).add(n1)

    for comp in circuit.components.values():
        if not is_component_connected(comp):
            continue

        if isinstance(comp, Resistor):
            add_edge(comp.get_terminal("a").node_id, comp.get_terminal("b").node_id)
        elif isinstance(comp, Inductor):
            add_edge(comp.get_terminal("a").node_id, comp.get_terminal("b").node_id)
        elif include_capacitors and isinstance(comp, Capacitor):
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


def solve_linear_mna(
    circuit: Circuit,
    diode_states: dict[str, bool],
    source_voltages: dict[str, float],
    cap_companions: dict[str, tuple[float, float]] | None = None,
    ind_companions: dict[str, tuple[float, float]] | None = None,
) -> tuple[dict[str, float], dict[str, float]]:
    """Assemble and solve A*x = b for fixed diode states and instantaneous sources.

    Args:
        circuit: Circuit graph with rebuilt nodes.
        diode_states: Map of diode component_id -> True (conducting) / False (blocking).
        source_voltages: Instantaneous voltage for every connected DC/AC source.
        cap_companions: Transient Backward Euler map cap_id -> (g_eq, i_eq) where
            i_{a->b} = g_eq * (v_a - v_b) - i_eq. Pass None for DC steady state.
        ind_companions: Transient Backward Euler map ind_id -> (g_eq, i_prev) where
            i_{a->b} = g_eq * (v_a - v_b) + i_prev. Pass None for DC steady state.
    """
    non_ground_nodes = sorted(
        node_id for node_id in circuit.nodes if node_id != "GND"
    )
    node_index = {node_id: idx for idx, node_id in enumerate(non_ground_nodes)}
    num_nodes = len(non_ground_nodes)

    ideal_sources = [
        comp
        for comp in circuit.components.values()
        if isinstance(comp, (DCVoltageSource, ACVoltageSource))
        and comp.internal_resistance == 0.0
        and is_component_connected(comp)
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

    def stamp_rhs_current(n_pos: str | None, n_neg: str | None, current: float) -> None:
        """Add `current` entering n_pos and leaving n_neg on the RHS vector b."""
        if n_pos in node_index:
            b_vec[node_index[n_pos]] += current
        if n_neg in node_index:
            b_vec[node_index[n_neg]] -= current

    for comp in circuit.components.values():
        if not is_component_connected(comp):
            continue

        if isinstance(comp, Resistor):
            stamp_conductance(
                comp.get_terminal("a").node_id,
                comp.get_terminal("b").node_id,
                1.0 / comp.resistance,
            )

        elif isinstance(comp, Capacitor):
            if cap_companions is not None and comp.component_id in cap_companions:
                g_eq, i_eq = cap_companions[comp.component_id]
                a_node = comp.get_terminal("a").node_id
                b_node = comp.get_terminal("b").node_id
                stamp_conductance(a_node, b_node, g_eq)
                stamp_rhs_current(a_node, b_node, i_eq)

        elif isinstance(comp, Inductor):
            a_node = comp.get_terminal("a").node_id
            b_node = comp.get_terminal("b").node_id
            if ind_companions is not None and comp.component_id in ind_companions:
                g_eq, i_prev = ind_companions[comp.component_id]
                stamp_conductance(a_node, b_node, g_eq)
                # KCL leaving node a: g_eq*(v_a - v_b) + i_prev = 0 -> RHS has -i_prev.
                stamp_rhs_current(b_node, a_node, i_prev)
            else:
                stamp_conductance(a_node, b_node, 1.0 / CLOSED_BRANCH_RESISTANCE)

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
            v_src = source_voltages.get(comp.component_id, 0.0)
            stamp_conductance(p_node, n_node, g_int)
            stamp_rhs_current(p_node, n_node, v_src * g_int)

        elif isinstance(comp, Diode) and diode_states.get(comp.component_id, False):
            a_node = comp.get_terminal("anode").node_id
            c_node = comp.get_terminal("cathode").node_id
            g_on = 1.0 / comp.on_resistance
            stamp_conductance(a_node, c_node, g_on)
            stamp_rhs_current(a_node, c_node, g_on * comp.forward_voltage)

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
        b_vec[row] += source_voltages.get(source.component_id, 0.0)

    # Anchor only truly floating nodes with G_min so active nodes keep full precision.
    grounded_nodes = find_grounded_nodes(
        circuit,
        diode_states,
        include_capacitors=(cap_companions is not None),
    )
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


def solve_nonlinear_step(
    circuit: Circuit,
    source_voltages: dict[str, float],
    max_iterations: int = 50,
    initial_diode_states: dict[str, bool] | None = None,
    cap_companions: dict[str, tuple[float, float]] | None = None,
    ind_companions: dict[str, tuple[float, float]] | None = None,
) -> tuple[bool, dict[str, float], dict[str, float], dict[str, bool], int, str]:
    """Iteratively solve diode/LED ON/OFF states for a single DC or transient step.

    Returns:
        (converged, node_voltages, source_currents, diode_states, iterations, error_msg)
    """
    diodes = [
        comp
        for comp in circuit.components.values()
        if isinstance(comp, Diode) and is_component_connected(comp)
    ]

    diode_states: dict[str, bool] = {
        d.component_id: (
            initial_diode_states.get(d.component_id, False)
            if initial_diode_states is not None
            else False
        )
        for d in diodes
    }
    seen_state_tuples: set[tuple[bool, ...]] = set()

    node_voltages: dict[str, float] = {}
    source_currents: dict[str, float] = {}
    iterations_used = 0

    for iteration in range(1, max_iterations + 1):
        iterations_used = iteration
        state_tuple = tuple(diode_states[d.component_id] for d in diodes)
        seen_state_tuples.add(state_tuple)

        try:
            node_voltages, source_currents = solve_linear_mna(
                circuit=circuit,
                diode_states=diode_states,
                source_voltages=source_voltages,
                cap_companions=cap_companions,
                ind_companions=ind_companions,
            )
        except np.linalg.LinAlgError:
            return (
                False,
                {},
                {},
                diode_states,
                iterations_used,
                "Circuit matrix is singular and cannot be solved. "
                "Check for short-circuited or conflicting parallel voltage sources.",
            )

        if not diodes:
            return (True, node_voltages, source_currents, diode_states, iterations_used, "")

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
            return (True, node_voltages, source_currents, diode_states, iterations_used, "")

        candidate = dict(diode_states)
        for comp_id in inconsistent:
            candidate[comp_id] = not candidate[comp_id]

        candidate_tuple = tuple(candidate[d.component_id] for d in diodes)
        if candidate_tuple in seen_state_tuples:
            # Single-diode damping breaks symmetric flip cycles.
            first_id = inconsistent[0]
            diode_states[first_id] = not diode_states[first_id]
        else:
            diode_states = candidate

    return (
        False,
        node_voltages,
        source_currents,
        diode_states,
        iterations_used,
        f"Diode states did not converge within {max_iterations} iterations.",
    )
