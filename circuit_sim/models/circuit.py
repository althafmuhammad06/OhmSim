"""Circuit graph container managing components, wires, and electrical nodes."""

from collections import deque
from collections.abc import Sequence
from dataclasses import replace

from circuit_sim.models.components import Component, Ground
from circuit_sim.models.node import DEFAULT_WIRE_COLOR, Node, Terminal, Wire


def _clean_waypoints(
    waypoints: Sequence[tuple[int, int]],
) -> tuple[tuple[int, int], ...]:
    """Normalize grid waypoints into an immutable tuple without consecutive duplicates."""
    cleaned: list[tuple[int, int]] = []
    for gx, gy in waypoints:
        point = (int(gx), int(gy))
        if not cleaned or cleaned[-1] != point:
            cleaned.append(point)
    return tuple(cleaned)


class Circuit:
    """Represents a complete electronic circuit as a node-based graph.

    Components hold Terminals, Wires connect pairs of Terminals, and
    rebuild_nodes() uses Breadth-First Search (BFS) to group connected
    terminals into equipotential electrical Nodes.
    """

    def __init__(self, name: str = "Untitled Circuit") -> None:
        self.name: str = name
        self.components: dict[str, Component] = {}
        self.wires: dict[str, Wire] = {}
        self.nodes: dict[str, Node] = {}
        self._id_counters: dict[str, int] = {}
        self._wire_counter: int = 0

    def _generate_component_id(self, prefix: str) -> str:
        """Generate the next unused component ID for a prefix (e.g., R1, R2)."""
        count = self._id_counters.get(prefix, 0) + 1
        while f"{prefix}{count}" in self.components:
            count += 1
        self._id_counters[prefix] = count
        return f"{prefix}{count}"

    def add_component(self, component: Component) -> Component:
        """Add a component to the circuit, auto-generating an ID if omitted."""
        if not component.component_id:
            component.set_component_id(self._generate_component_id(component.prefix))
        elif component.component_id in self.components:
            raise ValueError(
                f"Component ID '{component.component_id}' already exists in circuit."
            )

        self.components[component.component_id] = component
        self.rebuild_nodes()
        return component

    def remove_component(self, component_id: str) -> None:
        """Remove a component and any wires attached to its terminals."""
        if component_id not in self.components:
            raise KeyError(f"Component '{component_id}' not found in circuit.")

        wires_to_delete = [
            wire_id
            for wire_id, wire in self.wires.items()
            if wire.start_component_id == component_id
            or wire.end_component_id == component_id
        ]
        for wire_id in wires_to_delete:
            del self.wires[wire_id]

        del self.components[component_id]
        self.rebuild_nodes()

    def get_terminal(self, component_id: str, terminal_name: str) -> Terminal:
        """Fetch a specific Terminal object from a component in this circuit."""
        if component_id not in self.components:
            raise KeyError(f"Component '{component_id}' not found in circuit.")
        return self.components[component_id].get_terminal(terminal_name)

    def connect(
        self,
        start_component_id: str,
        start_terminal: str,
        end_component_id: str,
        end_terminal: str,
        color: str = DEFAULT_WIRE_COLOR,
        waypoints: Sequence[tuple[int, int]] = (),
    ) -> Wire:
        """Connect two terminals with a wire and recompute electrical nodes."""
        start_term = self.get_terminal(start_component_id, start_terminal)
        end_term = self.get_terminal(end_component_id, end_terminal)

        if start_term.key == end_term.key:
            raise ValueError(
                f"Cannot connect terminal '{start_term.label}' to itself."
            )

        candidate_pair = frozenset((start_term.key, end_term.key))
        for existing_wire in self.wires.values():
            if existing_wire.endpoint_pair == candidate_pair:
                raise ValueError(
                    f"Terminals '{start_term.label}' and '{end_term.label}' "
                    f"are already connected by wire '{existing_wire.wire_id}'."
                )

        cleaned_color = color.strip() if isinstance(color, str) else ""
        if not cleaned_color:
            cleaned_color = DEFAULT_WIRE_COLOR

        self._wire_counter += 1
        wire_id = f"W{self._wire_counter}"
        wire = Wire(
            wire_id=wire_id,
            start_component_id=start_component_id,
            start_terminal=start_terminal,
            end_component_id=end_component_id,
            end_terminal=end_terminal,
            color=cleaned_color,
            waypoints=_clean_waypoints(waypoints),
        )
        self.wires[wire_id] = wire
        self.rebuild_nodes()
        return wire

    def set_wire_color(self, wire_id: str, color: str) -> Wire:
        """Update the cosmetic colour of an existing wire without changing topology."""
        if wire_id not in self.wires:
            raise KeyError(f"Wire '{wire_id}' not found in circuit.")
        cleaned_color = color.strip()
        if not cleaned_color:
            raise ValueError("Wire color cannot be empty.")

        updated = replace(self.wires[wire_id], color=cleaned_color)
        self.wires[wire_id] = updated
        return updated

    def remove_wire(self, wire_id: str) -> None:
        """Delete a wire and recompute electrical nodes."""
        if wire_id not in self.wires:
            raise KeyError(f"Wire '{wire_id}' not found in circuit.")
        del self.wires[wire_id]
        self.rebuild_nodes()

    def rebuild_nodes(self) -> None:
        """Recompute all electrical nodes from wires and Ground components using BFS.

        - All Ground component terminals (and everything wired to them) merge into
          a single reference node named 'GND'.
        - Other connected groups of terminals receive names 'n1', 'n2', etc.
        - Completely unwired non-ground terminals keep node_id = None.
        """
        self.nodes.clear()
        for component in self.components.values():
            for terminal in component.terminals.values():
                terminal.node_id = None

        # Build an undirected adjacency list of terminal keys connected by wires.
        adjacency: dict[tuple[str, str], set[tuple[str, str]]] = {}
        for wire in self.wires.values():
            adjacency.setdefault(wire.start_key, set()).add(wire.end_key)
            adjacency.setdefault(wire.end_key, set()).add(wire.start_key)

        visited: set[tuple[str, str]] = set()

        def bfs_collect(start_keys: list[tuple[str, str]]) -> list[tuple[str, str]]:
            """Return all terminal keys reachable from start_keys."""
            queue = deque(start_keys)
            group: list[tuple[str, str]] = []
            for key in start_keys:
                visited.add(key)

            while queue:
                current = queue.popleft()
                group.append(current)
                for neighbor in adjacency.get(current, ()):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append(neighbor)
            return group

        # 1. Group all Ground components and everything wired to them into 'GND'.
        ground_keys = [
            terminal.key
            for component in self.components.values()
            if isinstance(component, Ground)
            for terminal in component.terminals.values()
        ]
        if ground_keys:
            gnd_node = Node(node_id="GND", is_ground=True)
            for comp_id, term_name in bfs_collect(ground_keys):
                gnd_node.add_terminal(self.components[comp_id].terminals[term_name])
            self.nodes["GND"] = gnd_node

        # 2. Group remaining wired terminals into numbered electrical nodes.
        node_index = 1
        for component in self.components.values():
            for terminal in component.terminals.values():
                key = terminal.key
                if key in visited or key not in adjacency:
                    continue

                node_id = f"n{node_index}"
                node_index += 1
                node = Node(node_id=node_id, is_ground=False)
                for comp_id, term_name in bfs_collect([key]):
                    node.add_terminal(self.components[comp_id].terminals[term_name])
                self.nodes[node_id] = node

    def has_ground(self) -> bool:
        """Return True if the circuit contains a reference GND node."""
        return "GND" in self.nodes

    def get_unconnected_terminals(self) -> list[Terminal]:
        """Return all terminals that are not attached to any electrical node."""
        unconnected: list[Terminal] = []
        for component in self.components.values():
            for terminal in component.terminals.values():
                if terminal.node_id is None:
                    unconnected.append(terminal)
        return unconnected

    def reset_simulation_states(self) -> None:
        """Reset simulation outputs on every component."""
        for component in self.components.values():
            component.reset_simulation_state()

    def summary(self) -> str:
        """Return a readable multi-line netlist summary for debugging."""
        lines = [f"Circuit: {self.name}"]
        lines.append("Components:")
        if not self.components:
            lines.append("  (none)")
        for comp in self.components.values():
            pins = ", ".join(
                f"{name}->{term.node_id or 'UNCONNECTED'}"
                for name, term in comp.terminals.items()
            )
            lines.append(
                f"  {comp.component_id} [{comp.component_type}] "
                f"({comp.properties_summary()}) | {pins}"
            )

        lines.append("Nodes:")
        if not self.nodes:
            lines.append("  (none)")
        for node_id, node in self.nodes.items():
            lines.append(f"  {node_id}: {', '.join(node.terminal_labels)}")

        unconnected = self.get_unconnected_terminals()
        if unconnected:
            labels = ", ".join(t.label for t in unconnected)
            lines.append(f"Unconnected terminals: {labels}")

        return "\n".join(lines)
