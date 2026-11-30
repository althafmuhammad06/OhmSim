"""Main CustomTkinter application window for the 2D Circuit Simulator."""

import tkinter as tk

import customtkinter as ctk

from circuit_sim.engine import DCSolver, SimulationResult
from circuit_sim.gui.canvas import CircuitCanvas
from circuit_sim.gui.multimeter_panel import VirtualMultimeterPanel
from circuit_sim.gui.properties import PropertiesPanel
from circuit_sim.gui.sidebar import ComponentSidebar
from circuit_sim.models import Circuit, Component, Switch


class CircuitSimulatorApp(ctk.CTk):
    """Top-level desktop window coordinating canvas, solver, properties, and multimeter."""

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("CircuitLab — 2D DC Circuit Simulator & Demonstrator")
        self.geometry("1260x760")
        self.minsize(980, 620)

        self.circuit = Circuit("Workspace Circuit")
        self.solver = DCSolver()
        self.sim_running: bool = False
        self.last_result: SimulationResult | None = None

        self._build_layout()
        self._bind_shortcuts()
        self._refresh_panels()

    def _build_layout(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._build_toolbar()
        self._build_sidebar()
        self._build_canvas()
        self._build_right_panel()
        self._build_status_bar()

    def _build_toolbar(self) -> None:
        toolbar = ctk.CTkFrame(self, height=48, corner_radius=0)
        toolbar.grid(row=0, column=0, columnspan=3, sticky="ew")

        ctk.CTkLabel(
            toolbar, text="Tool:", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(side="left", padx=(14, 6), pady=8)

        self.mode_selector = ctk.CTkSegmentedButton(
            toolbar,
            values=["Select", "Wire", "Delete"],
            command=self._on_mode_segment_change,
        )
        self.mode_selector.set("Select")
        self.mode_selector.pack(side="left", padx=4, pady=8)

        ctk.CTkButton(
            toolbar,
            text="Rotate 90° (R)",
            width=110,
            fg_color="#334155",
            hover_color="#475569",
            command=self._on_rotate_clicked,
        ).pack(side="left", padx=(14, 4), pady=8)

        ctk.CTkButton(
            toolbar,
            text="Clear All",
            width=84,
            fg_color="#7f1d1d",
            hover_color="#991b1b",
            command=self._on_clear_clicked,
        ).pack(side="left", padx=4, pady=8)

        # Simulation controls on the right side of the toolbar.
        self.sim_badge = ctk.CTkLabel(
            toolbar,
            text="STOPPED",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#1e293b",
            text_color="#94a3b8",
            corner_radius=6,
            width=86,
            height=26,
        )
        self.sim_badge.pack(side="right", padx=(6, 14), pady=8)

        self.reset_btn = ctk.CTkButton(
            toolbar,
            text="Reset",
            width=70,
            fg_color="#334155",
            hover_color="#475569",
            command=self._on_reset_simulation,
        )
        self.reset_btn.pack(side="right", padx=3, pady=8)

        self.stop_btn = ctk.CTkButton(
            toolbar,
            text="Stop",
            width=70,
            fg_color="#b45309",
            hover_color="#d97706",
            state="disabled",
            command=self._on_stop_simulation,
        )
        self.stop_btn.pack(side="right", padx=3, pady=8)

        self.run_btn = ctk.CTkButton(
            toolbar,
            text="▶ Run",
            width=82,
            fg_color="#15803d",
            hover_color="#16a34a",
            command=self._on_run_simulation,
        )
        self.run_btn.pack(side="right", padx=3, pady=8)

    def _build_sidebar(self) -> None:
        self.sidebar = ComponentSidebar(
            self, on_select_component_type=self._on_library_component_selected
        )
        self.sidebar.grid(row=1, column=0, sticky="nsw", padx=(8, 4), pady=8)

    def _build_canvas(self) -> None:
        canvas_container = ctk.CTkFrame(self, corner_radius=8)
        canvas_container.grid(row=1, column=1, sticky="nsew", padx=4, pady=8)
        canvas_container.grid_rowconfigure(0, weight=1)
        canvas_container.grid_columnconfigure(0, weight=1)

        self.canvas = CircuitCanvas(
            canvas_container,
            circuit=self.circuit,
            on_selection_change=self._on_selection_change,
            on_circuit_change=self._on_circuit_modified,
            on_status_message=self._set_status,
            on_switch_toggled=self._on_switch_toggled,
            on_probe_picked=self._on_probe_picked,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)

    def _build_right_panel(self) -> None:
        right_panel = ctk.CTkScrollableFrame(self, width=265, corner_radius=8)
        right_panel.grid(row=1, column=2, sticky="nse", padx=(4, 8), pady=8)

        self.properties_panel = PropertiesPanel(
            right_panel,
            on_property_changed=self._on_property_changed,
        )
        self.properties_panel.pack(fill="x", padx=6, pady=(6, 6))

        self.multimeter_panel = VirtualMultimeterPanel(
            right_panel,
            on_request_pick=self._on_request_probe_pick,
            on_probes_changed=self._sync_probe_markers,
        )
        self.multimeter_panel.pack(fill="x", padx=6, pady=6)

        # Compact topology & diagnostics card.
        netlist_card = ctk.CTkFrame(right_panel, corner_radius=8, fg_color="#1e293b")
        netlist_card.pack(fill="x", padx=6, pady=6)

        ctk.CTkLabel(
            netlist_card,
            text="Topology & Diagnostics",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=10, pady=(8, 4))

        self.stats_label = ctk.CTkLabel(
            netlist_card,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
            justify="left",
            wraplength=220,
        )
        self.stats_label.pack(anchor="w", padx=10, pady=(0, 8))

        self.diag_label = ctk.CTkLabel(
            netlist_card,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="#fbbf24",
            justify="left",
            wraplength=220,
        )
        self.diag_label.pack(anchor="w", padx=10, pady=(0, 8))

    def _build_status_bar(self) -> None:
        bar = ctk.CTkFrame(self, height=28, corner_radius=0, fg_color="#0f172a")
        bar.grid(row=2, column=0, columnspan=3, sticky="ew")

        self.status_label = ctk.CTkLabel(
            bar,
            text="Ready — Place components, connect wires, then click Run.",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
        )
        self.status_label.pack(side="left", padx=12, pady=3)

    def _bind_shortcuts(self) -> None:
        self.bind("<r>", self._on_rotate_shortcut)
        self.bind("<R>", self._on_rotate_shortcut)
        self.bind("<Delete>", self._on_delete_shortcut)
        self.bind("<BackSpace>", self._on_delete_shortcut)
        self.bind("<Escape>", self._on_escape)

    def _is_text_input_focused(self) -> bool:
        """Return True if focus is inside an Entry or Text widget."""
        focused = self.focus_get()
        return isinstance(focused, (tk.Entry, tk.Text))

    # ------------------------------------------------------------------
    # Simulation Execution
    # ------------------------------------------------------------------

    def _run_solver(self) -> None:
        result = self.solver.solve(self.circuit)
        self.last_result = result

        if result.converged:
            self.canvas.set_simulation_result(result)
            self.sim_badge.configure(
                text="RUNNING", fg_color="#14532d", text_color="#4ade80"
            )
            warn_note = (
                f" | {len(result.warnings)} warning(s)" if result.warnings else ""
            )
            self._set_status(
                f"Simulation converged in {result.iterations} iteration(s){warn_note}."
            )
        else:
            self.canvas.set_simulation_result(None)
            self.sim_badge.configure(
                text="ERROR", fg_color="#7f1d1d", text_color="#fca5a5"
            )
            first_err = result.errors[0] if result.errors else "Simulation failed."
            self._set_status(f"Simulation error: {first_err}")

        self._refresh_panels()

    def _on_run_simulation(self) -> None:
        self.sim_running = True
        self.stop_btn.configure(state="normal")
        self._run_solver()

    def _on_stop_simulation(self) -> None:
        self.sim_running = False
        self.last_result = None
        self.circuit.reset_simulation_states()
        self.canvas.set_simulation_result(None)
        self.stop_btn.configure(state="disabled")
        self.sim_badge.configure(
            text="STOPPED", fg_color="#1e293b", text_color="#94a3b8"
        )
        self._refresh_panels()
        self._set_status("Simulation stopped.")

    def _on_reset_simulation(self) -> None:
        self._on_stop_simulation()
        self.multimeter_panel.reset_probes()
        self._refresh_panels()
        self._set_status("Simulation state and multimeter probes reset.")

    # ------------------------------------------------------------------
    # Event Callbacks
    # ------------------------------------------------------------------

    def _on_mode_segment_change(self, value: str) -> None:
        self.sidebar.set_active(None)
        self.canvas.set_mode(value.lower())
        self._set_status(f"Switched to {value} mode.")

    def _on_library_component_selected(self, comp_key: str) -> None:
        self.mode_selector.set("")
        self.canvas.set_mode("place", comp_key=comp_key)
        self._set_status(f"Place mode: click any grid point to place '{comp_key}'.")

    def _on_rotate_clicked(self) -> None:
        self.canvas.rotate_selected()

    def _on_rotate_shortcut(self, _event: object) -> None:
        if not self._is_text_input_focused():
            self.canvas.rotate_selected()

    def _on_delete_shortcut(self, _event: object) -> None:
        if not self._is_text_input_focused():
            self.canvas.delete_selected()

    def _on_clear_clicked(self) -> None:
        self.sim_running = False
        self.last_result = None
        self.stop_btn.configure(state="disabled")
        self.sim_badge.configure(
            text="STOPPED", fg_color="#1e293b", text_color="#94a3b8"
        )
        self.circuit.components.clear()
        self.circuit.wires.clear()
        self.circuit.nodes.clear()
        self.circuit._id_counters.clear()
        self.circuit._wire_counter = 0
        self.canvas.selected_component_id = None
        self.canvas.wire_start_pin = None
        self.canvas.set_simulation_result(None)
        self.multimeter_panel.reset_probes()
        self._refresh_panels()
        self._set_status("Workspace cleared.")

    def _on_escape(self, _event: object) -> None:
        if self.canvas.wire_start_pin is not None:
            self.canvas.cancel_active_action()
        else:
            self.sidebar.set_active(None)
            self.mode_selector.set("Select")
            self.canvas.set_mode("select")
            self._set_status("Returned to Select mode.")

    def _on_selection_change(self, component: Component | None) -> None:
        reading = (
            self.last_result.component_readings.get(component.component_id)
            if component and self.last_result and self.last_result.converged
            else None
        )
        self.properties_panel.set_component(component, reading)

    def _on_circuit_modified(self) -> None:
        if self.sim_running:
            self._run_solver()
        else:
            self._refresh_panels()

    def _on_property_changed(self, component: Component) -> None:
        self.canvas.redraw()
        if self.sim_running:
            self._run_solver()
        else:
            self._refresh_panels()
        self._set_status(
            f"Updated {component.component_id}: {component.properties_summary()}."
        )

    def _on_switch_toggled(self, switch: Switch) -> None:
        if self.sim_running:
            self._run_solver()
        else:
            self._refresh_panels()

    def _on_request_probe_pick(self, role: str) -> None:
        self.sidebar.set_active(None)
        self.mode_selector.set("")
        if role == "ammeter":
            self.canvas.set_mode("probe_component", probe_role="ammeter")
            self._set_status(
                "Ammeter Pick: click any component on the canvas to measure its current."
            )
        else:
            self.canvas.set_mode("probe_node", probe_role=role)
            label = "Red (+)" if role == "red" else "Black (-)"
            self._set_status(
                f"Probe Pick ({label}): click any connected pin or wire on the canvas."
            )

    def _on_probe_picked(self, role: str, target_id: str) -> None:
        self.multimeter_panel.set_probe_from_canvas(role, target_id)
        self.mode_selector.set("Select")
        self.canvas.set_mode("select")
        self._set_status(f"Assigned multimeter {role} probe -> {target_id}.")

    def _sync_probe_markers(self) -> None:
        self.canvas.set_probe_markers(self.multimeter_panel.get_active_probes())

    def _refresh_panels(self) -> None:
        selected = self.canvas.get_selected_component()
        reading = (
            self.last_result.component_readings.get(selected.component_id)
            if selected and self.last_result and self.last_result.converged
            else None
        )
        self.properties_panel.set_component(selected, reading)
        self.multimeter_panel.refresh(self.circuit, self.last_result)
        self._sync_probe_markers()
        self._update_topology_and_diagnostics()

    def _update_topology_and_diagnostics(self) -> None:
        num_parts = len(self.circuit.components)
        num_wires = len(self.circuit.wires)
        num_nodes = len(self.circuit.nodes)
        gnd_status = "Present" if self.circuit.has_ground() else "Missing"
        node_names = ", ".join(sorted(self.circuit.nodes.keys())) or "none"

        self.stats_label.configure(
            text=(
                f"Components: {num_parts} | Wires: {num_wires}\n"
                f"Nodes ({num_nodes}): {node_names}\n"
                f"Ground (GND): {gnd_status}"
            )
        )

        if self.last_result is None:
            self.diag_label.configure(text="")
            return

        if self.last_result.errors:
            text = "Errors:\n" + "\n".join(f"• {e}" for e in self.last_result.errors)
            self.diag_label.configure(text=text, text_color="#f87171")
        elif self.last_result.warnings:
            text = "Warnings:\n" + "\n".join(
                f"• {w}" for w in self.last_result.warnings
            )
            self.diag_label.configure(text=text, text_color="#fbbf24")
        else:
            self.diag_label.configure(
                text="Diagnostics: Circuit healthy.", text_color="#4ade80"
            )

    def _set_status(self, message: str) -> None:
        self.status_label.configure(text=message)


def main() -> None:
    """Launch the CustomTkinter circuit simulator application."""
    app = CircuitSimulatorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
