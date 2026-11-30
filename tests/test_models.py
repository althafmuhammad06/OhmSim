"""Unit tests for Milestone 1: Core Circuit Data Model."""

import unittest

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


class TestComponents(unittest.TestCase):
    """Verify component creation, presets, and input validation."""

    def test_valid_component_creation_and_presets(self) -> None:
        r1 = Resistor(resistance=330, component_id="R1")
        c1 = Capacitor(capacitance=10e-6, component_id="C1")
        l1 = Inductor(inductance=2e-3, component_id="L1")
        v1 = DCVoltageSource(voltage=9.0, source_type="battery", component_id="V1")
        sw1 = Switch(is_closed=False, component_id="SW1")
        d1 = Diode(diode_type="silicon", component_id="D1")
        d2 = Diode(diode_type="germanium", component_id="D2")
        led1 = LED(color="red", component_id="LED1")

        self.assertEqual(r1.resistance, 330.0)
        self.assertEqual(c1.capacitance, 10e-6)
        self.assertEqual(l1.inductance, 2e-3)
        self.assertEqual(v1.voltage, 9.0)
        self.assertFalse(sw1.is_closed)
        self.assertTrue(sw1.toggle())
        self.assertEqual(d1.forward_voltage, 0.7)
        self.assertEqual(d2.forward_voltage, 0.3)
        self.assertEqual(led1.forward_voltage, 2.0)
        self.assertEqual(set(led1.terminals.keys()), {"anode", "cathode"})

    def test_invalid_component_values_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            Resistor(resistance=0)
        with self.assertRaises(ValueError):
            Resistor(resistance=-100)
        with self.assertRaises(ValueError):
            Capacitor(capacitance=-1e-6)
        with self.assertRaises(ValueError):
            Inductor(inductance=0)
        with self.assertRaises(ValueError):
            Diode(diode_type="unknown_material")
        with self.assertRaises(ValueError):
            Diode(forward_voltage=-0.5)
        with self.assertRaises(ValueError):
            LED(color="ultraviolet")
        with self.assertRaises(ValueError):
            LED(min_current=0.05, max_current=0.02)
        with self.assertRaises(ValueError):
            Resistor(resistance=100, rotation=45)


class TestCircuitTopology(unittest.TestCase):
    """Verify node building, series/parallel topologies, and wire removal."""

    def test_series_led_circuit_nodes(self) -> None:
        circuit = Circuit("Series LED Circuit")
        v1 = circuit.add_component(DCVoltageSource(voltage=9.0))
        sw1 = circuit.add_component(Switch(is_closed=True))
        r1 = circuit.add_component(Resistor(resistance=330))
        led1 = circuit.add_component(LED(color="red"))
        gnd = circuit.add_component(Ground())

        circuit.connect(v1.component_id, "pos", sw1.component_id, "a")
        circuit.connect(sw1.component_id, "b", r1.component_id, "a")
        circuit.connect(r1.component_id, "b", led1.component_id, "anode")
        circuit.connect(led1.component_id, "cathode", gnd.component_id, "gnd")
        circuit.connect(v1.component_id, "neg", gnd.component_id, "gnd")

        self.assertTrue(circuit.has_ground())
        self.assertEqual(len(circuit.get_unconnected_terminals()), 0)
        # Expect GND + 3 intermediate nodes (V1-SW1, SW1-R1, R1-LED1).
        self.assertEqual(len(circuit.nodes), 4)
        self.assertEqual(v1.get_terminal("neg").node_id, "GND")
        self.assertEqual(led1.get_terminal("cathode").node_id, "GND")

    def test_parallel_resistors_share_exact_same_nodes(self) -> None:
        circuit = Circuit("Parallel Resistors")
        v1 = circuit.add_component(DCVoltageSource(voltage=5.0))
        r1 = circuit.add_component(Resistor(resistance=100))
        r2 = circuit.add_component(Resistor(resistance=200))
        gnd = circuit.add_component(Ground())

        circuit.connect(v1.component_id, "pos", r1.component_id, "a")
        circuit.connect(r1.component_id, "a", r2.component_id, "a")
        circuit.connect(r1.component_id, "b", gnd.component_id, "gnd")
        circuit.connect(r2.component_id, "b", gnd.component_id, "gnd")
        circuit.connect(v1.component_id, "neg", gnd.component_id, "gnd")

        self.assertEqual(
            r1.get_terminal("a").node_id,
            r2.get_terminal("a").node_id,
        )
        self.assertEqual(r1.get_terminal("b").node_id, "GND")
        self.assertEqual(r2.get_terminal("b").node_id, "GND")

    def test_multiple_ground_symbols_merge_into_single_gnd_node(self) -> None:
        circuit = Circuit("Multiple Grounds")
        v1 = circuit.add_component(DCVoltageSource(voltage=5.0))
        r1 = circuit.add_component(Resistor(resistance=1000))
        gnd1 = circuit.add_component(Ground())
        gnd2 = circuit.add_component(Ground())

        circuit.connect(v1.component_id, "pos", r1.component_id, "a")
        circuit.connect(v1.component_id, "neg", gnd1.component_id, "gnd")
        circuit.connect(r1.component_id, "b", gnd2.component_id, "gnd")

        self.assertEqual(v1.get_terminal("neg").node_id, "GND")
        self.assertEqual(r1.get_terminal("b").node_id, "GND")
        self.assertIn("V1.neg", circuit.nodes["GND"].terminal_labels)
        self.assertIn("R1.b", circuit.nodes["GND"].terminal_labels)

    def test_removing_wire_splits_nodes_and_flags_unconnected(self) -> None:
        circuit = Circuit("Wire Removal")
        r1 = circuit.add_component(Resistor(resistance=100))
        r2 = circuit.add_component(Resistor(resistance=200))
        r3 = circuit.add_component(Resistor(resistance=300))

        circuit.connect(r1.component_id, "a", r2.component_id, "a")
        w2 = circuit.connect(r2.component_id, "a", r3.component_id, "a")
        self.assertEqual(r1.get_terminal("a").node_id, r3.get_terminal("a").node_id)

        circuit.remove_wire(w2.wire_id)
        self.assertIsNotNone(r1.get_terminal("a").node_id)
        self.assertEqual(r1.get_terminal("a").node_id, r2.get_terminal("a").node_id)
        self.assertIsNone(r3.get_terminal("a").node_id)

    def test_invalid_connections_rejected(self) -> None:
        circuit = Circuit("Invalid Connections")
        r1 = circuit.add_component(Resistor(resistance=100))
        r2 = circuit.add_component(Resistor(resistance=100))

        with self.assertRaises(ValueError):
            circuit.connect(r1.component_id, "a", r1.component_id, "a")

        circuit.connect(r1.component_id, "a", r2.component_id, "a")
        with self.assertRaises(ValueError):
            circuit.connect(r2.component_id, "a", r1.component_id, "a")


if __name__ == "__main__":
    unittest.main()
