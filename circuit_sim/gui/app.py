"""Main CustomTkinter application window for the 2D Circuit Simulator."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from circuit_sim.engine import DCSolver, SimulationResult
from circuit_sim.gui.canvas import CircuitCanvas
from circuit_sim.gui.multimeter_panel import VirtualMultimeterPanel
from circuit_sim.gui.properties import PropertiesPanel
from circuit_sim.gui.sidebar import ComponentSidebar
from circuit_sim.gui.wire_color_dropdown import (
    WireColorDropdown,
    get_wire_color_name,
)
from circuit_sim.io import (
    DEMO_PRESETS,
    HistoryManager,
    get_demo_circuit,
    load_circuit,
    save_circuit,
)
from circuit_sim.models import Circuit, Component, DEFAULT_WIRE_COLOR, Switch, Wire

DEMO_PLACEHOLDER = "Load Demo..."


class CircuitSimulatorApp(ctk.CTk):
    """Top-level desktop window coordinating canvas, solver, history, properties, and multimeter."""

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.circuit = Circuit("Workspace Circuit")
        self.history = HistoryManager(self.circuit)
        self.solver = DCSolver()
        self.sim_running: bool = False
        self.last_result: SimulationResult | None = None
        self.current_filepath: Path | None = None
        self.active_wire_color: str = DEFAULT_WIRE_COLOR

        self._update_window_title()
        self.geometry("1340x780")
        self.minsize(1160, 640)

        self._build_layout()
        self._bind_shortcuts()
        self._refresh_panels()
        self._update_history_buttons()

    def _update_window_title(self) -> None:
        self.title(f"CircuitLab — {self.circuit.name}")

    def _build_layout(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._build_toolbar()
        self._build_sidebar()
        self._build_canvas()
        self._build_right_panel()
        self._build_status_bar()

        # Wayland-safe in-window dropdown overlay for selecting wire colours.
        self.wire_color_dropdown = WireColorDropdown(
            self,
            on_select_color=self._on_wire_color_chosen,
            initial_color=self.active_wire_color,
        )

    def _build_toolbar(self) -> None:
        toolbar = ctk.CTkFrame(self, height=48, corner_radius=0)
        toolbar.grid(row=0, column=0, columnspan=3, sticky="ew")

        ctk.CTkLabel(
            toolbar, text="Tool:", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(side="left", padx=(10, 5), pady=8)

        self.mode_selector = ctk.CTkSegmentedButton(
            toolbar,
            values=["Select", "Wire", "Delete"],
            command=self._on_mode_segment_change,
        )
        self.mode_selector.set("Select")
        self.mode_selector.pack(side="left", padx=(3, 2), pady=8)

        # Wire colour dropdown trigger right next to the Wire tool.
        self.wire_color_btn = ctk.CTkButton(
            toolbar,
            text="▾",
            width=36,
            height=28,
            corner_radius=6,
            fg_color=self.active_wire_color,
            hover_color=self.active_wire_color,
            text_color="#0f172a",
            border_width=2,
            border_color="#cbd5e1",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._on_wire_color_btn_clicked,
        )
        self.wire_color_btn.pack(side="left", padx=(2, 6), pady=8)

        ctk.CTkButton(
            toolbar,
            text="Rotate",
            width=64,
            fg_color="#334155",
            hover_color="#475569",
            command=self._on_rotate_clicked,
        ).pack(side="left", padx=(4, 3), pady=8)

        # Undo / Redo controls.
        self.undo_btn = ctk.CTkButton(
            toolbar,
            text="↶ Undo",
            width=66,
            fg_color="#334155",
            hover_color="#475569",
            state="disabled",
            command=self._on_undo,
        )
        self.undo_btn.pack(side="left", padx=(6, 2), pady=8)

        self.redo_btn = ctk.CTkButton(
            toolbar,
            text="↷ Redo",
            width=66,
            fg_color="#334155",
            hover_color="#475569",
            state="disabled",
            command=self._on_redo,
        )
        self.redo_btn.pack(side="left", padx=(2, 6), pady=8)

        ctk.CTkButton(
            toolbar,
            text="Clear",
            width=54,
            fg_color="#7f1d1d",
            hover_color="#991b1b",
            command=self._on_clear_clicked,
        ).pack(side="left", padx=2, pady=8)

        # File & educational demo controls.
        ctk.CTkButton(
            toolbar,
            text="Save",
            width=52,
            fg_color="#1e293b",
            hover_color="#334155",
            command=self._on_save_clicked,
        ).pack(side="left", padx=(8, 2), pady=8)

        ctk.CTkButton(
            toolbar,
            text="Load",
            width=52,
            fg_color="#1e293b",
            hover_color="#334155",
            command=self._on_load_clicked,
        ).pack(side="left", padx=2, pady=8)

        self.demo_menu = ctk.CTkOptionMenu(
            toolbar,
            values=list(DEMO_PRESETS.keys()),
            width=160,
            fg_color="#1e3a8a",
            button_color="#1d4ed8",
            button_hover_color="#2563eb",
            command=self._on_demo_selected,
        )
        self.demo_menu.set(DEMO_PLACEHOLDER)
        self.demo_menu.pack(side="left", padx=(6, 4), pady=8)

        # Simulation controls on the right side of the toolbar.
        self.sim_badge = ctk.CTkLabel(
            toolbar,
            text="STOPPED",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#1e293b",
            text_color="#94a3b8",
            corner_radius=6,
            width=74,
            height=26,
        )
        self.sim_badge.pack(side="right", padx=(4, 10), pady=8)

        self.reset_btn = ctk.CTkButton(
            toolbar,
            text="Reset",
            width=56,
            fg_color="#334155",
            hover_color="#475569",
            command=self._on_reset_simulation,
        )
        self.reset_btn.pack(side="right", padx=2, pady=8)

        self.stop_btn = ctk.CTkButton(
            toolbar,
            text="Stop",
            width=54,
            fg_color="#b45309",
            hover_color="#d97706",
            state="disabled",
            command=self._on_stop_simulation,
        )
        self.stop_btn.pack(side="right", padx=2, pady=8)

        self.run_btn = ctk.CTkButton(
            toolbar,
            text="▶ Run",
            width=68,
            fg_color="#15803d",
            hover_color="#16a34a",
            command=self._on_run_simulation,
        )
        self.run_btn.pack(side="right", padx=2, pady=8)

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
            on_canvas_interact=self._close_popovers,
            on_wire_selected=self._on_wire_selected,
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
            text="Ready — In Wire mode, click a terminal, click grid points for bends, then click a second terminal.",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
        )
        self.status_label.pack(side="left", padx=12, pady=3)

    def _bind_shortcuts(self) -> None:
        self.bind("<r>", self._on_rotate_shortcut)
        self.bind("<R>", self._on_rotate_shortcut)
        self.bind("<Delete>", self._on_delete_shortcut)
        self.bind("<BackSpace>", self._on_backspace_shortcut)
        self.bind("<Escape>", self._on_escape)
        self.bind("<Control-s>", lambda _e: self._on_save_clicked())
        self.bind("<Control-o>", lambda _e: self._on_load_clicked())
        self.bind("<Control-z>", self._on_undo_shortcut)
        self.bind("<Control-Z>", self._on_redo_shortcut)
        self.bind("<Control-y>", self._on_redo_shortcut)
        self.bind("<Control-Y>", self._on_redo_shortcut)

    def _is_text_input_focused(self) -> bool:
        """Return True if focus is inside an Entry or Text widget."""
        focused = self.focus_get()
        return isinstance(focused, (tk.Entry, tk.Text))

    def _close_popovers(self) -> None:
        if hasattr(self, "wire_color_dropdown"):
            self.wire_color_dropdown.close()

    # ------------------------------------------------------------------
    # Wire Colour Dropdown Handlers
    # ------------------------------------------------------------------

    def _update_wire_color_swatch(self, hex_color: str) -> None:
        name = get_wire_color_name(hex_color)
        arrow_color = "#0f172a" if name in ("Yellow", "Green", "Blue") else "#f8fafc"
        self.wire_color_btn.configure(
            fg_color=hex_color,
            hover_color=hex_color,
            text_color=arrow_color,
        )
        self.wire_color_dropdown.set_selected_color(hex_color)

    def _on_wire_color_btn_clicked(self) -> None:
        self.wire_color_dropdown.toggle_below(self.wire_color_btn, self)

    def _on_wire_color_chosen(self, color_name: str, hex_code: str) -> None:
        self.active_wire_color = hex_code
        self._update_wire_color_swatch(hex_code)
        self.canvas.set_active_wire_color(hex_code)

        # If an existing wire is selected in Select mode, recolour it directly.
        if self.canvas.get_selected_wire() is not None:
            self.canvas.recolor_selected_wire(hex_code, color_name)
            return

        # Otherwise, arm Wire mode so the user can draw immediately in that colour.
        self.sidebar.set_active(None)
        self.mode_selector.set("Wire")
        self.canvas.set_mode("wire")
        self._set_status(
            f"Wire colour set to {color_name}. Click a terminal to start wiring."
        )

    def _on_wire_selected(self, wire: Wire | None) -> None:
        if wire is not None:
            self._update_wire_color_swatch(wire.color)
        else:
            self._update_wire_color_swatch(self.active_wire_color)

    # ------------------------------------------------------------------
    # Undo / Redo History Management
    # ------------------------------------------------------------------

    def _record_history(self, description: str) -> None:
        self.history.push(self.circuit, description)
        self._update_history_buttons()

    def _update_history_buttons(self) -> None:
        self.undo_btn.configure(
            state="normal" if self.history.can_undo else "disabled"
        )
        self.redo_btn.configure(
            state="normal" if self.history.can_redo else "disabled"
        )

    def _apply_restored_circuit(self, restored: Circuit, status_msg: str) -> None:
        """Swap in an undone/redone circuit while preserving selection and sim consistency."""
        self._close_popovers()
        prev_selected_comp = self.canvas.selected_component_id
        prev_selected_wire = self.canvas.selected_wire_id

        self.circuit = restored
        self.canvas.circuit = restored
        self.canvas.cancel_active_action()
        self.canvas.selected_component_id = (
            prev_selected_comp if prev_selected_comp in restored.components else None
        )
        self.canvas.selected_wire_id = (
            prev_selected_wire if prev_selected_wire in restored.wires else None
        )

        selected_wire = self.canvas.get_selected_wire()
        self._update_wire_color_swatch(
            selected_wire.color if selected_wire else self.active_wire_color
        )

        self._update_window_title()
        self._update_history_buttons()

        if self.sim_running:
            self._run_solver()
            self._set_status(status_msg)
        else:
            self.last_result = None
            self.canvas.set_simulation_result(None)
            self._refresh_panels()
            self._set_status(status_msg)

    def _on_undo(self) -> None:
        res = self.history.undo()
        if res is None:
            return
        restored, undone_action = res
        self._apply_restored_circuit(restored, f"Undid: {undone_action}")

    def _on_redo(self) -> None:
        res = self.history.redo()
        if res is None:
            return
        restored, redone_action = res
        self._apply_restored_circuit(restored, f"Redid: {redone_action}")

    def _on_undo_shortcut(self, _event: object) -> None:
        if not self._is_text_input_focused():
            self._on_undo()

    def _on_redo_shortcut(self, _event: object) -> None:
        if not self._is_text_input_focused():
            self._on_redo()

    # ------------------------------------------------------------------
    # Save / Load & Demo Presets
    # ------------------------------------------------------------------

    def _load_circuit_into_workspace(
        self,
        new_circuit: Circuit,
        status_msg: str,
        filepath: Path | None = None,
        reset_history: bool = True,
        history_label: str = "Load circuit",
    ) -> None:
        """Replace the active circuit cleanly and synchronize GUI, history, and sim state."""
        self._close_popovers()
        self.sim_running = False
        self.last_result = None
        self.stop_btn.configure(state="disabled")
        self.sim_badge.configure(
            text="STOPPED", fg_color="#1e293b", text_color="#94a3b8"
        )

        self.circuit = new_circuit
        self.current_filepath = filepath
        self.canvas.circuit = new_circuit
        self.canvas.selected_component_id = None
        self.canvas.selected_wire_id = None
        self.canvas.wire_start_pin = None
        self.canvas.wire_waypoints.clear()
        self.canvas.set_simulation_result(None)

        self.sidebar.set_active(None)
        self.mode_selector.set("Select")
        self.canvas.set_mode("select")
        self.multimeter_panel.reset_probes()
        self._update_wire_color_swatch(self.active_wire_color)

        if reset_history:
            self.history.reset(self.circuit, history_label)
        else:
            self.history.push(self.circuit, history_label)

        self._update_history_buttons()
        self._update_window_title()
        self._refresh_panels()
        self._set_status(status_msg)

    def _on_save_clicked(self) -> None:
        self._close_popovers()
        initial_name = (
            self.current_filepath.name
            if self.current_filepath
            else "my_circuit.json"
        )
        selected = filedialog.asksaveasfilename(
            title="Save Circuit as JSON",
            defaultextension=".json",
            initialfile=initial_name,
            filetypes=[("Circuit JSON files", "*.json"), ("All files", "*.*")],
        )
        if not selected:
            return

        path = Path(selected)
        self.circuit.name = path.stem
        try:
            save_circuit(self.circuit, path)
        except OSError as exc:
            messagebox.showerror("Save Failed", f"Could not save file:\n{exc}")
            return

        self.current_filepath = path
        self._update_window_title()
        self._set_status(f"Saved circuit to '{path.name}'.")

    def _on_load_clicked(self) -> None:
        self._close_popovers()
        selected = filedialog.askopenfilename(
            title="Load Circuit from JSON",
            filetypes=[("Circuit JSON files", "*.json"), ("All files", "*.*")],
        )
        if not selected:
            return

        path = Path(selected)
        try:
            loaded = load_circuit(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Load Failed", f"Could not load circuit:\n{exc}")
            return

        self._load_circuit_into_workspace(
            loaded,
            status_msg=f"Loaded '{path.name}' ({len(loaded.components)} components). Click Run to simulate.",
            filepath=path,
            reset_history=True,
            history_label=f"Load {path.name}",
        )

    def _on_demo_selected(self, preset_name: str) -> None:
        if preset_name == DEMO_PLACEHOLDER:
            return
        demo_circuit = get_demo_circuit(preset_name)
        self.demo_menu.set(DEMO_PLACEHOLDER)
        self._load_circuit_into_workspace(
            demo_circuit,
            status_msg=f"Loaded demo '{preset_name}'. Click ▶ Run to observe behavior.",
            filepath=None,
            reset_history=True,
            history_label=f"Load demo: {preset_name}",
        )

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
        self._close_popovers()
        self.sim_running = True
        self.stop_btn.configure(state="normal")
        self._run_solver()

    def _on_stop_simulation(self) -> None:
        self._close_popovers()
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
        self._close_popovers()
        self.sidebar.set_active(None)
        mode = value.lower()
        self.canvas.set_mode(mode)
        if mode == "wire":
            color_name = get_wire_color_name(self.active_wire_color)
            self._set_status(
                f"Wire mode ({color_name}): click a terminal to start, grid dots for bends, "
                f"or click ▾ beside Wire to change colour."
            )
        else:
            self._set_status(f"Switched to {value} mode.")

    def _on_library_component_selected(self, comp_key: str) -> None:
        self._close_popovers()
        self.mode_selector.set("")
        self.canvas.set_mode("place", comp_key=comp_key)
        self._set_status(f"Place mode: click any grid point to place '{comp_key}'.")

    def _on_rotate_clicked(self) -> None:
        self._close_popovers()
        self.canvas.rotate_selected()

    def _on_rotate_shortcut(self, _event: object) -> None:
        if not self._is_text_input_focused():
            self.canvas.rotate_selected()

    def _on_delete_shortcut(self, _event: object) -> None:
        if not self._is_text_input_focused():
            self.canvas.delete_selected()

    def _on_backspace_shortcut(self, _event: object) -> None:
        if self._is_text_input_focused():
            return
        if self.canvas.has_wire_waypoints():
            self.canvas.pop_last_wire_waypoint()
        else:
            self.canvas.delete_selected()

    def _on_clear_clicked(self) -> None:
        if not self.circuit.components and not self.circuit.wires:
            self._set_status("Workspace is already empty.")
            return
        self._load_circuit_into_workspace(
            Circuit("Workspace Circuit"),
            status_msg="Workspace cleared (press Ctrl+Z to undo).",
            filepath=None,
            reset_history=False,
            history_label="Clear workspace",
        )

    def _on_escape(self, _event: object) -> None:
        if self.wire_color_dropdown.is_open:
            self.wire_color_dropdown.close()
            return
        if self.canvas.has_active_action():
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

    def _on_circuit_modified(self, action_label: str = "Edit circuit") -> None:
        self._record_history(action_label)
        if self.sim_running:
            self._run_solver()
        else:
            self._refresh_panels()

    def _on_property_changed(self, component: Component) -> None:
        self.canvas.redraw()
        self._record_history(f"Edit {component.component_id}")
        if self.sim_running:
            self._run_solver()
        else:
            self._refresh_panels()
        self._set_status(
            f"Updated {component.component_id}: {component.properties_summary()}."
        )

    def _on_switch_toggled(self, switch: Switch) -> None:
        self._record_history(f"Toggle {switch.component_id}")
        if self.sim_running:
            self._run_solver()
        else:
            self._refresh_panels()

    def _on_request_probe_pick(self, role: str) -> None:
        self._close_popovers()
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
