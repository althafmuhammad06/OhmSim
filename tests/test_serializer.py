"""Unit tests for Milestone 5: JSON Save/Load and Educational Demo Presets."""

from pathlib import Path
import tempfile
import unittest

from circuit_sim.engine import DCSolver
from circuit_sim.io import (
    DEMO_PRESETS,
    circuit_from_dict,
    get_demo_circuit,
    load_circuit,
    save_circuit,
)
from circuit_sim.models import (
    Capacitor,
    Circuit,
    DCVoltageSource,
    Diode,
    Ground,
    Inductor,
    LED,
    Resistor,
    Switch,
)


class TestCircuitSerializer(unittest.TestCase):
    """Verify full JSON round-trip persistence and error handling."""

    def test_round_trip_all_component_types_and_simulation_equivalence(self) -> None:
        original = Circuit("All Components Test")
        original.add_component(
            DCVoltageSource(
                voltage=12.0,
                source_type="dc_supply",
                internal_resistance=0.5,
                grid_x=3,
                grid_y=8,
                rotation=90,
            )
        )
        original.add_component(Switch(is_closed=True, grid_x=7, grid_y=4, rotation=0))
        original.add_component(Resistor(470.0, grid_x=12, grid_y=4, rotation=0))
        original.add_component(Inductor(2.2e-3, grid_x=17, grid_y=4, rotation=0))
        original.add_component(Capacitor(10e-6, grid_x=17, grid_y=10, rotation=90))
        original.add_component(Diode("schottky", grid_x=21, grid_y=7, rotation=90))
        original.add_component(
            LED(color="green", max_current=0.03, grid_x=21, grid_y=13, rotation=90)
        )
        original.add_component(Ground(grid_x=12, grid_y=16, rotation=0))

        original.connect("V1", "pos", "SW1", "a")
        original.connect("SW1", "b", "R1", "a")
        original.connect("R1", "b", "L1", "a")
        original.connect("L1", "b", "C1", "a")
        original.connect("L1", "b", "D1", "anode")
        original.connect("D1", "cathode", "LED1", "anode")
        original.connect("LED1", "cathode", "GND1", "gnd")
        original.connect("C1", "b", "GND1", "gnd")
        original.connect("V1", "neg", "GND1", "gnd")

        solver = DCSolver()
        res_before = solver.solve(original)
        self.assertTrue(res_before.converged)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "test_circuit.json"
            save_circuit(original, path)
            reloaded = load_circuit(path)

        self.assertEqual(reloaded.name, original.name)
        self.assertEqual(set(reloaded.components.keys()), set(original.components.keys()))
        self.assertEqual(len(reloaded.wires), len(original.wires))
        self.assertIsInstance(reloaded.components["LED1"], LED)
        self.assertEqual(reloaded.components["LED1"].color, "green")
        self.assertEqual(reloaded.components["D1"].diode_type, "schottky")
        self.assertEqual(reloaded.components["V1"].internal_resistance, 0.5)
        self.assertEqual(reloaded.components["V1"].rotation, 90)

        res_after = solver.solve(reloaded)
        self.assertTrue(res_after.converged)
        self.assertAlmostEqual(
            res_before.component_readings["LED1"].current,
            res_after.component_readings["LED1"].current,
            places=6,
        )

    def test_invalid_json_and_wrong_schema_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            circuit_from_dict({"schema_version": 99, "components": [], "wires": []})

        with tempfile.TemporaryDirectory() as tmpdir:
            bad_file = Path(tmpdir) / "corrupt.json"
            bad_file.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_circuit(bad_file)


class TestEducationalPresets(unittest.TestCase):
    """Verify every built-in demo circuit builds and solves cleanly."""

    def test_all_demo_presets_converge_without_errors(self) -> None:
        solver = DCSolver()

        for preset_name in DEMO_PRESETS:
            with self.subTest(preset=preset_name):
                circuit = get_demo_circuit(preset_name)
                result = solver.solve(circuit)
                self.assertTrue(result.converged, f"{preset_name} failed: {result.errors}")
                self.assertEqual(len(result.errors), 0)

        # Spot-check key ECE educational results on specific presets.
        led_res = solver.solve(get_demo_circuit("Switched Red LED (9 V)"))
        self.assertEqual(led_res.component_readings["LED1"].state, "LIT")

        div_res = solver.solve(get_demo_circuit("Series Voltage Divider (10 V)"))
        self.assertAlmostEqual(div_res.component_readings["R2"].voltage_drop, 6.0, places=5)

        diode_res = solver.solve(get_demo_circuit("Diode Forward vs. Reverse Bias"))
        self.assertEqual(diode_res.component_readings["D1"].state, "FORWARD_BIASED")
        self.assertEqual(diode_res.component_readings["D2"].state, "REVERSE_BIASED")
        self.assertAlmostEqual(diode_res.component_readings["D2"].current, 0.0, places=6)


if __name__ == "__main__":
    unittest.main()
