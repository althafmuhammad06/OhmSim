"""Unit tests for Milestone 2: DC MNA Solver, Diagnostics, and Virtual Multimeter."""

import math
import unittest

from circuit_sim.engine import DCSolver, VirtualMultimeter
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


class TestDCSolverBasicCircuits(unittest.TestCase):
    """Verify Ohm's law, series/parallel dividers, switches, and passives."""

    def setUp(self) -> None:
        self.solver = DCSolver()
        self.meter = VirtualMultimeter()

    def test_voltage_divider_series_resistors(self) -> None:
        # 10 V across R1=200 Ohm and R2=300 Ohm -> I = 20 mA, V_mid = 6.0 V.
        c = Circuit("Voltage Divider")
        c.add_component(DCVoltageSource(10.0))
        c.add_component(Resistor(200.0))
        c.add_component(Resistor(300.0))
        c.add_component(Ground())

        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "b", "R2", "a")
        c.connect("R2", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        res = self.solver.solve(c)
        self.assertTrue(res.converged)
        self.assertAlmostEqual(res.component_readings["R1"].current, 0.02, places=6)
        self.assertAlmostEqual(res.component_readings["R1"].voltage_drop, 4.0, places=6)
        self.assertAlmostEqual(res.component_readings["R2"].voltage_drop, 6.0, places=6)
        self.assertAlmostEqual(res.component_readings["V1"].current, 0.02, places=6)

        mid_node = c.components["R2"].get_terminal("a").node_id or ""
        v_meas = self.meter.measure_voltage(res, mid_node, "GND")
        self.assertTrue(v_meas.valid)
        self.assertAlmostEqual(v_meas.value, 6.0, places=6)

    def test_parallel_resistors_current_division(self) -> None:
        # 12 V across R1=100 Ohm || R2=200 Ohm -> I1=120 mA, I2=60 mA, I_total=180 mA.
        c = Circuit("Parallel Network")
        c.add_component(DCVoltageSource(12.0))
        c.add_component(Resistor(100.0))
        c.add_component(Resistor(200.0))
        c.add_component(Ground())

        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "a", "R2", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("R2", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        res = self.solver.solve(c)
        self.assertTrue(res.converged)
        self.assertAlmostEqual(res.component_readings["R1"].current, 0.12, places=6)
        self.assertAlmostEqual(res.component_readings["R2"].current, 0.06, places=6)
        self.assertAlmostEqual(res.component_readings["V1"].current, 0.18, places=6)

    def test_switch_open_and_closed_behaviour(self) -> None:
        c = Circuit("Switched Resistor")
        c.add_component(DCVoltageSource(5.0))
        sw = c.add_component(Switch(is_closed=False))
        c.add_component(Resistor(500.0))
        c.add_component(Ground())

        c.connect("V1", "pos", "SW1", "a")
        c.connect("SW1", "b", "R1", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        # Open switch -> 0 A, no singular matrix on floating node.
        res_open = self.solver.solve(c)
        self.assertTrue(res_open.converged)
        self.assertAlmostEqual(res_open.component_readings["R1"].current, 0.0, places=6)
        self.assertEqual(res_open.component_readings["SW1"].state, "OPEN")

        # Close switch -> I = 5 / 500 = 10 mA.
        sw.toggle()
        res_closed = self.solver.solve(c)
        self.assertTrue(res_closed.converged)
        self.assertAlmostEqual(
            res_closed.component_readings["R1"].current, 0.01, places=4
        )
        self.assertEqual(res_closed.component_readings["SW1"].state, "CLOSED")

    def test_dc_capacitor_open_and_inductor_short(self) -> None:
        # V1=10V -> L1 (DC short) -> node_mid -> (C1 || R1=1k) -> GND.
        c = Circuit("DC Reactive Steady State")
        c.add_component(DCVoltageSource(10.0))
        c.add_component(Inductor(1e-3))
        c.add_component(Capacitor(10e-6))
        c.add_component(Resistor(1000.0))
        c.add_component(Ground())

        c.connect("V1", "pos", "L1", "a")
        c.connect("L1", "b", "R1", "a")
        c.connect("L1", "b", "C1", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("C1", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        res = self.solver.solve(c)
        self.assertTrue(res.converged)
        self.assertAlmostEqual(res.component_readings["C1"].current, 0.0, places=6)
        self.assertEqual(res.component_readings["C1"].state, "DC_OPEN")
        self.assertAlmostEqual(res.component_readings["R1"].current, 0.01, places=4)
        self.assertAlmostEqual(res.component_readings["L1"].current, 0.01, places=4)
        self.assertEqual(res.component_readings["L1"].state, "DC_SHORT")


class TestDiodesAndLEDs(unittest.TestCase):
    """Verify forward, reverse, lit, and overcurrent semiconductor states."""

    def setUp(self) -> None:
        self.solver = DCSolver()

    def test_forward_biased_led_lit_and_overcurrent(self) -> None:
        # 9 V -> 330 Ohm -> Red LED (Vf=2.0 V, R_on=1 Ohm) -> I = 7 / 331 = 21.15 mA (LIT).
        c = Circuit("LED Circuit")
        c.add_component(DCVoltageSource(9.0))
        r1 = c.add_component(Resistor(330.0))
        c.add_component(LED(color="red"))
        c.add_component(Ground())

        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "b", "LED1", "anode")
        c.connect("LED1", "cathode", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        res = self.solver.solve(c)
        self.assertTrue(res.converged)
        self.assertAlmostEqual(
            res.component_readings["LED1"].current, 7.0 / 331.0, places=5
        )
        self.assertEqual(res.component_readings["LED1"].state, "LIT")

        # Lower resistor to 100 Ohm -> I = 7 / 101 = 69.3 mA (> 25 mA max) -> OVERCURRENT.
        r1.resistance = 100.0
        res_over = self.solver.solve(c)
        self.assertTrue(res_over.converged)
        self.assertEqual(res_over.component_readings["LED1"].state, "OVERCURRENT")
        self.assertTrue(any("Overcurrent" in w for w in res_over.warnings))

    def test_reverse_biased_diode_blocks_current(self) -> None:
        c = Circuit("Reverse Diode")
        c.add_component(DCVoltageSource(5.0))
        c.add_component(Resistor(1000.0))
        c.add_component(Diode(diode_type="silicon"))
        c.add_component(Ground())

        # Reverse bias: cathode toward +5 V, anode toward GND.
        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "b", "D1", "cathode")
        c.connect("D1", "anode", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        res = self.solver.solve(c)
        self.assertTrue(res.converged)
        self.assertAlmostEqual(res.component_readings["D1"].current, 0.0, places=6)
        self.assertEqual(res.component_readings["D1"].state, "REVERSE_BIASED")


class TestDiagnosticsAndOhmmeter(unittest.TestCase):
    """Verify error diagnostics and equivalent resistance measurements."""

    def setUp(self) -> None:
        self.solver = DCSolver()
        self.meter = VirtualMultimeter()

    def test_missing_ground_and_shorted_source_errors(self) -> None:
        c = Circuit("No Ground")
        c.add_component(DCVoltageSource(9.0))
        c.add_component(Resistor(100.0))
        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "b", "V1", "neg")

        res = self.solver.solve(c)
        self.assertFalse(res.converged)
        self.assertTrue(any("Ground" in err for err in res.errors))

        # Add ground but short V1 directly across GND.
        c.add_component(Ground())
        c.connect("V1", "pos", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")
        res_short = self.solver.solve(c)
        self.assertFalse(res_short.converged)
        self.assertTrue(any("Short circuit" in err for err in res_short.errors))

    def test_ohmmeter_series_parallel_and_open_loop(self) -> None:
        # Passive network (no GND needed): R1=100 in series with (R2=200 || R3=200) -> 200 Ohm.
        c = Circuit("Passive Resistance Network")
        r1 = c.add_component(Resistor(100.0))
        r2 = c.add_component(Resistor(200.0))
        r3 = c.add_component(Resistor(200.0))
        sw = c.add_component(Switch(is_closed=True))

        c.connect("R1", "b", "R2", "a")
        c.connect("R2", "a", "R3", "a")
        c.connect("R2", "b", "R3", "b")
        c.connect("R3", "b", "SW1", "a")

        # Add an isolated node on R1.a and SW1.b by connecting dummy probe points via nodes:
        # Note: unwired pins don't get nodes until wired; wire a bridge resistor or probe pair.
        r4 = c.add_component(Resistor(1000.0))
        c.connect("R1", "a", "R4", "a")
        c.connect("SW1", "b", "R4", "b")
        # Now between node_a (R1.a/R4.a) and node_b (SW1.b/R4.b):
        # Upper path = 100 + (200 || 200) = 200 Ohm; lower path = 1000 Ohm.
        # Parallel equivalent = (200 * 1000) / 1200 = 166.6667 Ohm.
        node_a = r1.get_terminal("a").node_id or ""
        node_b = sw.get_terminal("b").node_id or ""

        meas_closed = self.meter.measure_resistance(c, node_a, node_b)
        self.assertTrue(meas_closed.valid)
        self.assertAlmostEqual(meas_closed.value, 200.0 * 1000.0 / 1200.0, places=2)

        # Open switch -> upper path opens -> only R4 = 1000 Ohm remains.
        sw.toggle()
        meas_sw_open = self.meter.measure_resistance(c, node_a, node_b)
        self.assertTrue(meas_sw_open.valid)
        self.assertAlmostEqual(meas_sw_open.value, 1000.0, places=3)

        # Remove R4 and test Open Loop between disconnected nodes.
        c.remove_component(r4.component_id)
        r_probe = c.add_component(Resistor(50.0))
        c.connect("R1", "a", "R5", "a")  # Ensure R1.a has a node.
        c.connect("SW1", "b", "R5", "b")
        c.remove_component(r_probe.component_id)
        # Create two disconnected pairs to test OL directly.
        c2 = Circuit("Open Loop Check")
        c2.add_component(Resistor(100.0))
        c2.add_component(Resistor(100.0))
        c2.add_component(Resistor(100.0))
        c2.add_component(Resistor(100.0))
        c2.connect("R1", "a", "R2", "a")
        c2.connect("R3", "a", "R4", "a")
        n_left = c2.components["R1"].get_terminal("a").node_id or ""
        n_right = c2.components["R3"].get_terminal("a").node_id or ""

        meas_ol = self.meter.measure_resistance(c2, n_left, n_right)
        self.assertTrue(meas_ol.valid)
        self.assertTrue(math.isinf(meas_ol.value))
        self.assertIn("OL", meas_ol.formatted)

    def test_ohmmeter_blocks_live_powered_circuit(self) -> None:
        c = Circuit("Live Circuit")
        c.add_component(DCVoltageSource(9.0))
        r1 = c.add_component(Resistor(1000.0))
        c.add_component(Ground())
        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        node_top = r1.get_terminal("a").node_id or ""
        meas = self.meter.measure_resistance(c, node_top, "GND")
        self.assertFalse(meas.valid)
        self.assertIn("LIVE ERR", meas.formatted)


if __name__ == "__main__":
    unittest.main()
