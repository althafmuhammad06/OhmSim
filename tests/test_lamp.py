"""Unit tests for Milestone 6b-2: Incandescent Lamp in DC, AC, JSON, and Undo/Redo."""

import unittest

from circuit_sim.engine import DCSolver, TransientSolver, VirtualMultimeter
from circuit_sim.io import HistoryManager, circuit_from_dict, circuit_to_dict
from circuit_sim.models import (
    ACVoltageSource,
    Circuit,
    DCVoltageSource,
    Ground,
    Lamp,
    Switch,
)


class TestIncandescentLamp(unittest.TestCase):
    """Verify filament resistance, DC/AC brightness states, and persistence."""

    def test_filament_resistance_and_validation(self) -> None:
        lp = Lamp(rated_voltage=12.0, rated_power=6.0)
        self.assertAlmostEqual(lp.resistance, 24.0, places=6)

        lp.update_ratings(10.0, 2.0)
        self.assertAlmostEqual(lp.resistance, 50.0, places=6)

        with self.assertRaises(ValueError):
            Lamp(rated_voltage=0.0, rated_power=1.0)
        with self.assertRaises(ValueError):
            Lamp(rated_voltage=10.0, rated_power=-1.0)

    def test_dc_brightness_states_off_dim_lit_overload(self) -> None:
        # 10 V, 1 W lamp -> R = 100 Ohm.
        c = Circuit("DC Lamp States")
        v1 = c.add_component(DCVoltageSource(0.0))
        lp = c.add_component(Lamp(rated_voltage=10.0, rated_power=1.0))
        c.add_component(Ground())
        c.connect("V1", "pos", "LP1", "a")
        c.connect("LP1", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        solver = DCSolver()

        # 0 V -> 0 W -> OFF.
        res_off = solver.solve(c)
        self.assertEqual(res_off.component_readings["LP1"].state, "OFF")

        # 4 V -> 0.16 W (16% rated) -> DIM.
        v1.voltage = 4.0
        res_dim = solver.solve(c)
        self.assertEqual(res_dim.component_readings["LP1"].state, "DIM")

        # 10 V -> 1.0 W (100% rated) -> LIT.
        v1.voltage = 10.0
        res_lit = solver.solve(c)
        self.assertEqual(res_lit.component_readings["LP1"].state, "LIT")
        self.assertAlmostEqual(lp.brightness, 1.0, places=5)

        # 15 V -> 2.25 W (225% rated) -> OVERLOAD + warning.
        v1.voltage = 15.0
        res_over = solver.solve(c)
        self.assertEqual(res_over.component_readings["LP1"].state, "OVERLOAD")
        self.assertTrue(any("Overload" in w for w in res_over.warnings))

    def test_ac_glowing_lamp_power_and_ohmmeter(self) -> None:
        # 10 Vp sine (7.071 Vrms) through closed switch into 10 V / 1 W lamp (100 Ohm) -> P_avg = 0.5 W -> LIT.
        c = Circuit("AC Lamp")
        vac = c.add_component(
            ACVoltageSource(amplitude=10.0, frequency=50.0, waveform="sine")
        )
        sw = c.add_component(Switch(is_closed=True))
        c.add_component(Lamp(rated_voltage=10.0, rated_power=1.0))
        c.add_component(Ground())

        c.connect("VAC1", "pos", "SW1", "a")
        c.connect("SW1", "b", "LP1", "a")
        c.connect("LP1", "b", "GND1", "gnd")
        c.connect("VAC1", "neg", "GND1", "gnd")

        res = TransientSolver().solve(c, cycles=3)
        self.assertTrue(res.converged)
        reading = res.component_readings["LP1"]
        self.assertEqual(reading.state, "LIT")
        self.assertAlmostEqual(reading.power, 0.5, delta=0.02)

        # Open switch and turn off AC source so the lamp is isolated for ohmmeter measurement.
        sw.toggle()
        vac.amplitude = 0.0
        node_top = c.components["LP1"].get_terminal("a").node_id or ""
        r_meas = VirtualMultimeter().measure_resistance(c, node_top, "GND")
        self.assertTrue(r_meas.valid)
        self.assertAlmostEqual(r_meas.value, 100.0, places=2)

    def test_lamp_json_round_trip_and_undo_redo_preserve_lamp_type(self) -> None:
        c = Circuit("Lamp Save")
        lp = c.add_component(Lamp(rated_voltage=12.0, rated_power=3.0, grid_x=6, grid_y=6))
        history = HistoryManager(c)

        lp.update_ratings(24.0, 12.0)
        history.push(c, "Edit LP1")

        # JSON reload must restore a Lamp instance, NOT a plain Resistor.
        reloaded = circuit_from_dict(circuit_to_dict(c))
        loaded_lp = reloaded.components["LP1"]
        self.assertIsInstance(loaded_lp, Lamp)
        self.assertEqual(loaded_lp.rated_voltage, 24.0)
        self.assertEqual(loaded_lp.rated_power, 12.0)
        self.assertAlmostEqual(loaded_lp.resistance, 48.0, places=6)

        # Undo restores previous 12 V / 3 W rating.
        undone = history.undo()
        assert undone is not None
        restored, _ = undone
        self.assertIsInstance(restored.components["LP1"], Lamp)
        self.assertEqual(restored.components["LP1"].rated_voltage, 12.0)
        self.assertEqual(restored.components["LP1"].rated_power, 3.0)


if __name__ == "__main__":
    unittest.main()
