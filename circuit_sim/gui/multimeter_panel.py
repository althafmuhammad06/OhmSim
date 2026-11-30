"""Interactive Virtual Multimeter panel for Voltage (V), Current (A), and Resistance (Ω)."""

from collections.abc import Callable
import math

import customtkinter as ctk

from circuit_sim.engine import SimulationResult, VirtualMultimeter
from circuit_sim.models import Circuit, Ground

NONE_LABEL = "(none)"


class VirtualMultimeterPanel(ctk.CTkFrame):
    """Virtual digital multimeter supporting dropdown selection and canvas probing."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        on_request_pick: Callable[[str], None],
        on_probes_changed: Callable[[], None],
    ) -> None:
        super().__init__(master, corner_radius=8, fg_color="#1e293b")
        self._on_request_pick = on_request_pick
        self._on_probes_changed = on_probes_changed

        self._meter = VirtualMultimeter()
        self._circuit: Circuit | None = None
        self._sim_result: SimulationResult | None = None

        self.mode: str = "V"  # "V", "A", or "Ω"
        self.red_node: str | None = None
        self.black_node: str | None = None
        self.target_component: str | None = None
        self._thevenin_var = ctk.BooleanVar(value=False)

        self._build_ui()

    def _build_ui(self) -> None:
        ctk.CTkLabel(
            self,
            text="Virtual Multimeter",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=10, pady=(8, 4))

        self.mode_switch = ctk.CTkSegmentedButton(
            self,
            values=["V", "A", "Ω"],
            command=self._on_mode_changed,
        )
        self.mode_switch.set("V")
        self.mode_switch.pack(fill="x", padx=10, pady=(2, 6))

        # LCD-style digital readout.
        self.lcd_label = ctk.CTkLabel(
            self,
            text="--.-- V",
            font=ctk.CTkFont(family="monospace", size=20, weight="bold"),
            fg_color="#0f172a",
            text_color="#22c55e",
            corner_radius=6,
            height=46,
        )
        self.lcd_label.pack(fill="x", padx=10, pady=(0, 4))

        self.detail_label = ctk.CTkLabel(
            self,
            text="Select probes to measure.",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
            justify="left",
            wraplength=220,
        )
        self.detail_label.pack(anchor="w", padx=10, pady=(0, 6))

        # --- Node probe controls (shown in V and Ω modes) ---
        self._node_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._node_frame.pack(fill="x", padx=10, pady=(0, 6))

        # Red Probe row.
        red_row = ctk.CTkFrame(self._node_frame, fg_color="transparent")
        red_row.pack(fill="x", pady=2)
        ctk.CTkLabel(
            red_row,
            text="Red (+):",
            width=56,
            anchor="w",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#f87171",
        ).pack(side="left")
        self.red_menu = ctk.CTkOptionMenu(
            red_row,
            values=[NONE_LABEL],
            width=84,
            height=26,
            command=self._on_red_selected,
        )
        self.red_menu.pack(side="left", padx=(2, 4), fill="x", expand=True)
        ctk.CTkButton(
            red_row,
            text="Pick",
            width=46,
            height=26,
            fg_color="#991b1b",
            hover_color="#b91c1c",
            command=lambda: self._on_request_pick("red"),
        ).pack(side="left")

        # Black Probe row.
        blk_row = ctk.CTkFrame(self._node_frame, fg_color="transparent")
        blk_row.pack(fill="x", pady=2)
        ctk.CTkLabel(
            blk_row,
            text="Blk (-):",
            width=56,
            anchor="w",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#cbd5e1",
        ).pack(side="left")
        self.black_menu = ctk.CTkOptionMenu(
            blk_row,
            values=[NONE_LABEL],
            width=84,
            height=26,
            command=self._on_black_selected,
        )
        self.black_menu.pack(side="left", padx=(2, 4), fill="x", expand=True)
        ctk.CTkButton(
            blk_row,
            text="Pick",
            width=46,
            height=26,
            fg_color="#334155",
            hover_color="#475569",
            command=lambda: self._on_request_pick("black"),
        ).pack(side="left")

        # Optional Thevenin checkbox (only packed in Ω mode).
        self.thevenin_checkbox = ctk.CTkCheckBox(
            self._node_frame,
            text="Thevenin R (zero live sources)",
            variable=self._thevenin_var,
            font=ctk.CTkFont(size=11),
            checkbox_width=16,
            checkbox_height=16,
            command=self._update_reading,
        )

        # --- Component probe controls (shown in A mode) ---
        self._comp_frame = ctk.CTkFrame(self, fg_color="transparent")
        comp_row = ctk.CTkFrame(self._comp_frame, fg_color="transparent")
        comp_row.pack(fill="x", pady=2)
        ctk.CTkLabel(
            comp_row,
            text="Part:",
            width=42,
            anchor="w",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#38bdf8",
        ).pack(side="left")
        self.comp_menu = ctk.CTkOptionMenu(
            comp_row,
            values=[NONE_LABEL],
            width=98,
            height=26,
            command=self._on_comp_selected,
        )
        self.comp_menu.pack(side="left", padx=(2, 4), fill="x", expand=True)
        ctk.CTkButton(
            comp_row,
            text="Pick",
            width=46,
            height=26,
            fg_color="#0369a1",
            hover_color="#0284c7",
            command=lambda: self._on_request_pick("ammeter"),
        ).pack(side="left")

    def _on_mode_changed(self, new_mode: str) -> None:
        self.mode = new_mode
        if new_mode == "A":
            self._node_frame.pack_forget()
            self._comp_frame.pack(fill="x", padx=10, pady=(0, 8))
        else:
            self._comp_frame.pack_forget()
            self._node_frame.pack(fill="x", padx=10, pady=(0, 8))
            if new_mode == "Ω":
                self.thevenin_checkbox.pack(anchor="w", pady=(6, 0))
            else:
                self.thevenin_checkbox.pack_forget()

        self._update_reading()
        self._on_probes_changed()

    def _on_red_selected(self, value: str) -> None:
        self.red_node = None if value == NONE_LABEL else value
        self._update_reading()
        self._on_probes_changed()

    def _on_black_selected(self, value: str) -> None:
        self.black_node = None if value == NONE_LABEL else value
        self._update_reading()
        self._on_probes_changed()

    def _on_comp_selected(self, value: str) -> None:
        self.target_component = None if value == NONE_LABEL else value
        self._update_reading()
        self._on_probes_changed()

    def set_probe_from_canvas(self, role: str, target_id: str) -> None:
        """Assign a probe target picked directly by clicking on the 2D canvas."""
        if role == "red":
            self.red_node = target_id
            self.red_menu.set(target_id)
        elif role == "black":
            self.black_node = target_id
            self.black_menu.set(target_id)
        elif role == "ammeter":
            self.target_component = target_id
            self.comp_menu.set(target_id)

        self._update_reading()
        self._on_probes_changed()

    def reset_probes(self) -> None:
        """Clear active probe selections."""
        self.red_node = None
        self.black_node = None
        self.target_component = None
        self._update_reading()
        self._on_probes_changed()

    def get_active_probes(self) -> dict[str, str]:
        """Return currently active probe targets so the canvas can draw markers."""
        markers: dict[str, str] = {}
        if self.mode in ("V", "Ω"):
            if self.red_node:
                markers["red_node"] = self.red_node
            if self.black_node:
                markers["black_node"] = self.black_node
        elif self.mode == "A" and self.target_component:
            markers["component"] = self.target_component
        return markers

    def refresh(
        self,
        circuit: Circuit,
        sim_result: SimulationResult | None,
    ) -> None:
        """Sync dropdown choices with the current circuit and recompute the reading."""
        self._circuit = circuit
        self._sim_result = sim_result

        node_ids = sorted(circuit.nodes.keys())
        node_options = node_ids if node_ids else [NONE_LABEL]
        self.red_menu.configure(values=node_options)
        self.black_menu.configure(values=node_options)

        if self.red_node not in node_ids:
            non_gnd = [n for n in node_ids if n != "GND"]
            self.red_node = non_gnd[0] if non_gnd else (node_ids[0] if node_ids else None)
        if self.black_node not in node_ids:
            self.black_node = "GND" if "GND" in node_ids else (node_ids[-1] if node_ids else None)

        self.red_menu.set(self.red_node or NONE_LABEL)
        self.black_menu.set(self.black_node or NONE_LABEL)

        comp_ids = sorted(
            cid
            for cid, comp in circuit.components.items()
            if not isinstance(comp, Ground)
        )
        comp_options = comp_ids if comp_ids else [NONE_LABEL]
        self.comp_menu.configure(values=comp_options)

        if self.target_component not in comp_ids:
            self.target_component = comp_ids[0] if comp_ids else None
        self.comp_menu.set(self.target_component or NONE_LABEL)

        self._update_reading()

    def _update_reading(self) -> None:
        if self._circuit is None:
            return

        if self.mode == "V":
            if self._sim_result is None or not self._sim_result.converged:
                self._set_display("--.-- V", "#94a3b8", "Click Run to measure voltage.")
                return
            if not self.red_node or not self.black_node:
                self._set_display("--.-- V", "#94a3b8", "Wire components to create nodes.")
                return
            meas = self._meter.measure_voltage(
                self._sim_result, self.red_node, self.black_node
            )
            color = "#22c55e" if meas.valid else "#ef4444"
            self._set_display(meas.formatted, color, meas.message)

        elif self.mode == "A":
            if self._sim_result is None or not self._sim_result.converged:
                self._set_display("--.-- A", "#94a3b8", "Click Run to measure current.")
                return
            if not self.target_component:
                self._set_display("--.-- A", "#94a3b8", "Place a component to measure.")
                return
            meas = self._meter.measure_current(self._sim_result, self.target_component)
            color = "#38bdf8" if meas.valid else "#ef4444"
            self._set_display(meas.formatted, color, meas.message)

        elif self.mode == "Ω":
            if not self.red_node or not self.black_node:
                self._set_display("--.-- Ω", "#94a3b8", "Select two nodes to measure R.")
                return
            meas = self._meter.measure_resistance(
                self._circuit,
                self.red_node,
                self.black_node,
                allow_powered_thevenin=self._thevenin_var.get(),
            )
            if not meas.valid:
                color = "#ef4444"
            elif math.isinf(meas.value):
                color = "#f59e0b"
            else:
                color = "#22c55e"
            self._set_display(meas.formatted, color, meas.message)

    def _set_display(self, text: str, color: str, detail: str) -> None:
        self.lcd_label.configure(text=text, text_color=color)
        self.detail_label.configure(text=detail)
