"""Main CustomTkinter application window for the 2D Circuit Simulator."""

import customtkinter as ctk

from circuit_sim.gui.canvas import CircuitCanvas
from circuit_sim.gui.sidebar import ComponentSidebar
from circuit_sim.models import Circuit, Component


class CircuitSimulatorApp(ctk.CTk):
    """Top-level desktop window combining toolbar, library, canvas, and inspector."""

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("CircuitLab — 2D DC Circuit Simulator & Demonstrator")
        self.geometry("1220x740")
        self.minsize(960, 600)

        self.circuit = Circuit("Workspace Circuit")

        self._build_layout()
        self._bind_shortcuts()
        self._update_circuit_stats()

    def _build_layout(self) -> None:
        # 3-row layout: top toolbar, expandable workspace row, bottom status bar.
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

        # Interaction mode selector.
        mode_label = ctk.CTkLabel(
            toolbar, text="Tool:", font=ctk.CTkFont(size=12, weight="bold")
        )
        mode_label.pack(side="left", padx=(14, 6), pady=8)

        self.mode_selector = ctk.CTkSegmentedButton(
            toolbar,
            values=["Select", "Wire", "Delete"],
            command=self._on_mode_segment_change,
        )
        self.mode_selector.set("Select")
        self.mode_selector.pack(side="left", padx=4, pady=8)

        # Component edit actions.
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
            width=90,
            fg_color="#7f1d1d",
            hover_color="#991b1b",
            command=self._on_clear_clicked,
        ).pack(side="left", padx=4, pady=8)

        # Simulation controls (activated in Milestone 4).
        sim_note = ctk.CTkLabel(
            toolbar,
            text="Simulation controls activate in Milestone 4",
            font=ctk.CTkFont(size=11),
            text_color="#64748b",
        )
        sim_note.pack(side="right", padx=14)

        for label in ("Reset", "Stop", "Run"):
            ctk.CTkButton(
                toolbar,
                text=label,
                width=68,
                state="disabled",
                fg_color="#1e293b",
            ).pack(side="right", padx=3, pady=8)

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
            on_selection_change=self._update_inspector,
            on_circuit_change=self._update_circuit_stats,
            on_status_message=self._set_status,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)

    def _build_right_panel(self) -> None:
        right_panel = ctk.CTkFrame(self, width=250, corner_radius=8)
        right_panel.grid(row=1, column=2, sticky="nse", padx=(4, 8), pady=8)
        right_panel.grid_propagate(False)

        # Card 1: Component Inspector (full property editing added in Milestone 4).
        props_card = ctk.CTkFrame(right_panel, corner_radius=8, fg_color="#1e293b")
        props_card.pack(fill="x", padx=10, pady=(10, 6))

        ctk.CTkLabel(
            props_card,
            text="Component Inspector",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=10, pady=(8, 4))

        self.inspector_text = ctk.CTkLabel(
            props_card,
            text="No component selected.\n\nClick any part on the canvas\nto inspect its pins and nodes.",
            font=ctk.CTkFont(size=12),
            text_color="#cbd5e1",
            justify="left",
            wraplength=210,
        )
        self.inspector_text.pack(anchor="w", padx=10, pady=(0, 10))

        # Card 2: Live Netlist Summary.
        netlist_card = ctk.CTkFrame(right_panel, corner_radius=8, fg_color="#1e293b")
        netlist_card.pack(fill="x", padx=10, pady=6)

        ctk.CTkLabel(
            netlist_card,
            text="Circuit Topology",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=10, pady=(8, 4))

        self.stats_label = ctk.CTkLabel(
            netlist_card,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="#94a3b8",
            justify="left",
            wraplength=210,
        )
        self.stats_label.pack(anchor="w", padx=10, pady=(0, 10))

        # Card 3: Virtual Multimeter placeholder (wired up in Milestone 4).
        meter_card = ctk.CTkFrame(right_panel, corner_radius=8, fg_color="#1e293b")
        meter_card.pack(fill="x", padx=10, pady=6)

        ctk.CTkLabel(
            meter_card,
            text="Virtual Multimeter",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=10, pady=(8, 4))

        display = ctk.CTkLabel(
            meter_card,
            text="---.-- V",
            font=ctk.CTkFont(family="monospace", size=22, weight="bold"),
            fg_color="#0f172a",
            text_color="#22c55e",
            corner_radius=6,
            height=46,
        )
        display.pack(fill="x", padx=10, pady=(2, 6))

        ctk.CTkLabel(
            meter_card,
            text="Voltage, Current, and Ohmmeter\nprobing arrives in Milestone 4.",
            font=ctk.CTkFont(size=11),
            text_color="#64748b",
            justify="left",
        ).pack(anchor="w", padx=10, pady=(0, 10))

    def _build_status_bar(self) -> None:
        bar = ctk.CTkFrame(self, height=28, corner_radius=0, fg_color="#0f172a")
        bar.grid(row=2, column=0, columnspan=3, sticky="ew")

        self.status_label = ctk.CTkLabel(
            bar,
            text="Ready — Select a component from the left library to begin.",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
        )
        self.status_label.pack(side="left", padx=12, pady=3)

    def _bind_shortcuts(self) -> None:
        self.bind("<r>", lambda _e: self._on_rotate_clicked())
        self.bind("<R>", lambda _e: self._on_rotate_clicked())
        self.bind("<Delete>", lambda _e: self.canvas.delete_selected())
        self.bind("<BackSpace>", lambda _e: self.canvas.delete_selected())
        self.bind("<Escape>", self._on_escape)

    # ------------------------------------------------------------------
    # Event Callbacks
    # ------------------------------------------------------------------

    def _on_mode_segment_change(self, value: str) -> None:
        self.sidebar.set_active(None)
        mode = value.lower()
        self.canvas.set_mode(mode)
        self._set_status(f"Switched to {value} mode.")

    def _on_library_component_selected(self, comp_key: str) -> None:
        self.mode_selector.set("")
        self.canvas.set_mode("place", comp_key=comp_key)
        self._set_status(f"Place mode: click any grid point to place '{comp_key}'.")

    def _on_rotate_clicked(self) -> None:
        self.canvas.rotate_selected()

    def _on_clear_clicked(self) -> None:
        self.circuit.components.clear()
        self.circuit.wires.clear()
        self.circuit.nodes.clear()
        self.circuit._id_counters.clear()
        self.circuit._wire_counter = 0
        self.canvas.selected_component_id = None
        self.canvas.wire_start_pin = None
        self.canvas.redraw()
        self._update_inspector(None)
        self._update_circuit_stats()
        self._set_status("Workspace cleared.")

    def _on_escape(self, _event: object) -> None:
        if self.canvas.wire_start_pin is not None:
            self.canvas.cancel_active_action()
        else:
            self.sidebar.set_active(None)
            self.mode_selector.set("Select")
            self.canvas.set_mode("select")
            self._set_status("Returned to Select mode.")

    def _update_inspector(self, component: Component | None) -> None:
        if component is None:
            self.inspector_text.configure(
                text="No component selected.\n\nClick any part on the canvas\nto inspect its pins and nodes."
            )
            return

        pins = "\n".join(
            f"  • {name}: {term.node_id or 'unconnected'}"
            for name, term in component.terminals.items()
        )
        info = (
            f"ID: {component.component_id}\n"
            f"Type: {component.component_type}\n"
            f"Values: {component.properties_summary()}\n"
            f"Grid: ({component.grid_x}, {component.grid_y}) @ {component.rotation}°\n"
            f"Terminals:\n{pins}"
        )
        self.inspector_text.configure(text=info)

    def _update_circuit_stats(self) -> None:
        num_parts = len(self.circuit.components)
        num_wires = len(self.circuit.wires)
        num_nodes = len(self.circuit.nodes)
        gnd_status = "Present" if self.circuit.has_ground() else "Missing"
        node_names = ", ".join(sorted(self.circuit.nodes.keys())) or "none"

        self.stats_label.configure(
            text=(
                f"Components: {num_parts}\n"
                f"Wires: {num_wires}\n"
                f"Electrical Nodes: {num_nodes}\n"
                f"Ground (GND): {gnd_status}\n"
                f"Node IDs: {node_names}"
            )
        )

    def _set_status(self, message: str) -> None:
        self.status_label.configure(text=message)


def main() -> None:
    """Launch the CustomTkinter circuit simulator application."""
    app = CircuitSimulatorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
