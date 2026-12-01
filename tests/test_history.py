"""Unit tests for Milestone 5.5a: Snapshot-based Undo/Redo HistoryManager."""

import unittest

from circuit_sim.engine import DCSolver
from circuit_sim.io import HistoryManager
from circuit_sim.models import Circuit, DCVoltageSource, Ground, Resistor


class TestHistoryManager(unittest.TestCase):
    """Verify undo, redo, branch truncation, no-op filtering, and solver consistency."""

    def test_empty_history_undo_and_redo_are_safe_noops(self) -> None:
        c = Circuit("Empty")
        history = HistoryManager(c)

        self.assertFalse(history.can_undo)
        self.assertFalse(history.can_redo)
        self.assertIsNone(history.undo())
        self.assertIsNone(history.redo())

    def test_place_move_wire_edit_delete_undo_redo_cycle(self) -> None:
        c = Circuit("Edit Cycle")
        history = HistoryManager(c)

        # 1. Place components and wire them.
        c.add_component(DCVoltageSource(10.0, grid_x=4, grid_y=6))
        history.push(c, "Place V1")
        r1 = c.add_component(Resistor(1000.0, grid_x=10, grid_y=6))
        history.push(c, "Place R1")
        c.add_component(Ground(grid_x=4, grid_y=12))
        history.push(c, "Place GND1")

        c.connect("V1", "pos", "R1", "a")
        c.connect("R1", "b", "GND1", "gnd")
        c.connect("V1", "neg", "GND1", "gnd")
        history.push(c, "Wire circuit")

        # 2. Move R1 to a new grid cell.
        r1.grid_x, r1.grid_y = 14, 8
        history.push(c, "Move R1")

        # 3. Change resistance.
        r1.resistance = 500.0
        history.push(c, "Edit R1")

        # Undo edit -> resistance should revert to 1000 Ohm while grid stays (14, 8).
        undone = history.undo()
        assert undone is not None
        restored, label = undone
        self.assertEqual(label, "Edit R1")
        self.assertEqual(restored.components["R1"].resistance, 1000.0)
        self.assertEqual(
            (restored.components["R1"].grid_x, restored.components["R1"].grid_y),
            (14, 8),
        )

        # Undo move -> grid reverts to (10, 6) and simulation still converges.
        undone_move = history.undo()
        assert undone_move is not None
        restored_move, move_label = undone_move
        self.assertEqual(move_label, "Move R1")
        self.assertEqual(
            (restored_move.components["R1"].grid_x, restored_move.components["R1"].grid_y),
            (10, 6),
        )

        res = DCSolver().solve(restored_move)
        self.assertTrue(res.converged)
        self.assertAlmostEqual(res.component_readings["R1"].current, 0.01, places=6)

        # Redo move -> back to (14, 8).
        redone = history.redo()
        assert redone is not None
        restored_redo, redo_label = redone
        self.assertEqual(redo_label, "Move R1")
        self.assertEqual(
            (restored_redo.components["R1"].grid_x, restored_redo.components["R1"].grid_y),
            (14, 8),
        )

    def test_new_action_after_undo_clears_redo_stack(self) -> None:
        c = Circuit("Branching")
        history = HistoryManager(c)

        c.add_component(Resistor(100.0, grid_x=4, grid_y=4))
        history.push(c, "Place R1")
        c.add_component(Resistor(200.0, grid_x=8, grid_y=4))
        history.push(c, "Place R2")

        undone = history.undo()
        assert undone is not None
        c_prev, _ = undone
        self.assertTrue(history.can_redo)

        # Perform a different edit after undoing -> redo must clear.
        c_prev.add_component(Resistor(330.0, grid_x=12, grid_y=4))
        history.push(c_prev, "Place R2_alt")

        self.assertFalse(history.can_redo)
        self.assertIsNone(history.redo())

    def test_identical_snapshot_is_not_duplicated(self) -> None:
        c = Circuit("No-op Filter")
        history = HistoryManager(c)
        c.add_component(Resistor(470.0, grid_x=6, grid_y=6))

        self.assertTrue(history.push(c, "Place R1"))
        self.assertFalse(history.push(c, "Duplicate no-op"))

    def test_max_history_limit_is_enforced(self) -> None:
        c = Circuit("Bounded")
        history = HistoryManager(c, max_history=3)

        for idx in range(5):
            c.add_component(Resistor(100.0 * (idx + 1), grid_x=4 + idx * 2, grid_y=6))
            history.push(c, f"Place R{idx + 1}")

        undo_count = 0
        while history.undo() is not None:
            undo_count += 1
        # max_history=3 holds 3 states total -> 2 undo steps.
        self.assertEqual(undo_count, 2)


if __name__ == "__main__":
    unittest.main()
