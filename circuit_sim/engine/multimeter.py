"""Virtual multimeter supporting Voltage (V), Current (A), and Resistance (Ohm)."""

from collections import deque
from dataclasses import dataclass
import math

import numpy as np

from circuit_sim.engine.dc_solver import CLOSED_BRANCH_RESISTANCE, SimulationResult
from circuit_sim.models import (
    Circuit,
    DCVoltageSource,
    Inductor,
    Resistor,
    Switch,
)


def format_engineering(value: float, unit: str) -> str:
    """Format an electrical value with readable SI prefixes (M, k, m, u)."""
    if math.isinf(value):
        return f"OL ({unit})"
    if math.isnan(value):
        return f"ERR ({unit})"

    abs_val = abs(value)
    if abs_val == 0.0 or abs_val < 1e-12:
        return f"0.00 {unit}"
    if abs_val >= 1e6:
        return f"{value / 1e6:.2f} M{unit}"
    if abs_val >= 1e3:
        return f"{value / 1e3:.2f} k{unit}"
    if abs_val >= 1.0:
        return f"{value:.3f} {unit}"
    if abs_val >= 1e-3:
        return f"{value * 1e3:.2f} m{unit}"
    return f"{value * 1e6:.2f} u{unit}"


@dataclass
class Measurement:
    """Standardized output returned by VirtualMultimeter methods."""

    mode: str  # "V", "A", or "Ohm"
    value: float
    unit: str
    formatted: str
    valid: bool = True
    message: str = ""


class VirtualMultimeter:
    """Measures node voltage differences, branch currents, and equivalent resistance."""

    def measure_voltage(
        self,
        result: SimulationResult,
        red_node: str,
        black_node: str = "GND",
    ) -> Measurement:
        """Measure potential difference V(red_node) - V(black_node)."""
        if not result.converged:
            return Measurement(
                mode="V",
                value=math.nan,
                unit="V",
                formatted="ERR",
                valid=False,
                message="Run a valid simulation before measuring voltage.",
            )

        for probe_name, node_id in (("Red", red_node), ("Black", black_node)):
            if node_id not in result.node_voltages:
                return Measurement(
                    mode="V",
                    value=math.nan,
                    unit="V",
                    formatted="ERR",
                    valid=False,
                    message=f"{probe_name} probe node '{node_id}' not found.",
                )

        voltage = result.node_voltages[red_node] - result.node_voltages[black_node]
        return Measurement(
            mode="V",
            value=voltage,
            unit="V",
            formatted=format_engineering(voltage, "V"),
            valid=True,
            message=f"V({red_node}) - V({black_node})",
        )

    def measure_current(
        self, result: SimulationResult, component_id: str
    ) -> Measurement:
        """Measure DC current flowing through a specific component."""
        if not result.converged:
            return Measurement(
                mode="A",
                value=math.nan,
                unit="A",
                formatted="ERR",
                valid=False,
                message="Run a valid simulation before measuring current.",
            )

        if component_id not in result.component_readings:
            return Measurement(
                mode="A",
                value=math.nan,
                unit="A",
                formatted="ERR",
                valid=False,
                message=f"Component '{component_id}' not found in simulation results.",
            )

        current = result.component_readings[component_id].current
        return Measurement(
            mode="A",
            value=current,
            unit="A",
            formatted=format_engineering(current, "A"),
            valid=True,
            message=f"I({component_id})",
        )

    def measure_resistance(
        self,
        circuit: Circuit,
        node_a: str,
        node_b: str,
        allow_powered_thevenin: bool = False,
    ) -> Measurement:
        """Measure equivalent DC resistance between node_a and node_b.

        By default, blocks measurement if a live (non-zero) DC voltage source
        is connected to the probed sub-circuit, matching real multimeter safety.
        Set allow_powered_thevenin=True to short ideal voltage sources and find
        Thevenin equivalent resistance.
        """
        circuit.rebuild_nodes()

        for node_id in (node_a, node_b):
            if node_id not in circuit.nodes:
                return Measurement(
                    mode="Ohm",
                    value=math.nan,
                    unit="Ohm",
                    formatted="ERR",
                    valid=False,
                    message=f"Node '{node_id}' not found in circuit.",
                )

        if node_a == node_b:
            return Measurement(
                mode="Ohm",
                value=0.0,
                unit="Ohm",
                formatted="0.00 Ohm",
                valid=True,
                message=f"R({node_a}, {node_b})",
            )

        # Build passive conducting branches (n1, n2, conductance).
        branches: list[tuple[str, str, float]] = []
        active_source_nodes: set[str] = set()

        for comp in circuit.components.values():
            if not all(t.node_id is not None for t in comp.terminals.values()):
                continue

            if isinstance(comp, Resistor):
                n1 = comp.get_terminal("a").node_id or ""
                n2 = comp.get_terminal("b").node_id or ""
                branches.append((n1, n2, 1.0 / comp.resistance))
            elif isinstance(comp, Inductor):
                n1 = comp.get_terminal("a").node_id or ""
                n2 = comp.get_terminal("b").node_id or ""
                branches.append((n1, n2, 1.0 / CLOSED_BRANCH_RESISTANCE))
            elif isinstance(comp, Switch) and comp.is_closed:
                n1 = comp.get_terminal("a").node_id or ""
                n2 = comp.get_terminal("b").node_id or ""
                branches.append((n1, n2, 1.0 / CLOSED_BRANCH_RESISTANCE))
            elif isinstance(comp, DCVoltageSource):
                p_node = comp.get_terminal("pos").node_id or ""
                n_node = comp.get_terminal("neg").node_id or ""
                if abs(comp.voltage) > 0 and not allow_powered_thevenin:
                    active_source_nodes.add(p_node)
                    active_source_nodes.add(n_node)
                else:
                    r_src = (
                        comp.internal_resistance
                        if comp.internal_resistance > 0
                        else CLOSED_BRANCH_RESISTANCE
                    )
                    branches.append((p_node, n_node, 1.0 / r_src))

        # Traverse the connected component starting from node_a using BFS.
        adjacency: dict[str, set[str]] = {}
        for n1, n2, _ in branches:
            adjacency.setdefault(n1, set()).add(n2)
            adjacency.setdefault(n2, set()).add(n1)

        visited: set[str] = {node_a}
        queue: deque[str] = deque([node_a])
        while queue:
            curr = queue.popleft()
            for neighbor in adjacency.get(curr, ()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        if active_source_nodes & visited:
            return Measurement(
                mode="Ohm",
                value=math.nan,
                unit="Ohm",
                formatted="LIVE ERR",
                valid=False,
                message=(
                    "Cannot measure resistance on a powered circuit. "
                    "Disconnect or set DC sources to 0 V first."
                ),
            )

        if node_b not in visited:
            return Measurement(
                mode="Ohm",
                value=math.inf,
                unit="Ohm",
                formatted="OL (Open Loop)",
                valid=True,
                message=f"No conducting DC path between {node_a} and {node_b}.",
            )

        # Pin node_b = 0 V, inject 1 A into node_a, solve G * v = i.
        unknown_nodes = sorted(n for n in visited if n != node_b)
        node_index = {n: idx for idx, n in enumerate(unknown_nodes)}
        size = len(unknown_nodes)

        g_mat = np.zeros((size, size), dtype=float)
        i_vec = np.zeros(size, dtype=float)

        for n1, n2, g_val in branches:
            if n1 not in visited or n2 not in visited:
                continue
            i = node_index.get(n1)
            j = node_index.get(n2)
            if i is not None:
                g_mat[i, i] += g_val
            if j is not None:
                g_mat[j, j] += g_val
            if i is not None and j is not None:
                g_mat[i, j] -= g_val
                g_mat[j, i] -= g_val

        i_vec[node_index[node_a]] = 1.0  # Inject 1 A test current.
        voltages = np.linalg.solve(g_mat, i_vec)
        r_eq = float(voltages[node_index[node_a]])
        if abs(r_eq) < 1e-9:
            r_eq = 0.0

        return Measurement(
            mode="Ohm",
            value=r_eq,
            unit="Ohm",
            formatted=format_engineering(r_eq, "Ohm"),
            valid=True,
            message=f"R_eq({node_a}, {node_b})",
        )
