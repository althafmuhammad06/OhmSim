"""Interactive component properties editor and live simulation readout panel."""

from collections.abc import Callable
import math
import tkinter as tk

import customtkinter as ctk

from circuit_sim.engine import ComponentReading, format_engineering
from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
    Component,
    DCVoltageSource,
    Diode,
    Ground,
    Inductor,
    Lamp,
    LED,
    Resistor,
    Switch,
)

RESISTANCE_UNITS: list[tuple[str, float]] = [
    ("Ω", 1.0),
    ("kΩ", 1e3),
    ("MΩ", 1e6),
]
CAPACITANCE_UNITS: list[tuple[str, float]] = [
    ("nF", 1e-9),
    ("µF", 1e-6),
    ("mF", 1e-3),
    ("F", 1.0),
]
INDUCTANCE_UNITS: list[tuple[str, float]] = [
    ("µH", 1e-6),
    ("mH", 1e-3),
    ("H", 1.0),
]
FREQUENCY_UNITS: list[tuple[str, float]] = [
    ("Hz", 1.0),
    ("kHz", 1e3),
]


def _choose_unit(value: float, units: list[tuple[str, float]]) -> tuple[float, str]:
    """Select the cleanest engineering unit for displaying a value in an entry box."""
    abs_val = abs(value)
    for label, scale in reversed(units):
        if abs_val >= scale:
            return (value / scale, label)
    first_label, first_scale = units[0]
    return (value / first_scale, first_label)


class PropertiesPanel(ctk.CTkFrame):
    """Right-sidebar card for editing the selected component and viewing live readings."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        on_property_changed: Callable[[Component], None],
    ) -> None:
        super().__init__(master, corner_radius=8, fg_color="#1e293b")
        self._on_property_changed = on_property_changed
        self._component: Component | None = None
        self._reading: ComponentReading | None = None
        self._syncing_ac_fields: bool = False
        self._ac_hint_label: ctk.CTkLabel | None = None
        self._lamp_hint_label: ctk.CTkLabel | None = None

        self._header_label = ctk.CTkLabel(
            self,
            text="Component Properties",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._header_label.pack(anchor="w", padx=10, pady=(8, 4))

        self._meta_label = ctk.CTkLabel(
            self,
            text="No component selected.\nClick a component on the canvas\nto edit its electrical values.",
            font=ctk.CTkFont(size=12),
            text_color="#94a3b8",
            justify="left",
            wraplength=220,
        )
        self._meta_label.pack(anchor="w", padx=10, pady=(0, 6))

        self._editor_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._editor_frame.pack(fill="x", padx=10, pady=(0, 4))

        self._error_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="#f87171",
            justify="left",
            wraplength=220,
        )
        self._error_label.pack(anchor="w", padx=10, pady=(0, 4))

        self._reading_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(family="monospace", size=11),
            text_color="#38bdf8",
            justify="left",
            wraplength=220,
        )
        self._reading_label.pack(anchor="w", padx=10, pady=(0, 8))

        self._entries: dict[str, ctk.CTkEntry] = {}
        self._menus: dict[str, ctk.CTkOptionMenu] = {}

    def set_component(
        self,
        component: Component | None,
        reading: ComponentReading | None = None,
    ) -> None:
        """Display and populate editable controls for the selected component."""
        self._component = component
        self._reading = reading
        self._error_label.configure(text="")
        self._clear_editor_widgets()

        if component is None:
            self._header_label.configure(text="Component Properties")
            self._meta_label.configure(
                text="No component selected.\nClick a component on the canvas\nto edit its electrical values."
            )
            self._reading_label.configure(text="")
            return

        self._header_label.configure(
            text=f"{component.component_id} — {component.component_type}"
        )
        pins = ", ".join(
            f"{name}→{term.node_id or 'open'}"
            for name, term in component.terminals.items()
        )
        self._meta_label.configure(
            text=f"Grid: ({component.grid_x}, {component.grid_y}) @ {component.rotation}°\nPins: {pins}"
        )

        self._build_fields_for(component)
        self.update_reading(reading)

    def update_reading(self, reading: ComponentReading | None) -> None:
        """Refresh live simulation readouts without rebuilding input boxes."""
        self._reading = reading
        if self._component is None or reading is None:
            self._reading_label.configure(text="")
            return

        if reading.is_ac:
            v_rms = format_engineering(reading.voltage_drop, "V")
            v_avg = format_engineering(reading.average_voltage, "V")
            v_pk = format_engineering(reading.peak_voltage, "V")
            i_rms = format_engineering(reading.current, "A")
            i_avg = format_engineering(reading.average_current, "A")
            p_avg = format_engineering(reading.power, "W")
            self._reading_label.configure(
                text=(
                    f"Live AC Readout:\n"
                    f"  V_rms  : {v_rms}\n"
                    f"  V_avg  : {v_avg}\n"
                    f"  V_peak : {v_pk}\n"
                    f"  I_rms  : {i_rms}\n"
                    f"  I_avg  : {i_avg}\n"
                    f"  P_avg  : {p_avg}\n"
                    f"  State  : {reading.state}"
                )
            )
        else:
            v_str = format_engineering(reading.voltage_drop, "V")
            i_str = format_engineering(reading.current, "A")
            p_str = format_engineering(reading.power, "W")
            self._reading_label.configure(
                text=(
                    f"Live Readout:\n"
                    f"  V_drop : {v_str}\n"
                    f"  Current: {i_str}\n"
                    f"  Power  : {p_str}\n"
                    f"  State  : {reading.state}"
                )
            )

    def _clear_editor_widgets(self) -> None:
        for child in self._editor_frame.winfo_children():
            child.destroy()
        self._entries.clear()
        self._menus.clear()
        self._ac_hint_label = None
        self._lamp_hint_label = None

    def _add_labeled_entry(
        self,
        key: str,
        label_text: str,
        initial_value: str,
        unit_options: list[str] | None = None,
        initial_unit: str | None = None,
    ) -> ctk.CTkEntry:
        ctk.CTkLabel(
            self._editor_frame,
            text=label_text,
            font=ctk.CTkFont(size=11),
            text_color="#cbd5e1",
        ).pack(anchor="w", pady=(4, 1))

        row = ctk.CTkFrame(self._editor_frame, fg_color="transparent")
        row.pack(fill="x", pady=(0, 2))

        entry = ctk.CTkEntry(row, height=28)
        entry.insert(0, initial_value)
        entry.bind("<Return>", lambda _e: self._apply_changes())
        entry.pack(side="left", fill="x", expand=True)
        self._entries[key] = entry

        if unit_options:
            menu = ctk.CTkOptionMenu(
                row,
                values=unit_options,
                width=68,
                height=28,
            )
            menu.set(initial_unit or unit_options[0])
            menu.pack(side="left", padx=(6, 0))
            self._menus[f"{key}_unit"] = menu

        return entry

    def _add_option_menu(
        self,
        key: str,
        label_text: str,
        values: list[str],
        initial_value: str,
        command: Callable[[str], None] | None = None,
    ) -> None:
        ctk.CTkLabel(
            self._editor_frame,
            text=label_text,
            font=ctk.CTkFont(size=11),
            text_color="#cbd5e1",
        ).pack(anchor="w", pady=(4, 1))

        menu = ctk.CTkOptionMenu(
            self._editor_frame,
            values=values,
            height=28,
            command=command,
        )
        menu.set(initial_value)
        menu.pack(fill="x", pady=(0, 2))
        self._menus[key] = menu

    def _build_fields_for(self, comp: Component) -> None:
        if isinstance(comp, Ground):
            ctk.CTkLabel(
                self._editor_frame,
                text="Fixed 0 V reference node.",
                font=ctk.CTkFont(size=11),
                text_color="#22c55e",
            ).pack(anchor="w", pady=4)
            return

        if isinstance(comp, Switch):
            btn_text = (
                "Switch: CLOSED (Click to Open)"
                if comp.is_closed
                else "Switch: OPEN (Click to Close)"
            )
            btn_color = "#15803d" if comp.is_closed else "#334155"
            ctk.CTkButton(
                self._editor_frame,
                text=btn_text,
                height=34,
                fg_color=btn_color,
                hover_color="#166534" if comp.is_closed else "#475569",
                command=self._toggle_switch,
            ).pack(fill="x", pady=(6, 4))
            ctk.CTkLabel(
                self._editor_frame,
                text="Tip: Double-click any switch on the\ncanvas in Select mode to toggle it.",
                font=ctk.CTkFont(size=10),
                text_color="#94a3b8",
                justify="left",
            ).pack(anchor="w", pady=(2, 2))
            return

        if isinstance(comp, Lamp):
            v_entry = self._add_labeled_entry(
                "rated_voltage", "Rated Voltage (V)", f"{comp.rated_voltage:g}"
            )
            p_entry = self._add_labeled_entry(
                "rated_power", "Rated Power (W)", f"{comp.rated_power:g}"
            )
            v_entry.bind("<KeyRelease>", lambda _e: self._refresh_lamp_hint())
            p_entry.bind("<KeyRelease>", lambda _e: self._refresh_lamp_hint())
            self._lamp_hint_label = ctk.CTkLabel(
                self._editor_frame,
                text="",
                font=ctk.CTkFont(size=10),
                text_color="#94a3b8",
                justify="left",
                wraplength=215,
            )
            self._lamp_hint_label.pack(anchor="w", pady=(2, 2))
            self._refresh_lamp_hint()

        elif isinstance(comp, Resistor):
            val, unit = _choose_unit(comp.resistance, RESISTANCE_UNITS)
            self._add_labeled_entry(
                "resistance",
                "Resistance",
                f"{val:g}",
                [u for u, _ in RESISTANCE_UNITS],
                unit,
            )
        elif isinstance(comp, Capacitor):
            val, unit = _choose_unit(comp.capacitance, CAPACITANCE_UNITS)
            self._add_labeled_entry(
                "capacitance",
                "Capacitance",
                f"{val:g}",
                [u for u, _ in CAPACITANCE_UNITS],
                unit,
            )
        elif isinstance(comp, Inductor):
            val, unit = _choose_unit(comp.inductance, INDUCTANCE_UNITS)
            self._add_labeled_entry(
                "inductance",
                "Inductance",
                f"{val:g}",
                [u for u, _ in INDUCTANCE_UNITS],
                unit,
            )
        elif isinstance(comp, DCVoltageSource):
            self._add_labeled_entry("voltage", "DC Voltage (V)", f"{comp.voltage:g}")
            self._add_labeled_entry(
                "internal_resistance",
                "Internal Resistance (Ω)",
                f"{comp.internal_resistance:g}",
            )
            self._add_option_menu(
                "source_type",
                "Source Type",
                sorted(DCVoltageSource.VALID_SOURCE_TYPES),
                comp.source_type,
            )
        elif isinstance(comp, ACVoltageSource):
            self._add_option_menu(
                "waveform",
                "Waveform",
                ["sine", "square", "sawtooth", "triangle"],
                comp.waveform,
                command=self._on_ac_waveform_changed,
            )
            peak_entry = self._add_labeled_entry(
                "amplitude", "AC Peak (Vp)", f"{comp.amplitude:.4g}"
            )
            rms_entry = self._add_labeled_entry(
                "rms_voltage", "AC RMS (Vrms)", f"{comp.rms_voltage:.4g}"
            )
            peak_entry.bind("<KeyRelease>", self._on_ac_peak_key_release)
            rms_entry.bind("<KeyRelease>", self._on_ac_rms_key_release)

            self._ac_hint_label = ctk.CTkLabel(
                self._editor_frame,
                text="",
                font=ctk.CTkFont(size=10),
                text_color="#94a3b8",
                justify="left",
                wraplength=215,
            )
            self._ac_hint_label.pack(anchor="w", pady=(2, 2))

            freq_val, freq_unit = _choose_unit(comp.frequency, FREQUENCY_UNITS)
            self._add_labeled_entry(
                "frequency",
                "Frequency",
                f"{freq_val:g}",
                [u for u, _ in FREQUENCY_UNITS],
                freq_unit,
            )
            dc_entry = self._add_labeled_entry(
                "dc_offset", "DC Offset (V)", f"{comp.dc_offset:g}"
            )
            dc_entry.bind("<KeyRelease>", lambda _e: self._refresh_ac_hint())
            self._add_labeled_entry(
                "phase_deg", "Phase (deg)", f"{comp.phase_deg:g}"
            )
            self._add_labeled_entry(
                "internal_resistance",
                "Internal Resistance (Ω)",
                f"{comp.internal_resistance:g}",
            )
            self._refresh_ac_hint()

        elif isinstance(comp, LED):
            self._add_option_menu(
                "color",
                "LED Color Preset",
                sorted(LED.COLOR_PRESETS.keys()),
                comp.color,
                command=self._on_led_color_changed,
            )
            self._add_labeled_entry(
                "forward_voltage",
                "Forward Voltage Vf (V)",
                f"{comp.forward_voltage:g}",
            )
            self._add_labeled_entry(
                "max_current_ma",
                "Max Safe Current (mA)",
                f"{comp.max_current * 1000:g}",
            )
        elif isinstance(comp, Diode):
            presets = sorted(Diode.DIODE_PRESETS.keys())
            current_type = comp.diode_type if comp.diode_type in presets else "silicon"
            self._add_option_menu(
                "diode_type",
                "Diode Preset",
                presets,
                current_type,
                command=self._on_diode_preset_changed,
            )
            self._add_labeled_entry(
                "forward_voltage",
                "Forward Voltage Vf (V)",
                f"{comp.forward_voltage:g}",
            )

        ctk.CTkButton(
            self._editor_frame,
            text="Apply Changes",
            height=30,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            command=self._apply_changes,
        ).pack(fill="x", pady=(8, 2))

    # ------------------------------------------------------------------
    # Live AC Source & Lamp Hints
    # ------------------------------------------------------------------

    def _set_entry_text(self, key: str, value: str) -> None:
        entry = self._entries.get(key)
        if entry is None:
            return
        entry.delete(0, tk.END)
        entry.insert(0, value)

    def _refresh_lamp_hint(self) -> None:
        if self._lamp_hint_label is None:
            return
        try:
            v = float(self._entries["rated_voltage"].get().strip())
            p = float(self._entries["rated_power"].get().strip())
            if v > 0 and p > 0:
                r = (v**2) / p
                self._lamp_hint_label.configure(
                    text=f"Filament R = V² / P = {format_engineering(r, 'Ω')}"
                )
                return
        except (KeyError, ValueError):
            pass
        self._lamp_hint_label.configure(text="Filament R = V² / P")

    def _on_ac_peak_key_release(self, _event: object) -> None:
        if self._syncing_ac_fields or "waveform" not in self._menus:
            return
        try:
            vp = float(self._entries["amplitude"].get().strip())
        except ValueError:
            return
        if vp < 0:
            return

        factor = ACVoltageSource.crest_factor_for(self._menus["waveform"].get())
        self._syncing_ac_fields = True
        try:
            self._set_entry_text("rms_voltage", f"{vp / factor:.4g}")
        finally:
            self._syncing_ac_fields = False
        self._refresh_ac_hint()

    def _on_ac_rms_key_release(self, _event: object) -> None:
        if self._syncing_ac_fields or "waveform" not in self._menus:
            return
        try:
            vrms = float(self._entries["rms_voltage"].get().strip())
        except ValueError:
            return
        if vrms < 0:
            return

        factor = ACVoltageSource.crest_factor_for(self._menus["waveform"].get())
        self._syncing_ac_fields = True
        try:
            self._set_entry_text("amplitude", f"{vrms * factor:.4g}")
        finally:
            self._syncing_ac_fields = False
        self._refresh_ac_hint()

    def _on_ac_waveform_changed(self, selected_waveform: str) -> None:
        """Hold AC Peak fixed when switching waveform and recompute AC RMS."""
        if "amplitude" not in self._entries:
            return
        try:
            vp = float(self._entries["amplitude"].get().strip())
        except ValueError:
            self._refresh_ac_hint()
            return
        if vp >= 0:
            factor = ACVoltageSource.crest_factor_for(selected_waveform)
            self._syncing_ac_fields = True
            try:
                self._set_entry_text("rms_voltage", f"{vp / factor:.4g}")
            finally:
                self._syncing_ac_fields = False
        self._refresh_ac_hint()

    def _refresh_ac_hint(self) -> None:
        if self._ac_hint_label is None or "waveform" not in self._menus:
            return
        wf = self._menus["waveform"].get()
        formula = ACVoltageSource.WAVEFORM_RMS_FORMULAS.get(wf, "")
        extra = ""
        try:
            vrms = float(self._entries["rms_voltage"].get().strip())
            vdc = float(self._entries["dc_offset"].get().strip())
            if abs(vdc) > 1e-12 and vrms >= 0:
                total_rms = math.hypot(vdc, vrms)
                extra = f"\nTotal RMS (with DC): {total_rms:.3g} V"
        except (KeyError, ValueError):
            pass
        self._ac_hint_label.configure(text=formula + extra)

    # ------------------------------------------------------------------
    # Other Preset Callbacks & Apply Logic
    # ------------------------------------------------------------------

    def _on_led_color_changed(self, selected_color: str) -> None:
        if "forward_voltage" in self._entries:
            vf = LED.COLOR_PRESETS.get(selected_color, 2.0)
            self._set_entry_text("forward_voltage", f"{vf:g}")

    def _on_diode_preset_changed(self, selected_type: str) -> None:
        if "forward_voltage" in self._entries:
            vf = Diode.DIODE_PRESETS.get(selected_type, 0.7)
            self._set_entry_text("forward_voltage", f"{vf:g}")

    def _toggle_switch(self) -> None:
        if isinstance(self._component, Switch):
            self._component.toggle()
            self._on_property_changed(self._component)

    def _parse_float(self, key: str, field_name: str) -> float:
        raw = self._entries[key].get().strip()
        try:
            return float(raw)
        except ValueError as exc:
            raise ValueError(f"{field_name} must be a valid number.") from exc

    def _apply_changes(self) -> None:
        comp = self._component
        if comp is None:
            return

        try:
            if isinstance(comp, Lamp):
                rated_v = self._parse_float("rated_voltage", "Rated voltage")
                rated_p = self._parse_float("rated_power", "Rated power")
                comp.update_ratings(rated_v, rated_p)

            elif isinstance(comp, Resistor):
                raw_val = self._parse_float("resistance", "Resistance")
                unit_label = self._menus["resistance_unit"].get()
                scale = dict(RESISTANCE_UNITS)[unit_label]
                value = raw_val * scale
                if value <= 0:
                    raise ValueError("Resistance must be greater than 0 Ω.")
                comp.resistance = value

            elif isinstance(comp, Capacitor):
                raw_val = self._parse_float("capacitance", "Capacitance")
                unit_label = self._menus["capacitance_unit"].get()
                scale = dict(CAPACITANCE_UNITS)[unit_label]
                value = raw_val * scale
                if value <= 0:
                    raise ValueError("Capacitance must be greater than 0 F.")
                comp.capacitance = value

            elif isinstance(comp, Inductor):
                raw_val = self._parse_float("inductance", "Inductance")
                unit_label = self._menus["inductance_unit"].get()
                scale = dict(INDUCTANCE_UNITS)[unit_label]
                value = raw_val * scale
                if value <= 0:
                    raise ValueError("Inductance must be greater than 0 H.")
                comp.inductance = value

            elif isinstance(comp, DCVoltageSource):
                voltage = self._parse_float("voltage", "Voltage")
                r_int = self._parse_float("internal_resistance", "Internal resistance")
                if r_int < 0:
                    raise ValueError("Internal resistance cannot be negative.")
                comp.voltage = voltage
                comp.internal_resistance = r_int
                comp.source_type = self._menus["source_type"].get()

            elif isinstance(comp, ACVoltageSource):
                waveform = self._menus["waveform"].get()
                amplitude = self._parse_float("amplitude", "AC Peak")
                if amplitude < 0:
                    raise ValueError("AC Peak cannot be negative.")
                raw_freq = self._parse_float("frequency", "Frequency")
                freq_scale = dict(FREQUENCY_UNITS)[self._menus["frequency_unit"].get()]
                frequency = raw_freq * freq_scale
                if frequency <= 0:
                    raise ValueError("Frequency must be greater than 0 Hz.")
                dc_offset = self._parse_float("dc_offset", "DC Offset")
                phase_deg = self._parse_float("phase_deg", "Phase")
                r_int = self._parse_float("internal_resistance", "Internal resistance")
                if r_int < 0:
                    raise ValueError("Internal resistance cannot be negative.")

                comp.waveform = waveform
                comp.amplitude = amplitude
                comp.frequency = frequency
                comp.dc_offset = dc_offset
                comp.phase_deg = phase_deg
                comp.internal_resistance = r_int

            elif isinstance(comp, LED):
                vf = self._parse_float("forward_voltage", "Forward voltage")
                max_ma = self._parse_float("max_current_ma", "Max safe current")
                max_a = max_ma / 1000.0
                if vf < 0:
                    raise ValueError("Forward voltage cannot be negative.")
                if max_a <= comp.min_current:
                    raise ValueError(
                        f"Max current must exceed {comp.min_current * 1000:g} mA."
                    )
                comp.color = self._menus["color"].get()
                comp.diode_type = f"led_{comp.color}"
                comp.forward_voltage = vf
                comp.max_current = max_a

            elif isinstance(comp, Diode):
                vf = self._parse_float("forward_voltage", "Forward voltage")
                if vf < 0:
                    raise ValueError("Forward voltage cannot be negative.")
                comp.diode_type = self._menus["diode_type"].get()
                comp.forward_voltage = vf

        except ValueError as exc:
            self._error_label.configure(text=str(exc))
            return

        self._error_label.configure(text="")
        self._on_property_changed(comp)
