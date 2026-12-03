"""Pre-simulation circuit validation and diagnostic checks."""

from dataclasses import dataclass, field

from circuit_sim.models import ACVoltageSource, Circuit, DCVoltageSource, Ground


@dataclass
class DiagnosticReport:
    """Result of static topology checks run before solving a circuit."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """Return True when no blocking errors prevent simulation."""
        return len(self.errors) == 0


def validate_circuit(circuit: Circuit) -> DiagnosticReport:
    """Inspect circuit topology for missing ground, shorts, and floating pins.

    - Blocking problems (missing ground, empty circuit, directly shorted source)
      are added to `errors`.
    - Non-blocking issues (unwired terminals, no voltage source) are added to
      `warnings` so the simulation can still proceed on connected sub-circuits.
    """
    circuit.rebuild_nodes()
    report = DiagnosticReport()

    if not circuit.components:
        report.errors.append("Circuit is empty. Add components before simulating.")
        return report

    if not circuit.has_ground():
        report.errors.append(
            "Missing Ground (GND). Add a Ground component to establish a 0 V reference."
        )

    has_source = False
    for comp in circuit.components.values():
        if isinstance(comp, Ground):
            continue

        if isinstance(comp, DCVoltageSource):
            has_source = True
            pos_node = comp.get_terminal("pos").node_id
            neg_node = comp.get_terminal("neg").node_id
            if (
                pos_node is not None
                and pos_node == neg_node
                and abs(comp.voltage) > 0
                and comp.internal_resistance == 0.0
            ):
                report.errors.append(
                    f"Short circuit: voltage source '{comp.component_id}' has both "
                    f"terminals connected to node '{pos_node}'."
                )

        elif isinstance(comp, ACVoltageSource):
            has_source = True
            pos_node = comp.get_terminal("pos").node_id
            neg_node = comp.get_terminal("neg").node_id
            if (
                pos_node is not None
                and pos_node == neg_node
                and (comp.amplitude > 0 or abs(comp.dc_offset) > 0)
                and comp.internal_resistance == 0.0
            ):
                report.errors.append(
                    f"Short circuit: AC source '{comp.component_id}' has both "
                    f"terminals connected to node '{pos_node}'."
                )

    if not has_source:
        report.warnings.append(
            "No voltage source found. All node voltages and currents will be 0."
        )

    unconnected = circuit.get_unconnected_terminals()
    if unconnected:
        labels = ", ".join(sorted(t.label for t in unconnected))
        report.warnings.append(f"Unconnected terminals detected: {labels}.")

    return report
