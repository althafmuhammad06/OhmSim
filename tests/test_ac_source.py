"""Unit tests for Milestone 6a: ACVoltageSource, waveforms, RMS math, and Schema v2."""

import math
from pathlib import Path
import tempfile
import unittest

import numpy as np

from circuit_sim.engine import DCSolver
from circuit_sim.io import (
    HistoryManager,
    SCHEMA_VERSION,
    circuit_from_dict,
    circuit_to_dict,
    load_circuit,
    save_circuit,
)
from circuit_sim.models import ACVoltageSource, Circuit, Ground, Resistor


class TestACVoltageSourceModel(unittest.TestCase):
    """Verify AC source validation, Peak <-> RMS math, and waveform evaluation."""

    def test_peak_rms_conversions_across_all_waveforms(self) -> None:
        sine = ACVoltageSource(amplitude=10.0, frequency=50.0, waveform="sine")
        self.assertAlmostEqual(sine.rms_voltage, 10.0 / math.sqrt(2.0), places=6)

        square = ACVoltageSource(amplitude=10.0, frequency=50.0, waveform="square")
        self.assertAlmostEqual(square.rms_voltage, 10.0, places=6)

        saw = ACVoltageSource(amplitude=10.0, frequency=50.0, waveform="sawtooth")
        self.assertAlmostEqual(saw.rms_voltage, 10.0 / math.sqrt(3.0), places=6)

        tri = ACVoltageSource(amplitude=10.0, frequency=50.0, waveform="triangle")
        self.assertAlmostEqual(tri.rms_voltage, 10.0 / math.sqrt(3.0), places=6)

        # Updating RMS updates peak amplitude accurately.
        sine.rms_voltage = 230.0
        self.assertAlmostEqual(sine.amplitude, 230.0 * math.sqrt(2.0), places=5)

    def test_numerical_rms_matches_analytical_formulas(self) -> None:
        # Verify by integrating 4,000 samples over one exact period.
        freq = 100.0
        times = np.linspace(0.0, 1.0 / freq, 4000, endpoint=False)

        for wf in ("sine", "square", "sawtooth", "triangle"):
            with self.subTest(waveform=wf):
                src = ACVoltageSource(
                    amplitude=12.0, frequency=freq, waveform=wf, dc_offset=3.0
                )
                samples = np.array([src.voltage_at(float(t)) for t in times])
                numerical_total_rms = float(np.sqrt(np.mean(samples**2)))
                numerical_avg = float(np.mean(samples))

                self.assertAlmostEqual(numerical_avg, 3.0, places=2)
                self.assertAlmostEqual(
                    numerical_total_rms, src.total_rms_voltage, places=2
                )

    def test_waveform_key_points_phase_and_offset(self) -> None:
        # 1 Hz -> period = 1.0 s.
        tri = ACVoltageSource(amplitude=4.0, frequency=1.0, waveform="triangle")
        self.assertAlmostEqual(tri.voltage_at(0.0), 0.0, places=6)
        self.assertAlmostEqual(tri.voltage_at(0.25), 4.0, places=6)
        self.assertAlmostEqual(tri.voltage_at(0.5), 0.0, places=6)
        self.assertAlmostEqual(tri.voltage_at(0.75), -4.0, places=6)

        # 90-degree phase shift turns sine into cosine.
        shifted = ACVoltageSource(
            amplitude=5.0, frequency=1.0, waveform="sine", phase_deg=90.0, dc_offset=1.0
        )
        self.assertAlmostEqual(shifted.voltage_at(0.0), 6.0, places=6)
        self.assertAlmostEqual(shifted.voltage_at(0.25), 1.0, places=6)

    def test_invalid_parameters_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            ACVoltageSource(amplitude=-5.0)
        with self.assertRaises(ValueError):
            ACVoltageSource(frequency=0.0)
        with self.assertRaises(ValueError):
            ACVoltageSource(frequency=-60.0)
        with self.assertRaises(ValueError):
            ACVoltageSource(waveform="pulse_invalid")
        with self.assertRaises(ValueError):
            ACVoltageSource(internal_resistance=-1.0)


class TestACSourceSerializationAndDCSafety(unittest.TestCase):
    """Verify Schema v2 save/load, v1 compatibility, history, and DC operating point."""

    def test_schema_v2_round_trip_and_undo_redo(self) -> None:
        c = Circuit("AC Test")
        vac = c.add_component(
            ACVoltageSource(
                amplitude=15.0,
                frequency=1000.0,
                waveform="sawtooth",
                dc_offset=2.5,
                phase_deg=45.0,
                internal_resistance=50.0,
                grid_x=4,
                grid_y=8,
                rotation=90,
            )
        )
        c.add_component(Resistor(1000.0, grid_x=12, grid_y=8))
        c.add_component(Ground(grid_x=4, grid_y=14))
        c.connect("VAC1", "pos", "R1", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("VAC1", "neg", "GND1", "gnd")

        payload = circuit_to_dict(c)
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "ac_circuit.json"
            save_circuit(c, path)
            loaded = load_circuit(path)

        loaded_vac = loaded.components["VAC1"]
        self.assertIsInstance(loaded_vac, ACVoltageSource)
        self.assertEqual(loaded_vac.waveform, "sawtooth")
        self.assertEqual(loaded_vac.amplitude, 15.0)
        self.assertEqual(loaded_vac.frequency, 1000.0)
        self.assertEqual(loaded_vac.dc_offset, 2.5)
        self.assertEqual(loaded_vac.phase_deg, 45.0)
        self.assertEqual(loaded_vac.internal_resistance, 50.0)

        # Verify HistoryManager restores waveform edits cleanly.
        history = HistoryManager(c)
        vac.waveform = "square"
        vac.frequency = 200.0
        history.push(c, "Edit VAC1")

        undone = history.undo()
        assert undone is not None
        restored, _ = undone
        self.assertEqual(restored.components["VAC1"].waveform, "sawtooth")
        self.assertEqual(restored.components["VAC1"].frequency, 1000.0)

    def test_schema_v1_still_loads_and_dc_solver_handles_ac_offset(self) -> None:
        v1_data = {
            "schema_version": 1,
            "name": "Old Save",
            "components": [
                {
                    "component_id": "R1",
                    "type": "resistor",
                    "grid_x": 4,
                    "grid_y": 4,
                    "rotation": 0,
                    "properties": {"resistance": 220.0},
                }
            ],
            "wires": [],
        }
        loaded_v1 = circuit_from_dict(v1_data)
        self.assertEqual(loaded_v1.components["R1"].resistance, 220.0)

        # DC operating point evaluates AC source at its DC offset (5 V / 500 Ohm = 10 mA).
        c = Circuit("AC DC-Offset Check")
        c.add_component(ACVoltageSource(amplitude=10.0, frequency=50.0, dc_offset=5.0))
        c.add_component(Resistor(500.0))
        c.add_component(Ground())
        c.connect("VAC1", "pos", "R1", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("VAC1", "neg", "GND1", "gnd")

        res = DCSolver().solve(c)
        self.assertTrue(res.converged)
        self.assertAlmostEqual(res.component_readings["R1"].current, 0.01, places=6)
        self.assertEqual(res.component_readings["VAC1"].state, "DC_OFFSET")
        self.assertTrue(any("Milestone 6b" in w for w in res.warnings))


if __name__ == "__main__":
    unittest.main()
