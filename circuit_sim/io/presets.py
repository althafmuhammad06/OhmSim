"""Built-in educational starter circuits for live classroom demonstrations."""

from collections.abc import Callable

from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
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


def build_half_wave_rectifier_demo() -> Circuit:
    """10 Vp 50 Hz Half-Wave Rectifier with double-clickable 100 uF capacitor filter (SW1)."""
    c = Circuit("Half-Wave Rectifier (AC)")
    c.add_component(
        ACVoltageSource(10.0, 50.0, "sine", grid_x=4, grid_y=9, rotation=90)
    )
    c.add_component(Diode("silicon", grid_x=9, grid_y=5, rotation=0))
    c.add_component(Resistor(1000.0, grid_x=14, grid_y=9, rotation=90))
    c.add_component(Switch(is_closed=False, grid_x=18, grid_y=5, rotation=0))
    c.add_component(Capacitor(100e-6, grid_x=22, grid_y=9, rotation=90))
    c.add_component(Ground(grid_x=14, grid_y=14, rotation=0))

    c.connect("VAC1", "pos", "D1", "anode", color="#ef4444")
    c.connect("D1", "cathode", "R1", "a", color="#f97316")
    c.connect("D1", "cathode", "SW1", "a", color="#38bdf8")
    c.connect("SW1", "b", "C1", "a", color="#38bdf8")
    c.connect("R1", "b", "GND1", "gnd", color="#22c55e")
    c.connect("C1", "b", "GND1", "gnd", color="#22c55e")
    c.connect("VAC1", "neg", "GND1", "gnd", color="#22c55e")
    return c


def build_bridge_rectifier_demo() -> Circuit:
    """10 Vp 50 Hz Full-Wave Bridge Rectifier with switchable 100 uF filter (SW1)."""
    c = Circuit("Full-Wave Bridge Rectifier (AC)")
    c.add_component(
        ACVoltageSource(10.0, 50.0, "sine", grid_x=4, grid_y=9, rotation=90)
    )
    c.add_component(Diode("silicon", grid_x=10, grid_y=4, rotation=0))   # D1: pos -> out
    c.add_component(Diode("silicon", grid_x=10, grid_y=8, rotation=0))   # D2: neg -> out
    c.add_component(Diode("silicon", grid_x=10, grid_y=12, rotation=180))  # D3: GND -> pos
    c.add_component(Diode("silicon", grid_x=10, grid_y=16, rotation=180))  # D4: GND -> neg
    c.add_component(Resistor(1000.0, grid_x=17, grid_y=9, rotation=90))
    c.add_component(Switch(is_closed=False, grid_x=21, grid_y=5, rotation=0))
    c.add_component(Capacitor(100e-6, grid_x=25, grid_y=9, rotation=90))
    c.add_component(Ground(grid_x=17, grid_y=16, rotation=0))

    c.connect("VAC1", "pos", "D1", "anode", color="#ef4444", waypoints=[(4, 4)])
    c.connect("VAC1", "pos", "D3", "cathode", color="#ef4444", waypoints=[(6, 7), (6, 12)])
    c.connect("VAC1", "neg", "D2", "anode", color="#38bdf8", waypoints=[(7, 11), (7, 8)])
    c.connect("VAC1", "neg", "D4", "cathode", color="#38bdf8", waypoints=[(4, 16)])
    c.connect("D1", "cathode", "R1", "a", color="#facc15", waypoints=[(17, 4)])
    c.connect("D2", "cathode", "R1", "a", color="#facc15", waypoints=[(14, 8), (14, 7)])
    c.connect("R1", "a", "SW1", "a", color="#f97316", waypoints=[(17, 5)])
    c.connect("SW1", "b", "C1", "a", color="#f97316", waypoints=[(25, 5)])
    c.connect("R1", "b", "GND1", "gnd", color="#22c55e")
    c.connect("C1", "b", "GND1", "gnd", color="#22c55e", waypoints=[(25, 15)])
    c.connect("D3", "anode", "GND1", "gnd", color="#22c55e", waypoints=[(14, 12), (14, 15)])
    c.connect("D4", "anode", "GND1", "gnd", color="#22c55e", waypoints=[(14, 16), (14, 15)])
    return c


def build_rc_lowpass_demo() -> Circuit:
    """10 Vp 160 Hz RC Low-Pass Filter (R=1 kOhm, C=1 uF, fc ≈ 159 Hz, -3 dB / -45 deg)."""
    c = Circuit("RC Low-Pass Filter (AC)")
    c.add_component(
        ACVoltageSource(10.0, 160.0, "sine", grid_x=4, grid_y=9, rotation=90)
    )
    c.add_component(Resistor(1000.0, grid_x=10, grid_y=5, rotation=0))
    c.add_component(Capacitor(1e-6, grid_x=16, grid_y=9, rotation=90))
    c.add_component(Ground(grid_x=10, grid_y=14, rotation=0))

    c.connect("VAC1", "pos", "R1", "a", color="#ef4444")
    c.connect("R1", "b", "C1", "a", color="#22d3ee")
    c.connect("C1", "b", "GND1", "gnd", color="#22c55e")
    c.connect("VAC1", "neg", "GND1", "gnd", color="#22c55e")
    return c


DEMO_PRESETS: dict[str, Callable[[], Circuit]] = {
    "Switched Red LED (9 V)": build_switched_led_demo,
    "Series Voltage Divider (10 V)": build_voltage_divider_demo,
    "Parallel Current Divider (12 V)": build_parallel_divider_demo,
    "Diode Forward vs. Reverse Bias": build_diode_bias_demo,
    "Half-Wave Rectifier (AC)": build_half_wave_rectifier_demo,
    "Full-Wave Bridge Rectifier (AC)": build_bridge_rectifier_demo,
    "RC Low-Pass Filter (AC)": build_rc_lowpass_demo,
}

# Recommended (CH1_pin, CH2_pin) pairs for automatically probing AC demos on the Scope.
_DEMO_SCOPE_PINS: dict[str, tuple[tuple[str, str], tuple[str, str]]] = {
    "Half-Wave Rectifier (AC)": (("VAC1", "pos"), ("R1", "a")),
    "Full-Wave Bridge Rectifier (AC)": (("VAC1", "pos"), ("R1", "a")),
    "RC Low-Pass Filter (AC)": (("VAC1", "pos"), ("C1", "a")),
}


def get_demo_circuit(preset_name: str) -> Circuit:
    """Instantiate and return a fresh copy of the requested educational demo circuit."""
    if preset_name not in DEMO_PRESETS:
        available = ", ".join(DEMO_PRESETS.keys())
        raise KeyError(f"Unknown demo preset '{preset_name}'. Available: {available}")
    return DEMO_PRESETS[preset_name]()


def get_demo_scope_nodes(
    preset_name: str, circuit: Circuit
) -> tuple[str | None, str | None] | None:
    """Return recommended (ch1_node, ch2_node) for AC demo presets, or None for DC demos."""
    pin_pair = _DEMO_SCOPE_PINS.get(preset_name)
    if pin_pair is None:
        return None
    (c1, t1), (c2, t2) = pin_pair
    n1 = circuit.get_terminal(c1, t1).node_id
    n2 = circuit.get_terminal(c2, t2).node_id
    return (n1, n2)
