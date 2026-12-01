"""Data structures for electrical terminals, nodes, and connecting wires."""

from dataclasses import dataclass, field

DEFAULT_WIRE_COLOR: str = "#38bdf8"


@dataclass
class Terminal:
    """A single electrical connection pin belonging to a component.

    Examples:
        - Resistor terminals: "a", "b"
        - Battery terminals: "pos", "neg"
        - Diode / LED terminals: "anode", "cathode"
    """

    component_id: str
    name: str
    node_id: str | None = None

    @property
    def key(self) -> tuple[str, str]:
        """Return a unique immutable identifier for this terminal."""
        return (self.component_id, self.name)

    @property
    def label(self) -> str:
        """Return a human-readable identifier such as 'R1.a'."""
        return f"{self.component_id}.{self.name}"


@dataclass
class Node:
    """An equipotential electrical junction connecting one or more terminals.

    Every terminal attached to the same Node shares the exact same voltage.
    """

    node_id: str
    is_ground: bool = False
    terminals: list[Terminal] = field(default_factory=list)

    def add_terminal(self, terminal: Terminal) -> None:
        """Attach a terminal to this node if not already present."""
        if terminal not in self.terminals:
            self.terminals.append(terminal)
        terminal.node_id = self.node_id

    @property
    def terminal_labels(self) -> list[str]:
        """Return sorted human-readable terminal labels attached to this node."""
        return sorted(t.label for t in self.terminals)


@dataclass(frozen=True)
class Wire:
    """A physical connection between two component terminals.

    `color` and `waypoints` are purely cosmetic/routing metadata and never
    affect electrical node topology or simulation math.
    """

    wire_id: str
    start_component_id: str
    start_terminal: str
    end_component_id: str
    end_terminal: str
    color: str = DEFAULT_WIRE_COLOR
    waypoints: tuple[tuple[int, int], ...] = ()

    @property
    def start_key(self) -> tuple[str, str]:
        """Return (component_id, terminal_name) for the starting pin."""
        return (self.start_component_id, self.start_terminal)

    @property
    def end_key(self) -> tuple[str, str]:
        """Return (component_id, terminal_name) for the ending pin."""
        return (self.end_component_id, self.end_terminal)

    @property
    def endpoint_pair(self) -> frozenset[tuple[str, str]]:
        """Order-independent pair of connected pins, used to prevent duplicate wires."""
        return frozenset((self.start_key, self.end_key))
