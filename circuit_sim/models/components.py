"""Electronic component models for the circuit simulator."""

from abc import ABC, abstractmethod
import math

from circuit_sim.models.node import Terminal

VALID_ROTATIONS = {0, 90, 180, 270}


class Component(ABC):
    """Abstract base class for all circuit components.

    Stores identity, terminal definitions, 2D workspace placement metadata,
    and simulation output slots so the GUI and engine share a clean contract.
    """

    prefix: str = "X"
    component_type: str = "Component"

    def __init__(
        self,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        if rotation not in VALID_ROTATIONS:
            raise ValueError(
                f"Rotation must be one of {sorted(VALID_ROTATIONS)}, got {rotation}."
            )

        self.component_id: str = component_id.strip()
        self.name: str = name.strip() or self.component_id
        self.grid_x: int = grid_x
        self.grid_y: int = grid_y
        self.rotation: int = rotation

        # Create the component's connection pins based on subclass definition.
        self.terminals: dict[str, Terminal] = {
            pin_name: Terminal(component_id=self.component_id, name=pin_name)
            for pin_name in self._terminal_names()
        }

        # Simulation outputs (populated later by the simulation engine).
        self.voltage_drop: float = 0.0
        self.current: float = 0.0
        self.state: str = "IDLE"

    @abstractmethod
    def _terminal_names(self) -> tuple[str, ...]:
        """Return the ordered tuple of pin names for this component type."""

    @abstractmethod
    def properties_summary(self) -> str:
        """Return a short, readable description of key electrical values."""

    def set_component_id(self, new_id: str) -> None:
        """Assign or update the component ID and keep all terminal IDs synced."""
        cleaned = new_id.strip()
        if not cleaned:
            raise ValueError("Component ID cannot be empty.")
        self.component_id = cleaned
        if not self.name:
            self.name = cleaned
        for terminal in self.terminals.values():
            terminal.component_id = cleaned

    def get_terminal(self, terminal_name: str) -> Terminal:
        """Look up a terminal by name or raise a clear KeyError."""
        if terminal_name not in self.terminals:
            available = ", ".join(self.terminals.keys())
            raise KeyError(
                f"Component '{self.component_id}' has no terminal '{terminal_name}'. "
                f"Available terminals: {available}"
            )
        return self.terminals[terminal_name]

    def rotate(self, degrees: int = 90) -> None:
        """Rotate component clockwise by a multiple of 90 degrees."""
        if degrees % 90 != 0:
            raise ValueError("Rotation step must be a multiple of 90 degrees.")
        self.rotation = (self.rotation + degrees) % 360

    def reset_simulation_state(self) -> None:
        """Clear computed electrical outputs back to idle defaults."""
        self.voltage_drop = 0.0
        self.current = 0.0
        self.state = "IDLE"

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}(id={self.component_id!r}, "
            f"{self.properties_summary()})"
        )


# ---------------------------------------------------------------------------
# Passive & Load Electronic Components
# ---------------------------------------------------------------------------


class Resistor(Component):
    """Ideal linear resistor obeying Ohm's law (V = I * R)."""

    prefix = "R"
    component_type = "Resistor"

    def __init__(
        self,
        resistance: float = 1000.0,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        if resistance <= 0:
            raise ValueError(f"Resistance must be positive, got {resistance} Ohm.")
        super().__init__(component_id, name, grid_x, grid_y, rotation)
        self.resistance: float = float(resistance)

    def _terminal_names(self) -> tuple[str, ...]:
        return ("a", "b")

    def properties_summary(self) -> str:
        return f"R={self.resistance:g} Ohm"


class Lamp(Resistor):
    """Non-polarized incandescent lamp modeled as a linear filament resistance R = V^2 / P.

    Glows on both DC and AC circuits based on average dissipated real power
    relative to `rated_power`.
    """

    prefix = "LP"
    component_type = "Incandescent Lamp"

    def __init__(
        self,
        rated_voltage: float = 10.0,
        rated_power: float = 1.0,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        if rated_voltage <= 0:
            raise ValueError(
                f"Rated voltage must be positive, got {rated_voltage} V."
            )
        if rated_power <= 0:
            raise ValueError(f"Rated power must be positive, got {rated_power} W.")

        filament_r = (float(rated_voltage) ** 2) / float(rated_power)
        super().__init__(
            resistance=filament_r,
            component_id=component_id,
            name=name,
            grid_x=grid_x,
            grid_y=grid_y,
            rotation=rotation,
        )
        self.rated_voltage: float = float(rated_voltage)
        self.rated_power: float = float(rated_power)
        self.brightness: float = 0.0  # Ratio of actual average power to rated power.

    def update_ratings(self, rated_voltage: float, rated_power: float) -> None:
        """Update voltage/power ratings and recalculate filament resistance R = V^2 / P."""
        if rated_voltage <= 0:
            raise ValueError(
                f"Rated voltage must be positive, got {rated_voltage} V."
            )
        if rated_power <= 0:
            raise ValueError(f"Rated power must be positive, got {rated_power} W.")
        self.rated_voltage = float(rated_voltage)
        self.rated_power = float(rated_power)
        self.resistance = (self.rated_voltage**2) / self.rated_power

    def reset_simulation_state(self) -> None:
        super().reset_simulation_state()
        self.brightness = 0.0

    def properties_summary(self) -> str:
        return (
            f"{self.rated_voltage:g} V, {self.rated_power:g} W "
            f"(R={self.resistance:g} Ohm)"
        )


class Capacitor(Component):
    """Ideal capacitor (open in DC steady-state; Backward Euler in transient)."""

    prefix = "C"
    component_type = "Capacitor"

    def __init__(
        self,
        capacitance: float = 1e-6,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        if capacitance <= 0:
            raise ValueError(f"Capacitance must be positive, got {capacitance} F.")
        super().__init__(component_id, name, grid_x, grid_y, rotation)
        self.capacitance: float = float(capacitance)

    def _terminal_names(self) -> tuple[str, ...]:
        return ("a", "b")

    def properties_summary(self) -> str:
        return f"C={self.capacitance:g} F"


class Inductor(Component):
    """Ideal inductor (short in DC steady-state; Backward Euler in transient)."""

    prefix = "L"
    component_type = "Inductor"

    def __init__(
        self,
        inductance: float = 1e-3,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        if inductance <= 0:
            raise ValueError(f"Inductance must be positive, got {inductance} H.")
        super().__init__(component_id, name, grid_x, grid_y, rotation)
        self.inductance: float = float(inductance)

    def _terminal_names(self) -> tuple[str, ...]:
        return ("a", "b")

    def properties_summary(self) -> str:
        return f"L={self.inductance:g} H"


# ---------------------------------------------------------------------------
# Power Sources & Reference
# ---------------------------------------------------------------------------


class DCVoltageSource(Component):
    """Ideal DC voltage source or battery maintaining a fixed voltage."""

    prefix = "V"
    component_type = "DC Voltage Source"
    VALID_SOURCE_TYPES = {"battery", "dc_supply"}

    def __init__(
        self,
        voltage: float = 9.0,
        source_type: str = "battery",
        internal_resistance: float = 0.0,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        source_key = source_type.lower().strip()
        if source_key not in self.VALID_SOURCE_TYPES:
            raise ValueError(
                f"Unknown source_type '{source_type}'. "
                f"Choose from {sorted(self.VALID_SOURCE_TYPES)}."
            )
        if internal_resistance < 0:
            raise ValueError(
                f"Internal resistance cannot be negative, got {internal_resistance} Ohm."
            )
        super().__init__(component_id, name, grid_x, grid_y, rotation)
        self.voltage: float = float(voltage)
        self.source_type: str = source_key
        self.internal_resistance: float = float(internal_resistance)

    def _terminal_names(self) -> tuple[str, ...]:
        return ("pos", "neg")

    def properties_summary(self) -> str:
        return f"V={self.voltage:g} V ({self.source_type})"


class ACVoltageSource(Component):
    """Periodic AC voltage source supporting sine, square, sawtooth, and triangle waves.

    Stores AC peak `amplitude` (Vp) as the canonical value so switching waveform
    shapes keeps peak voltage stable while recalculating the matching AC RMS value.
    """

    prefix = "VAC"
    component_type = "AC Voltage Source"

    WAVEFORM_CREST_FACTORS: dict[str, float] = {
        "sine": math.sqrt(2.0),
        "square": 1.0,
        "sawtooth": math.sqrt(3.0),
        "triangle": math.sqrt(3.0),
    }

    WAVEFORM_RMS_FORMULAS: dict[str, str] = {
        "sine": "Sine: Vrms = Vp / √2",
        "square": "Square: Vrms = Vp",
        "sawtooth": "Sawtooth: Vrms = Vp / √3",
        "triangle": "Triangle: Vrms = Vp / √3",
    }

    def __init__(
        self,
        amplitude: float = 10.0,
        frequency: float = 50.0,
        waveform: str = "sine",
        dc_offset: float = 0.0,
        phase_deg: float = 0.0,
        internal_resistance: float = 0.0,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        waveform_key = waveform.lower().strip()
        if waveform_key not in self.WAVEFORM_CREST_FACTORS:
            raise ValueError(
                f"Unknown waveform '{waveform}'. "
                f"Choose from {sorted(self.WAVEFORM_CREST_FACTORS)}."
            )
        if amplitude < 0:
            raise ValueError(
                f"AC peak amplitude cannot be negative, got {amplitude} V."
            )
        if frequency <= 0:
            raise ValueError(f"Frequency must be positive, got {frequency} Hz.")
        if internal_resistance < 0:
            raise ValueError(
                f"Internal resistance cannot be negative, got {internal_resistance} Ohm."
            )

        super().__init__(component_id, name, grid_x, grid_y, rotation)
        self.amplitude: float = float(amplitude)
        self.frequency: float = float(frequency)
        self.waveform: str = waveform_key
        self.dc_offset: float = float(dc_offset)
        self.phase_deg: float = float(phase_deg)
        self.internal_resistance: float = float(internal_resistance)

    def _terminal_names(self) -> tuple[str, ...]:
        return ("pos", "neg")

    @classmethod
    def crest_factor_for(cls, waveform: str) -> float:
        """Return V_peak / V_rms for the given waveform name."""
        key = waveform.lower().strip()
        if key not in cls.WAVEFORM_CREST_FACTORS:
            raise ValueError(
                f"Unknown waveform '{waveform}'. "
                f"Choose from {sorted(cls.WAVEFORM_CREST_FACTORS)}."
            )
        return cls.WAVEFORM_CREST_FACTORS[key]

    @property
    def rms_voltage(self) -> float:
        """Return AC RMS voltage (excluding DC offset) for the current waveform."""
        return self.amplitude / self.crest_factor_for(self.waveform)

    @rms_voltage.setter
    def rms_voltage(self, rms_val: float) -> None:
        """Set AC peak amplitude from a desired AC RMS voltage."""
        if rms_val < 0:
            raise ValueError(f"AC RMS voltage cannot be negative, got {rms_val} V.")
        self.amplitude = float(rms_val) * self.crest_factor_for(self.waveform)

    @property
    def total_rms_voltage(self) -> float:
        """Return total RMS voltage including DC offset: sqrt(Vdc^2 + Vac_rms^2)."""
        return math.hypot(self.dc_offset, self.rms_voltage)

    def voltage_at(self, time_s: float) -> float:
        """Evaluate instantaneous output voltage v(t) at time `time_s` (seconds)."""
        cycle = (self.frequency * time_s + self.phase_deg / 360.0) % 1.0

        if self.waveform == "sine":
            ac_val = self.amplitude * math.sin(2.0 * math.pi * cycle)
        elif self.waveform == "square":
            ac_val = self.amplitude if cycle < 0.5 else -self.amplitude
        elif self.waveform == "sawtooth":
            ac_val = self.amplitude * (2.0 * cycle - 1.0)
        else:
            if cycle < 0.25:
                ac_val = self.amplitude * (4.0 * cycle)
            elif cycle < 0.75:
                ac_val = self.amplitude * (2.0 - 4.0 * cycle)
            else:
                ac_val = self.amplitude * (4.0 * cycle - 4.0)

        return self.dc_offset + ac_val

    def properties_summary(self) -> str:
        parts = [
            f"{self.waveform}",
            f"Vp={self.amplitude:g} V ({self.rms_voltage:.2f} Vrms)",
            f"f={self.frequency:g} Hz",
        ]
        if abs(self.dc_offset) > 1e-12:
            parts.append(f"DC={self.dc_offset:g} V")
        if abs(self.phase_deg) > 1e-12:
            parts.append(f"φ={self.phase_deg:g}°")
        return ", ".join(parts)


class Ground(Component):
    """Reference ground node fixed at 0 V."""

    prefix = "GND"
    component_type = "Ground"

    def __init__(
        self,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        super().__init__(component_id, name, grid_x, grid_y, rotation)

    def _terminal_names(self) -> tuple[str, ...]:
        return ("gnd",)

    def properties_summary(self) -> str:
        return "0 V reference"


# ---------------------------------------------------------------------------
# Circuit Control Components
# ---------------------------------------------------------------------------


class Switch(Component):
    """Single-Pole Single-Throw (SPST) switch with open and closed states."""

    prefix = "SW"
    component_type = "Switch"

    def __init__(
        self,
        is_closed: bool = False,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        super().__init__(component_id, name, grid_x, grid_y, rotation)
        self.is_closed: bool = bool(is_closed)

    def _terminal_names(self) -> tuple[str, ...]:
        return ("a", "b")

    def toggle(self) -> bool:
        """Flip switch between open and closed and return the new state."""
        self.is_closed = not self.is_closed
        return self.is_closed

    def properties_summary(self) -> str:
        status = "CLOSED" if self.is_closed else "OPEN"
        return f"state={status}"


# ---------------------------------------------------------------------------
# Semiconductor Components (Educational Piecewise-Linear Models)
# ---------------------------------------------------------------------------


class Diode(Component):
    """Educational piecewise-linear diode model.

    Conducts when forward voltage across (anode -> cathode) reaches forward_voltage,
    with a small internal on_resistance for numerical stability.
    """

    prefix = "D"
    component_type = "Diode"
    DIODE_PRESETS: dict[str, float] = {
        "silicon": 0.7,
        "germanium": 0.3,
        "schottky": 0.25,
        "ideal": 0.0,
    }

    def __init__(
        self,
        diode_type: str = "silicon",
        forward_voltage: float | None = None,
        on_resistance: float = 1.0,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        preset_key = diode_type.lower().strip()
        if forward_voltage is None:
            if preset_key not in self.DIODE_PRESETS:
                raise ValueError(
                    f"Unknown diode_type '{diode_type}'. "
                    f"Choose from {sorted(self.DIODE_PRESETS)} or pass forward_voltage."
                )
            resolved_vf = self.DIODE_PRESETS[preset_key]
        else:
            if forward_voltage < 0:
                raise ValueError(
                    f"Forward voltage cannot be negative, got {forward_voltage} V."
                )
            resolved_vf = float(forward_voltage)

        if on_resistance <= 0:
            raise ValueError(
                f"On-resistance must be positive, got {on_resistance} Ohm."
            )

        super().__init__(component_id, name, grid_x, grid_y, rotation)
        self.diode_type: str = preset_key
        self.forward_voltage: float = resolved_vf
        self.on_resistance: float = float(on_resistance)

    def _terminal_names(self) -> tuple[str, ...]:
        return ("anode", "cathode")

    def properties_summary(self) -> str:
        return f"type={self.diode_type}, Vf={self.forward_voltage:g} V"


class LED(Diode):
    """Light-Emitting Diode extending Diode with color presets and current ratings."""

    prefix = "LED"
    component_type = "LED"
    COLOR_PRESETS: dict[str, float] = {
        "red": 2.0,
        "yellow": 2.1,
        "green": 2.2,
        "blue": 3.2,
        "white": 3.2,
    }

    def __init__(
        self,
        color: str = "red",
        forward_voltage: float | None = None,
        min_current: float = 0.001,
        max_current: float = 0.025,
        on_resistance: float = 1.0,
        component_id: str = "",
        name: str = "",
        grid_x: int = 0,
        grid_y: int = 0,
        rotation: int = 0,
    ) -> None:
        color_key = color.lower().strip()
        if forward_voltage is None:
            if color_key not in self.COLOR_PRESETS:
                raise ValueError(
                    f"Unknown LED color '{color}'. "
                    f"Choose from {sorted(self.COLOR_PRESETS)} or pass forward_voltage."
                )
            resolved_vf = self.COLOR_PRESETS[color_key]
        else:
            resolved_vf = float(forward_voltage)

        if max_current <= 0:
            raise ValueError(f"max_current must be positive, got {max_current} A.")
        if min_current < 0 or min_current >= max_current:
            raise ValueError(
                f"min_current ({min_current} A) must be non-negative and "
                f"less than max_current ({max_current} A)."
            )

        super().__init__(
            diode_type=f"led_{color_key}",
            forward_voltage=resolved_vf,
            on_resistance=on_resistance,
            component_id=component_id,
            name=name,
            grid_x=grid_x,
            grid_y=grid_y,
            rotation=rotation,
        )
        self.color: str = color_key
        self.min_current: float = float(min_current)
        self.max_current: float = float(max_current)

    def properties_summary(self) -> str:
        return (
            f"color={self.color}, Vf={self.forward_voltage:g} V, "
            f"Imax={self.max_current * 1000:g} mA"
        )
