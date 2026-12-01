"""Unit tests for Milestone 5.5b: Grid-Anchored Waypoint Wires & Wire Colours."""

import unittest

from circuit_sim.engine import DCSolver
from circuit_sim.gui.grid import (
    build_orthogonal_route,
    resolve_wire_snap_target,
    snap_pixel_to_grid,
)
from circuit_sim.gui.symbols import GRID_SIZE
from circuit_sim.io import (
    HistoryManager,
    circuit_from_dict,
    circuit_to_dict,
)
from circuit_sim.models import (
    Circuit,
    DCVoltageSource,
    DEFAULT_WIRE_COLOR,
    Ground,
    Resistor,
)


class TestGridSnappingAndRouting(unittest.TestCase):
    """Verify grid snapping, terminal priority, and orthogonal waypoint routing."""

    def test_terminal_takes_priority_over_plain_grid_point(self) -> None:
        c = Circuit("Snap Priority")
        # Resistor at grid (6, 6) has terminal 'a' at grid (4, 6) -> pixel (120, 180).
        c.add_component(Resistor(1000.0, grid_x=6, grid_y=6, rotation=0))

        # Click 10 px away from R1.a -> must snap to terminal R1.a, not plain grid.
        target_pin = resolve_wire_snap_target(
            4 * GRID_SIZE + 10, 6 * GRID_SIZE - 5, c, grid_size=GRID_SIZE
        )
        self.assertEqual(target_pin.kind, "terminal")
        self.assertEqual(target_pin.terminal, ("R1", "a"))
        self.assertEqual((target_pin.grid_x, target_pin.grid_y), (4, 6))

        # Click far from any terminal -> must snap to nearest integer grid point.
        target_grid = resolve_wire_snap_target(
            10 * GRID_SIZE + 8, 9 * GRID_SIZE - 7, c, grid_size=GRID_SIZE
        )
        self.assertEqual(target_grid.kind, "grid")
        self.assertIsNone(target_grid.terminal)
        self.assertEqual((target_grid.grid_x, target_grid.grid_y), (10, 9))

    def test_snap_pixel_to_grid_clamps_to_minimum(self) -> None:
        self.assertEqual(snap_pixel_to_grid(-20.0, 5.0, grid_size=30, min_grid=1), (1, 1))

    def test_orthogonal_route_with_waypoints_and_duplicate_dedup(self) -> None:
        route = build_orthogonal_route(
            start_px=(60.0, 60.0),
            waypoints_grid=[(5, 2), (5, 2), (5, 6)],
            end_px=(300.0, 180.0),
            grid_size=30,
        )
        # (60,60) -> (150,60) -> (150,180) -> (300,180): all segments strictly orthogonal.
        self.assertEqual(route, [(60.0, 60.0), (150.0, 60.0), (150.0, 180.0), (300.0, 180.0)])


class TestWireColorAndWaypointPersistence(unittest.TestCase):
    """Verify wire colours/waypoints persist in JSON + Undo/Redo without affecting math."""

    def test_color_and_waypoints_round_trip_and_undo_redo(self) -> None:
        c = Circuit("Styled Circuit")
        c.add_component(DCVoltageSource(10.0, grid_x=4, grid_y=8, rotation=90))
        c.add_component(Resistor(500.0, grid_x=12, grid_y=6, rotation=0))
        c.add_component(Ground(grid_x=4, grid_y=14, rotation=0))

        history = HistoryManager(c)

        w1 = c.connect(
            "V1",
            "pos",
            "R1",
            "a",
            color="#ef4444",
            waypoints=[(4, 4), (10, 4)],
        )
        c.connect("R1", "b", "GND1", "gnd", color="#52525b", waypoints=[(14, 13)])
        c.connect("V1", "neg", "GND1", "gnd", color="#22c55e")
        history.push(c, "Wire circuit")

        # Recolour W1 and record in history.
        c.set_wire_color(w1.wire_id, "#facc15")
        history.push(c, "Recolour W1")

        # JSON round-trip preserves exact colour and waypoints.
        reloaded = circuit_from_dict(circuit_to_dict(c))
        self.assertEqual(reloaded.wires["W1"].color, "#facc15")
        self.assertEqual(reloaded.wires["W1"].waypoints, ((4, 4), (10, 4)))
        self.assertEqual(reloaded.wires["W2"].color, "#52525b")

        # Undo restores previous Red colour while keeping waypoints.
        undone = history.undo()
        assert undone is not None
        restored_undo, label = undone
        self.assertEqual(label, "Recolour W1")
        self.assertEqual(restored_undo.wires["W1"].color, "#ef4444")
        self.assertEqual(restored_undo.wires["W1"].waypoints, ((4, 4), (10, 4)))

        # Redo restores Yellow colour.
        redone = history.redo()
        assert redone is not None
        restored_redo, _ = redone
        self.assertEqual(restored_redo.wires["W1"].color, "#facc15")

        # Verify colour/waypoints have zero impact on DC simulation results.
        solver = DCSolver()
        res_red = solver.solve(restored_undo)
        res_yellow = solver.solve(restored_redo)
        self.assertTrue(res_red.converged)
        self.assertAlmostEqual(
            res_red.component_readings["R1"].current,
            res_yellow.component_readings["R1"].current,
            places=8,
        )
        self.assertAlmostEqual(res_red.component_readings["R1"].current, 0.02, places=6)

    def test_backward_compatible_json_without_color_or_waypoints(self) -> None:
        legacy_payload = {
            "schema_version": 1,
            "name": "Legacy M5 File",
            "components": [
                {"component_id": "R1", "type": "resistor", "grid_x": 4, "grid_y": 4, "rotation": 0, "properties": {"resistance": 100.0}},
                {"component_id": "R2", "type": "resistor", "grid_x": 10, "grid_y": 4, "rotation": 0, "properties": {"resistance": 200.0}},
            ],
            "wires": [
                {
                    "start_component_id": "R1",
                    "start_terminal": "b",
                    "end_component_id": "R2",
                    "end_terminal": "a",
                }
            ],
        }
        loaded = circuit_from_dict(legacy_payload)
        wire = loaded.wires["W1"]
        self.assertEqual(wire.color, DEFAULT_WIRE_COLOR)
        self.assertEqual(wire.waypoints, ())


if __name__ == "__main__":
    unittest.main()
