"""Unit tests for Milestone 6c: Oscilloscope math helpers and AC starter demos."""

import math
import unittest

import numpy as np

from circuit_sim.engine import DCSolver, TransientSolver
from circuit_sim.gui.oscilloscope import (
    choose_auto_scales,
    compute_channel_stats,
    extract_channel_waveform,
    find_trigger_start_time,
)
from circuit_sim.io import get_demo_circuit, get_demo_scope_nodes
from circuit_sim.models import Circuit, DCVoltageSource, Ground, Resistor, Switch


class TestOscilloscopeMathHelpers(unittest.TestCase):
    """Verify trigger locking, auto-scaling, channel metrics, and DC fallback."""

    def test_rising_edge_trigger_locks_on_zero_crossing(self) -> None:
        # 50 Hz sine wave over 5 cycles (0 to 100 ms).
        times = np.linspace(0.0, 0.1, 1001)
        wave = 10.0 * np.sin(2.0 * np.pi * 50.0 * times)

        # Window = 40 ms -> max_start = 60 ms -> latest rising crossing <= 60 ms is 40 ms or 60 ms.
        t0 = find_trigger_start_time(times, wave, window_duration=0.04, auto_trigger=True)
        v_at_t0 = float(np.interp(t0, times, wave))
        v_after = float(np.interp(t0 + 0.001, times, wave))
        self.assertAlmostEqual(v_at_t0, 0.0, delta=0.1)
        self.assertGreater(v_after, v_at_t0)

        # Manual t=0 mode always returns 0.0.
        self.assertEqual(
            find_trigger_start_time(times, wave, window_duration=0.04, auto_trigger=False),
            0.0,
        )

    def test_auto_scale_and_channel_stats(self) -> None:
        times = np.linspace(0.0, 0.1, 1001)
        wave = 10.0 * np.sin(2.0 * np.pi * 50.0 * times)

        t_label, v_label = choose_auto_scales(times, [wave])
        self.assertEqual(t_label, "5 ms")  # 50 ms window = 2.5 cycles across 10 div.
        self.assertEqual(v_label, "5 V")   # +/-20 V screen cleanly fits 10 V peak.

        stats = compute_channel_stats(wave, steady_start_index=800)
        self.assertAlmostEqual(stats.v_pp, 20.0, delta=0.1)
        self.assertAlmostEqual(stats.v_rms, 10.0 / math.sqrt(2.0), delta=0.1)
        self.assertAlmostEqual(stats.v_avg, 0.0, delta=0.1)

    def test_dc_fallback_waveform_extraction(self) -> None:
        c = Circuit("DC Scope Fallback")
        c.add_component(DCVoltageSource(6.0))
        c.add_component(Resistor(1000.0))
        c.add_component(Ground())
        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")

        res = DCSolver().solve(c)
        node_top = c.components["R1"].get_terminal("a").node_id
        extracted = extract_channel_waveform(res, node_top)
        assert extracted is not None
        t_arr, v_arr, _ = extracted
        self.assertEqual(len(t_arr), 2)
        self.assertAlmostEqual(float(v_arr[0]), 6.0, places=5)
        self.assertAlmostEqual(float(v_arr[1]), 6.0, places=5)


class TestACEducationalDemos(unittest.TestCase):
    """Verify Half-Wave, Bridge Rectifier (with/without filter), and RC Low-Pass presets."""

    def setUp(self) -> None:
        self.solver = TransientSolver()

    def test_half_wave_rectifier_demo_unfiltered_and_filtered(self) -> None:
        name = "Half-Wave Rectifier (AC)"
        c = get_demo_circuit(name)
        ch1, ch2 = get_demo_scope_nodes(name, c) or (None, None)
        self.assertIsNotNone(ch1)
        self.assertIsNotNone(ch2)

        # Unfiltered (SW1 open by default).
        res_open = self.solver.solve(c, cycles=4)
        self.assertTrue(res_open.converged)
        assert ch2 is not None
        stats_open = compute_channel_stats(
            res_open.node_waveforms[ch2], res_open.steady_start_index
        )
        self.assertAlmostEqual(stats_open.v_min, 0.0, places=3)
        self.assertGreater(stats_open.v_max, 9.0)

        # Close SW1 to engage the 100 uF smoothing capacitor.
        sw = c.components["SW1"]
        assert isinstance(sw, Switch)
        sw.toggle()
        res_closed = self.solver.solve(c, cycles=5)
        self.assertTrue(res_closed.converged)
        stats_closed = compute_channel_stats(
            res_closed.node_waveforms[ch2], res_closed.steady_start_index
        )
        self.assertGreater(stats_closed.v_min, 7.0)
        self.assertLess(stats_closed.v_pp, 2.2)

    def test_full_wave_bridge_rectifier_demo_unfiltered_and_filtered(self) -> None:
        name = "Full-Wave Bridge Rectifier (AC)"
        c = get_demo_circuit(name)
        ch1, ch2 = get_demo_scope_nodes(name, c) or (None, None)
        assert ch1 is not None and ch2 is not None

        res_open = self.solver.solve(c, cycles=4)
        self.assertTrue(res_open.converged)
        stats_open = compute_channel_stats(
            res_open.node_waveforms[ch2], res_open.steady_start_index
        )
        self.assertAlmostEqual(stats_open.v_min, 0.0, places=3)
        self.assertGreater(stats_open.v_avg, 4.8)

        sw = c.components["SW1"]
        assert isinstance(sw, Switch)
        sw.toggle()
        res_closed = self.solver.solve(c, cycles=5)
        self.assertTrue(res_closed.converged)
        stats_closed = compute_channel_stats(
            res_closed.node_waveforms[ch2], res_closed.steady_start_index
        )
        self.assertGreater(stats_closed.v_avg, 7.8)
        self.assertLess(stats_closed.v_pp, 1.2)

    def test_rc_lowpass_filter_demo_cutoff_attenuation(self) -> None:
        # R=1k, C=1uF -> fc = 159.15 Hz. At 160 Hz, |H(jw)| ≈ 1/sqrt(2) ≈ 0.705.
        name = "RC Low-Pass Filter (AC)"
        c = get_demo_circuit(name)
        ch1, ch2 = get_demo_scope_nodes(name, c) or (None, None)
        assert ch1 is not None and ch2 is not None

        res = self.solver.solve(c, cycles=6)
        self.assertTrue(res.converged)
        in_stats = compute_channel_stats(
            res.node_waveforms[ch1], res.steady_start_index
        )
        out_stats = compute_channel_stats(
            res.node_waveforms[ch2], res.steady_start_index
        )
        gain = out_stats.v_rms / in_stats.v_rms
        self.assertAlmostEqual(gain, 1.0 / math.sqrt(2.0), delta=0.04)


if __name__ == "__main__":
    unittest.main()
