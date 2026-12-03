"""Unit tests for Milestone 6b-1: Backward Euler Transient Solver & AC Multimeter."""

import math
import unittest

import numpy as np

from circuit_sim.engine import TransientSolver, VirtualMultimeter
from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
    Circuit,
    DCVoltageSource,
    Diode,
    Ground,
    Inductor,
    Resistor,
)


class TestTransientPassiveAndAC(unittest.TestCase):
    """Verify Backward Euler RC/RL dynamics and AC RMS multimeter calculations."""

    def setUp(self) -> None:
        self.solver = TransientSolver()
        self.meter = VirtualMultimeter()

    def test_ac_resistive_divider_true_rms_and_live_ohmmeter_block(self) -> None:
        # 10 Vp sine (7.071 Vrms) across R1=1k + R2=1k -> midpoint = 5 Vp (3.536 Vrms).
        c = Circuit("AC Divider")
        c.add_component(ACVoltageSource(amplitude=10.0, frequency=50.0, waveform="sine"))
        c.add_component(Resistor(1000.0))
        c.add_component(Resistor(1000.0))
        c.add_component(Ground())

        c.connect("VAC1", "pos", "R1", "a")
        c.connect("R1", "b", "R2", "a")
        c.connect("R2", "b", "GND1", "gnd")
        c.connect("VAC1", "neg", "GND1", "gnd")

        res = self.solver.solve(c, cycles=3)
        self.assertTrue(res.converged)

        mid_node = c.components["R2"].get_terminal("a").node_id or ""
        v_meas = self.meter.measure_voltage(res, mid_node, "GND")
        self.assertTrue(v_meas.valid)
        self.assertAlmostEqual(v_meas.value, 5.0 / math.sqrt(2.0), places=2)
        self.assertAlmostEqual(v_meas.average_value or 0.0, 0.0, places=2)
        self.assertIn("Vrms", v_meas.formatted)

        # Current through R1: I_rms = 5 mA / sqrt(2) = 3.536 mA.
        i_meas = self.meter.measure_current(res, "R1")
        self.assertTrue(i_meas.valid)
        self.assertAlmostEqual(i_meas.value, 0.005 / math.sqrt(2.0), places=4)

        # Ohmmeter must block live AC source unless Thevenin mode is enabled.
        r_live = self.meter.measure_resistance(c, mid_node, "GND")
        self.assertFalse(r_live.valid)
        self.assertIn("LIVE ERR", r_live.formatted)

        # Thevenin resistance at midpoint = 1k || 1k = 500 Ohm.
        r_th = self.meter.measure_resistance(
            c, mid_node, "GND", allow_powered_thevenin=True
        )
        self.assertTrue(r_th.valid)
        self.assertAlmostEqual(r_th.value, 500.0, places=2)

    def test_rc_step_charging_matches_exponential_time_constant(self) -> None:
        # 10 V DC -> R=1k -> C=10 uF -> tau = 10 ms. At t=tau, Vc = 10*(1 - 1/e) = 6.321 V.
        c = Circuit("RC Charging")
        c.add_component(DCVoltageSource(10.0))
        c.add_component(Resistor(1000.0))
        c.add_component(Capacitor(10e-6))
        c.add_component(Ground())

        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "b", "C1", "a")
        c.connect("C1", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        res = self.solver.solve(c, duration=0.05, num_steps=500)
        self.assertTrue(res.converged)

        cap_node = c.components["C1"].get_terminal("a").node_id or ""
        # Step 100 corresponds to t = 0.01 s = 1*tau.
        v_at_tau = float(res.node_waveforms[cap_node][100])
        v_final = float(res.node_waveforms[cap_node][-1])
        self.assertAlmostEqual(v_at_tau, 10.0 * (1.0 - math.exp(-1.0)), delta=0.05)
        self.assertGreater(v_final, 9.9)

    def test_rl_step_current_matches_time_constant(self) -> None:
        # 10 V DC -> R=100 Ohm -> L=100 mH -> tau = L/R = 1 ms. I_final = 0.1 A.
        c = Circuit("RL Step")
        c.add_component(DCVoltageSource(10.0))
        c.add_component(Resistor(100.0))
        c.add_component(Inductor(0.1))
        c.add_component(Ground())

        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "b", "L1", "a")
        c.connect("L1", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        res = self.solver.solve(c, duration=0.005, num_steps=500)
        self.assertTrue(res.converged)

        i_wave = res.component_current_waveforms["L1"]
        # Step 100 corresponds to t = 1 ms = 1*tau -> I = 0.1*(1 - 1/e) = 0.0632 A.
        self.assertAlmostEqual(float(i_wave[100]), 0.1 * (1.0 - math.exp(-1.0)), delta=0.002)
        self.assertAlmostEqual(float(i_wave[-1]), 0.1, delta=0.002)


class TestTransientRectifiers(unittest.TestCase):
    """Verify Half-Wave and Full-Wave Bridge Rectifiers (unfiltered and C-filtered)."""

    def setUp(self) -> None:
        self.solver = TransientSolver()
        self.meter = VirtualMultimeter()

    def test_half_wave_rectifier_clips_negative_half_cycle(self) -> None:
        c = Circuit("Half-Wave Rectifier")
        c.add_component(ACVoltageSource(amplitude=10.0, frequency=50.0, waveform="sine"))
        c.add_component(Diode("silicon"))
        c.add_component(Resistor(1000.0))
        c.add_component(Ground())

        c.connect("VAC1", "pos", "D1", "anode")
        c.connect("D1", "cathode", "R1", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("VAC1", "neg", "GND1", "gnd")

        res = self.solver.solve(c, cycles=3)
        self.assertTrue(res.converged)

        out_node = c.components["R1"].get_terminal("a").node_id or ""
        out_cycle = res.node_waveforms[out_node][res.steady_start_index :]

        # Peak = (10 - 0.7) * 1000/1001 ≈ 9.29 V; negative half clipped to 0 V.
        self.assertAlmostEqual(float(np.max(out_cycle)), 9.29, delta=0.08)
        self.assertAlmostEqual(float(np.min(out_cycle)), 0.0, places=4)
        self.assertEqual(res.component_readings["D1"].state, "RECTIFYING")

        # DC average across load should be positive (~2.8-2.9 V).
        v_meas = self.meter.measure_voltage(res, out_node, "GND")
        self.assertGreater(v_meas.average_value or 0.0, 2.5)
        self.assertLess(v_meas.average_value or 0.0, 3.1)

    def test_full_wave_bridge_rectifier_unfiltered_and_capacitor_filtered(self) -> None:
        c = Circuit("Full-Wave Bridge Rectifier")
        c.add_component(ACVoltageSource(amplitude=10.0, frequency=50.0, waveform="sine"))
        c.add_component(Diode("silicon"))  # D1: pos -> out
        c.add_component(Diode("silicon"))  # D2: neg -> out
        c.add_component(Diode("silicon"))  # D3: GND -> pos
        c.add_component(Diode("silicon"))  # D4: GND -> neg
        c.add_component(Resistor(1000.0))
        c.add_component(Ground())

        c.connect("VAC1", "pos", "D1", "anode")
        c.connect("VAC1", "neg", "D2", "anode")
        c.connect("D1", "cathode", "R1", "a")
        c.connect("D2", "cathode", "R1", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("GND1", "gnd", "D3", "anode")
        c.connect("D3", "cathode", "VAC1", "pos")
        c.connect("GND1", "gnd", "D4", "anode")
        c.connect("D4", "cathode", "VAC1", "neg")

        # 1. Unfiltered bridge: peak ≈ 10 - 1.4 = 8.6 V, min = 0 V, DC avg ≈ 5.1-5.4 V.
        res_unfiltered = self.solver.solve(c, cycles=3)
        self.assertTrue(res_unfiltered.converged)

        out_node = c.components["R1"].get_terminal("a").node_id or ""
        wave_unfiltered = res_unfiltered.node_waveforms[out_node][
            res_unfiltered.steady_start_index :
        ]
        self.assertAlmostEqual(float(np.max(wave_unfiltered)), 8.58, delta=0.1)
        self.assertAlmostEqual(float(np.min(wave_unfiltered)), 0.0, places=4)
        avg_unfiltered = float(np.mean(wave_unfiltered))
        self.assertGreater(avg_unfiltered, 4.9)

        # 2. Add 100 uF smoothing capacitor across R1 -> ripple drops sharply, DC avg rises!
        c.add_component(Capacitor(100e-6))
        c.connect("C1", "a", "R1", "a")
        c.connect("C1", "b", "GND1", "gnd")

        res_filtered = self.solver.solve(c, cycles=5)
        self.assertTrue(res_filtered.converged)

        wave_filtered = res_filtered.node_waveforms[out_node][
            res_filtered.steady_start_index :
        ]
        min_filtered = float(np.min(wave_filtered))
        max_filtered = float(np.max(wave_filtered))
        avg_filtered = float(np.mean(wave_filtered))

        # Capacitor holds output well above 7 V with < 1.2 V peak-to-peak ripple.
        self.assertGreater(min_filtered, 7.2)
        self.assertLess(max_filtered - min_filtered, 1.2)
        self.assertGreater(avg_filtered, avg_unfiltered + 2.5)


if __name__ == "__main__":
    unittest.main()
