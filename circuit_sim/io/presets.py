"""Built-in educational starter circuits for live classroom demonstrations."""

from collections.abc import Callable

from circuit_sim.models import (
    Circuit,
    DCVoltageSource,
    Diode,
    Ground,
    LED,
    Resistor,
    Switch,
)


def build_switched_led_demo() -> Circuit:
    """9 V battery driving a current-limited Red LED through an SPST switch."""
    c = Circuit("Switched Red LED (9 V)")
    c.add_component(DCVoltageSource(9.0, grid_x=4, grid_y=9, rotation=90))
    c.add_component(Switch(is_closed=True, grid_x=9, grid_y=5, rotation=0))
    c.add_component(Resistor(330.0, grid_x=15, grid_y=5, rotation=0))
    c.add_component(LED(color="red", grid_x=19, grid_y=9, rotation=90))
    c.add_component(Ground(grid_x=11, grid_y=15, rotation=0))

    c.connect("V1", "pos", "SW1", "a")
    c.connect("SW1", "b", "R1", "a")
    c.connect("R1", "b", "LED1", "anode")
    c.connect("LED1", "cathode", "GND1", "gnd")
    c.connect("V1", "neg", "GND1", "gnd")
    return c


def build_voltage_divider_demo() -> Circuit:
    """10 V source across 2 kOhm and 3 kOhm series resistors (6.0 V midpoint)."""
    c = Circuit("Series Voltage Divider (10 V)")
    c.add_component(DCVoltageSource(10.0, grid_x=4, grid_y=9, rotation=90))
    c.add_component(Resistor(2000.0, grid_x=11, grid_y=5, rotation=0))
    c.add_component(Resistor(3000.0, grid_x=16, grid_y=9, rotation=90))
    c.add_component(Ground(grid_x=10, grid_y=15, rotation=0))

    c.connect("V1", "pos", "R1", "a")
    c.connect("R1", "b", "R2", "a")
    c.connect("R2", "b", "GND1", "gnd")
    c.connect("V1", "neg", "GND1", "gnd")
    return c


def build_parallel_divider_demo() -> Circuit:
    """12 V source across 100 Ohm || 200 Ohm showing current division (120 mA / 60 mA)."""
    c = Circuit("Parallel Current Divider (12 V)")
    c.add_component(DCVoltageSource(12.0, grid_x=4, grid_y=9, rotation=90))
    c.add_component(Resistor(100.0, grid_x=11, grid_y=9, rotation=90))
    c.add_component(Resistor(200.0, grid_x=17, grid_y=9, rotation=90))
    c.add_component(Ground(grid_x=11, grid_y=15, rotation=0))

    c.connect("V1", "pos", "R1", "a")
    c.connect("R1", "a", "R2", "a")
    c.connect("R1", "b", "GND1", "gnd")
    c.connect("R2", "b", "GND1", "gnd")
    c.connect("V1", "neg", "GND1", "gnd")
    return c


def build_diode_bias_demo() -> Circuit:
    """Side-by-side forward-biased (conducting) vs. reverse-biased (blocking) silicon diodes."""
    c = Circuit("Diode Forward vs. Reverse Bias")
    c.add_component(DCVoltageSource(5.0, grid_x=4, grid_y=10, rotation=90))
    c.add_component(Resistor(430.0, grid_x=11, grid_y=6, rotation=90))
    c.add_component(Diode("silicon", grid_x=11, grid_y=12, rotation=90))
    c.add_component(Resistor(430.0, grid_x=18, grid_y=6, rotation=90))
    c.add_component(Diode("silicon", grid_x=18, grid_y=12, rotation=270))
    c.add_component(Ground(grid_x=11, grid_y=18, rotation=0))

    c.connect("V1", "pos", "R1", "a")
    c.connect("R1", "a", "R2", "a")
    c.connect("R1", "b", "D1", "anode")
    c.connect("D1", "cathode", "GND1", "gnd")
    c.connect("R2", "b", "D2", "cathode")
    c.connect("D2", "anode", "GND1", "gnd")
    c.connect("V1", "neg", "GND1", "gnd")
    return c


DEMO_PRESETS: dict[str, Callable[[], Circuit]] = {
    "Switched Red LED (9 V)": build_switched_led_demo,
    "Series Voltage Divider (10 V)": build_voltage_divider_demo,
    "Parallel Current Divider (12 V)": build_parallel_divider_demo,
    "Diode Forward vs. Reverse Bias": build_diode_bias_demo,
}


def get_demo_circuit(preset_name: str) -> Circuit:
    """Instantiate and return a fresh copy of the requested educational demo circuit."""
    if preset_name not in DEMO_PRESETS:
        available = ", ".join(DEMO_PRESETS.keys())
        raise KeyError(f"Unknown demo preset '{preset_name}'. Available: {available}")
    return DEMO_PRESETS[preset_name]()
