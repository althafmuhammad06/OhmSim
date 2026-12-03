"""Main CustomTkinter application window for the 2D Circuit Simulator."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from circuit_sim.engine import (
    DCSolver,
    SimulationResult,
    TransientResult,
    TransientSolver,
    format_engineering,
)
from circuit_sim.gui.canvas import CircuitCanvas
from circuit_sim.gui.multimeter_panel import VirtualMultimeterPanel
from circuit_sim.gui.oscilloscope import OscilloscopePanel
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
    get_demo_scope_nodes,
    load_circuit,
    save_circuit,
)
from circuit_sim.models import (
    ACVoltageSource,
    Circuit,
    Component,
    DEFAULT_WIRE_COLOR,
    Switch,
    Wire,
)

DEMO_PLACEHOLDER = "Load Demo..."
TOOL_ACTIVE_BG = "#2563eb"
TOOL_ACTIVE_HOVER = "#1d4ed8"
TOOL_IDLE_BG = "#334155"
TOOL_IDLE_HOVER = "#475569"


class CircuitSimulatorApp(ctk.CTk):
    """Top-level desktop window coordinating canvas, solvers, scope, history, and panels."""

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.circuit = Circuit("Workspace Circuit")
        self.history = HistoryManager(self.circuit)
        self.solver = DCSolver()
        self.transient_solver = TransientSolver()
        self.sim_running: bool = False
        self.last_result: SimulationResult | None = None
        self.current_filepath: Path | None = None
        self.active_wire_color: str = DEFAULT_WIRE_COLOR
        self.scope_visible: bool = False
        self._pending_scope_auto_fit: bool = False

        self._update_window_title()
        self.geometry("1360x780")
        self.minsize(1180, 640)

        self._build_layout()
        self._bind_shortcuts()
        self._set_tool_buttons_visual("select")
        self._refresh_panels()
        self._update_history_buttons()

    def _update_window_title(self) -> None:
        self.title(f"CircuitLab — {self.circuit.name}")

    def _build_layout(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._build_toolbar()
        self._build_sidebar()
        self._build_center_workspace()
        self._build_right_panel()
        self._build_status_bar()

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
        ).pack(side="left", padx=(8, 4), pady=8)

        # Grouped tool strip: [ Select ] [ Wire | ▾ ] [ Delete ]
        tool_group = ctk.CTkFrame(toolbar, fg_color="#1e293b", corner_radius=7)
        tool_group.pack(side="left", padx=(2, 5), pady=8)

        self.select_tool_btn = ctk.CTkButton(
            tool_group,
            text="Select",
            width=52,
            height=28,
            corner_radius=5,
            fg_color=TOOL_ACTIVE_BG,
            hover_color=TOOL_ACTIVE_HOVER,
            command=lambda: self._on_tool_selected("select"),
        )
        self.select_tool_btn.pack(side="left", padx=(3, 2), pady=3)

        self.wire_split_frame = ctk.CTkFrame(
            tool_group, fg_color="transparent", corner_radius=5
        )
        self.wire_split_frame.pack(side="left", padx=2, pady=3)

        self.wire_tool_btn = ctk.CTkButton(
            self.wire_split_frame,
            text="Wire",
            width=44,
            height=28,
            corner_radius=5,
            fg_color=TOOL_IDLE_BG,
            hover_color=TOOL_IDLE_HOVER,
            command=lambda: self._on_tool_selected("wire"),
        )
        self.wire_tool_btn.pack(side="left", padx=(0, 1))

        self.wire_color_btn = ctk.CTkButton(
            self.wire_split_frame,
            text="▾",
            width=24,
            height=28,
            corner_radius=5,
            fg_color=self.active_wire_color,
            hover_color=self.active_wire_color,
            text_color="#0f172a",
            border_width=1,
            border_color="#cbd5e1",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._on_wire_color_btn_clicked,
        )
        self.wire_color_btn.pack(side="left")

        self.delete_tool_btn = ctk.CTkButton(
            tool_group,
            text="Delete",
            width=52,
            height=28,
            corner_radius=5,
            fg_color=TOOL_IDLE_BG,
            hover_color=TOOL_IDLE_HOVER,
            command=lambda: self._on_tool_selected("delete"),
        )
        self.delete_tool_btn.pack(side="left", padx=(2, 3), pady=3)

        ctk.CTkButton(
            toolbar,
            text="Rotate",
            width=54,
            fg_color="#334155",
            hover_color="#475569",
            command=self._on_rotate_clicked,
        ).pack(side="left", padx=(3, 2), pady=8)

        self.undo_btn = ctk.CTkButton(
            toolbar,
            text="↶ Undo",
            width=60,
            fg_color="#334155",
            hover_color="#475569",
            state="disabled",
            command=self._on_undo,
        )
        self.undo_btn.pack(side="left", padx=(3, 2), pady=8)

        self.redo_btn = ctk.CTkButton(
            toolbar,
            text="↷ Redo",
            width=60,
            fg_color="#334155",
            hover_color="#475569",
            state="disabled",
            command=self._on_redo,
        )
        self.redo_btn.pack(side="left", padx=(2, 3), pady=8)

        ctk.CTkButton(
            toolbar,
            text="Clear",
            width=46,
            fg_color="#7f1d1d",
            hover_color="#991b1b",
            command=self._on_clear_clicked,
        ).pack(side="left", padx=2, pady=8)

        ctk.CTkButton(
            toolbar,
            text="Save",
            width=44,
            fg_color="#1e293b",
            hover_color="#334155",
            command=self._on_save_clicked,
        ).pack(side="left", padx=(5, 2), pady=8)

        ctk.CTkButton(
            toolbar,
            text="Load",
            width=44,
            fg_color="#1e293b",
            hover_color="#334155",
            command=self._on_load_clicked,
        ).pack(side="left", padx=2, pady=8)

        self.demo_menu = ctk.CTkOptionMenu(
            toolbar,
            values=list(DEMO_PRESETS.keys()),
            width=150,
            fg_color="#1e3a8a",
            button_color="#1d4ed8",
            button_hover_color="#2563eb",
            command=self._on_demo_selected,
        )
        self.demo_menu.set(DEMO_PLACEHOLDER)
        self.demo_menu.pack(side="left", padx=(4, 4), pady=8)

        self.zoom_btn = ctk.CTkButton(
            toolbar,
            text="100%",
            width=48,
            fg_color="#1e293b",
            hover_color="#334155",
            command=self._on_reset_view_clicked,
        )
        self.zoom_btn.pack(side="left", padx=(3, 3), pady=8)

        # Collapsible Oscilloscope toggle button.
        self.scope_btn = ctk.CTkButton(
            toolbar,
            text="Oscilloscope",
            width=100,
            fg_color="#1e293b",
            hover_color="#334155",
            command=self._on_toggle_scope,
        )
        self.scope_btn.pack(side="left", padx=(3, 4), pady=8)

        # Simulation controls on the right side of the toolbar.
        self.sim_badge = ctk.CTkLabel(
            toolbar,
            text="STOPPED",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#1e293b",
            text_color="#94a3b8",
            corner_radius=6,
            width=68,
            height=26,
        )
        self.sim_badge.pack(side="right", padx=(3, 8), pady=8)

        self.reset_btn = ctk.CTkButton(
            toolbar,
            text="Reset",
            width=50,
            fg_color="#334155",
            hover_color="#475569",
            command=self._on_reset_simulation,
        )
        self.reset_btn.pack(side="right", padx=2, pady=8)

        self.stop_btn = ctk.CTkButton(
            toolbar,
            text="Stop",
            width=48,
            fg_color="#b45309",
            hover_color="#d97706",
            state="disabled",
            command=self._on_stop_simulation,
        )
        self.stop_btn.pack(side="right", padx=2, pady=8)

        self.run_btn = ctk.CTkButton(
            toolbar,
            text="▶ Run",
            width=62,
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

    def _build_center_workspace(self) -> None:
        """Build center column containing the 2D schematic canvas and collapsible scope dock."""
        self.center_container = ctk.CTkFrame(self, fg_color="transparent")
        self.center_container.grid(row=1, column=1, sticky="nsew", padx=4, pady=8)
        self.center_container.grid_rowconfigure(0, weight=1)
        self.center_container.grid_rowconfigure(1, weight=0)
        self.center_container.grid_columnconfigure(0, weight=1)

        canvas_frame = ctk.CTkFrame(self.center_container, corner_radius=8)
        canvas_frame.grid(row=0, column=0, sticky="nsew")
        canvas_frame.grid_rowconfigure(0, weight=1)
        canvas_frame.grid_columnconfigure(0, weight=1)

        self.canvas = CircuitCanvas(
            canvas_frame,
            circuit=self.circuit,
            on_selection_change=self._on_selection_change,
            on_circuit_change=self._on_circuit_modified,
            on_status_message=self._set_status,
            on_switch_toggled=self._on_switch_toggled,
            on_probe_picked=self._on_probe_picked,
            on_canvas_interact=self._close_popovers,
            on_wire_selected=self._on_wire_selected,
            on_viewport_change=self._on_viewport_changed,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)

        # Collapsible bottom 2-channel oscilloscope (hidden until toggled or AC demo loaded).
        self.oscilloscope_panel = OscilloscopePanel(
            self.center_container,
            on_request_pick=self._on_request_probe_pick,
            on_probes_changed=self._sync_probe_markers,
            on_close=lambda: self._set_scope_visible(False),
        )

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
            text="Ready — Load an AC Rectifier or RC Filter from 'Load Demo...', click ▶ Run, and inspect waveforms in Oscilloscope.",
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
        self.bind("<Control-0>", lambda _e: self._on_reset_view_clicked())
        self.bind("<KeyPress-space>", self._on_space_press)
        self.bind("<KeyRelease-space>", self._on_space_release)

    def _is_text_input_focused(self) -> bool:
        """Return True if focus is inside an Entry or Text widget."""
        focused = self.focus_get()
        return isinstance(focused, (tk.Entry, tk.Text))

    def _close_popovers(self) -> None:
        if hasattr(self, "wire_color_dropdown"):
            self.wire_color_dropdown.close()

    def _set_tool_buttons_visual(self, active_mode: str | None) -> None:
        """Highlight the currently active tool button among Select, Wire, Delete."""
        mapping = {
            "select": self.select_tool_btn,
            "wire": self.wire_tool_btn,
            "delete": self.delete_tool_btn,
        }
        for mode_key, btn in mapping.items():
            if mode_key == active_mode:
                btn.configure(fg_color=TOOL_ACTIVE_BG, hover_color=TOOL_ACTIVE_HOVER)
            else:
                btn.configure(fg_color=TOOL_IDLE_BG, hover_color=TOOL_IDLE_HOVER)

    # ------------------------------------------------------------------
    # Collapsible Oscilloscope Dock
    # ------------------------------------------------------------------

    def _set_scope_visible(self, visible: bool) -> None:
        self.scope_visible = visible
        if visible:
            self.oscilloscope_panel.grid(row=1, column=0, sticky="ew", pady=(6, 0))
            self.scope_btn.configure(fg_color="#0e7490", hover_color="#0891b2")
            self.oscilloscope_panel.refresh(
                self.circuit,
                self.last_result,
                auto_fit=(self.last_result is not None and self.last_result.converged),
            )
        else:
            self.oscilloscope_panel.grid_forget()
            self.scope_btn.configure(fg_color="#1e293b", hover_color="#334155")
        self._sync_probe_markers()

    def _on_toggle_scope(self) -> None:
        self._close_popovers()
        self._set_scope_visible(not self.scope_visible)
        state_word = "opened" if self.scope_visible else "collapsed"
        self._set_status(f"Oscilloscope panel {state_word}.")

    # ------------------------------------------------------------------
    # Viewport & Space-Panning Handlers
    # ------------------------------------------------------------------

    def _on_viewport_changed(self, zoom_percent: int) -> None:
        self.zoom_btn.configure(text=f"{zoom_percent}%")

    def _on_reset_view_clicked(self) -> None:
        self._close_popovers()
        self.canvas.reset_view()

    def _on_space_press(self, _event: object) -> None:
        if not self._is_text_input_focused():
            self.canvas.set_space_pan_armed(True)

    def _on_space_release(self, _event: object) -> None:
        self.canvas.set_space_pan_armed(False)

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
        self.wire_color_dropdown.toggle_below(self.wire_split_frame, self)

    def _on_wire_color_chosen(self, color_name: str, hex_code: str) -> None:
        self.active_wire_color = hex_code
        self._update_wire_color_swatch(hex_code)
        self.canvas.set_active_wire_color(hex_code)

        if self.canvas.get_selected_wire() is not None:
            self.canvas.recolor_selected_wire(hex_code, color_name)
            return

        self.sidebar.set_active(None)
        self._set_tool_buttons_visual("wire")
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
        """Swap in an undone/redone circuit while preserving camera, selection, and sim state."""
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
        reset_camera: bool = True,
        scope_channels: tuple[str | None, str | None] | None = None,
    ) -> None:
        """Replace the active circuit cleanly and synchronize GUI, history, scope, and sim state."""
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
        if reset_camera:
            self.canvas.viewport.reset()
            self._on_viewport_changed(self.canvas.viewport.zoom_percent)
        self.canvas.set_simulation_result(None)

        self.sidebar.set_active(None)
        self._set_tool_buttons_visual("select")
        self.canvas.set_mode("select")
        self.multimeter_panel.reset_probes()
        self._update_wire_color_swatch(self.active_wire_color)

        if scope_channels is not None:
            self.oscilloscope_panel.set_channels(scope_channels[0], scope_channels[1])
            self._pending_scope_auto_fit = True
            self._set_scope_visible(True)
        else:
            self.oscilloscope_panel.reset_probes()
            self._pending_scope_auto_fit = self._circuit_has_ac_source()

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
            reset_camera=True,
        )

    def _on_demo_selected(self, preset_name: str) -> None:
        if preset_name == DEMO_PLACEHOLDER:
            return
        demo_circuit = get_demo_circuit(preset_name)
        scope_nodes = get_demo_scope_nodes(preset_name, demo_circuit)
        self.demo_menu.set(DEMO_PLACEHOLDER)

        extra_tip = (
            " Double-click SW1 to toggle the capacitor filter!"
            if "Rectifier" in preset_name
            else ""
        )
        self._load_circuit_into_workspace(
            demo_circuit,
            status_msg=f"Loaded demo '{preset_name}'. Click ▶ Run to simulate.{extra_tip}",
            filepath=None,
            reset_history=True,
            history_label=f"Load demo: {preset_name}",
            reset_camera=True,
            scope_channels=scope_nodes,
        )

    # ------------------------------------------------------------------
    # Simulation Execution (Auto-Dispatches DC vs. Transient AC)
    # ------------------------------------------------------------------

    def _circuit_has_ac_source(self) -> bool:
        """Return True if the circuit contains at least one ACVoltageSource."""
        return any(
            isinstance(comp, ACVoltageSource)
            for comp in self.circuit.components.values()
        )

    def _run_solver(self) -> None:
        if self._circuit_has_ac_source():
            result: SimulationResult = self.transient_solver.solve(self.circuit)
        else:
            result = self.solver.solve(self.circuit)

        self.last_result = result

        if result.converged:
            self.canvas.set_simulation_result(result)
            warn_note = (
                f" | {len(result.warnings)} warning(s)" if result.warnings else ""
            )
            if isinstance(result, TransientResult):
                self.sim_badge.configure(
                    text="AC RUN", fg_color="#0c4a6e", text_color="#38bdf8"
                )
                dt_str = format_engineering(result.dt, "s")
                self._set_status(
                    f"Transient AC solved ({len(result.times) - 1} steps, Δt={dt_str}){warn_note}."
                )
            else:
                self.sim_badge.configure(
                    text="RUNNING", fg_color="#14532d", text_color="#4ade80"
                )
                self._set_status(
                    f"DC simulation converged in {result.iterations} iteration(s){warn_note}."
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
        self.oscilloscope_panel.reset_probes()
        self._refresh_panels()
        self._set_status("Simulation state and instrument probes reset.")

    # ------------------------------------------------------------------
    # Event Callbacks
    # ------------------------------------------------------------------

    def _on_tool_selected(self, mode: str) -> None:
        self._close_popovers()
        self.sidebar.set_active(None)
        self._set_tool_buttons_visual(mode)
        self.canvas.set_mode(mode)
        if mode == "wire":
            color_name = get_wire_color_name(self.active_wire_color)
            self._set_status(
                f"Wire mode ({color_name}): click a terminal to start, grid dots for bends, "
                f"or click ▾ beside Wire to change colour."
            )
        else:
            self._set_status(f"Switched to {mode.capitalize()} mode.")

    def _on_library_component_selected(self, comp_key: str) -> None:
        self._close_popovers()
        self._set_tool_buttons_visual(None)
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
            reset_camera=False,
        )

    def _on_escape(self, _event: object) -> None:
        if self.wire_color_dropdown.is_open:
            self.wire_color_dropdown.close()
            return
        if self.canvas.has_active_action():
            self.canvas.cancel_active_action()
        else:
            self.sidebar.set_active(None)
            self._set_tool_buttons_visual("select")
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
        self._set_tool_buttons_visual(None)
        if role == "ammeter":
            self.canvas.set_mode("probe_component", probe_role="ammeter")
            self._set_status(
                "Ammeter Pick: click any component on the canvas to measure its current."
            )
        else:
            self.canvas.set_mode("probe_node", probe_role=role)
            labels = {
                "red": "Multimeter Red (+)",
                "black": "Multimeter Black (-)",
                "scope_ch1": "Oscilloscope CH1 (Yellow)",
                "scope_ch2": "Oscilloscope CH2 (Cyan)",
            }
            label = labels.get(role, role)
            self._set_status(
                f"Probe Pick ({label}): click any connected pin or wire on the canvas."
            )

    def _on_probe_picked(self, role: str, target_id: str) -> None:
        if role in ("scope_ch1", "scope_ch2"):
            self.oscilloscope_panel.set_probe_from_canvas(role, target_id)
        else:
            self.multimeter_panel.set_probe_from_canvas(role, target_id)
        self._set_tool_buttons_visual("select")
        self.canvas.set_mode("select")
        self._set_status(f"Assigned {role} probe -> {target_id}.")

    def _sync_probe_markers(self) -> None:
        markers = self.multimeter_panel.get_active_probes()
        if self.scope_visible:
            markers.update(self.oscilloscope_panel.get_active_probes())
        self.canvas.set_probe_markers(markers)

    def _refresh_panels(self) -> None:
        selected = self.canvas.get_selected_component()
        reading = (
            self.last_result.component_readings.get(selected.component_id)
            if selected and self.last_result and self.last_result.converged
            else None
        )
        self.properties_panel.set_component(selected, reading)
        self.multimeter_panel.refresh(self.circuit, self.last_result)

        auto_fit = (
            self._pending_scope_auto_fit
            and self.last_result is not None
            and self.last_result.converged
        )
        if auto_fit:
            self._pending_scope_auto_fit = False
        self.oscilloscope_panel.refresh(self.circuit, self.last_result, auto_fit=auto_fit)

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
