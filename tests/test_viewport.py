"""Unit tests for Milestone 5.5c: Viewport pan/zoom transforms and snapping."""

import unittest

from circuit_sim.gui.grid import (
    resolve_wire_snap_target,
    snap_pixel_to_grid,
    wire_polyline_pixels,
)
from circuit_sim.gui.viewport import MAX_ZOOM, MIN_ZOOM, Viewport
from circuit_sim.models import Circuit, Resistor


class TestViewportMath(unittest.TestCase):
    """Verify world-to-screen conversion, cursor-centered zoom, pan, and bounds."""

    def test_world_screen_round_trip_under_pan_and_zoom(self) -> None:
        vp = Viewport(base_grid_size=30.0, zoom=1.5, offset_x=120.0, offset_y=-45.0)
        sx, sy = vp.world_to_screen(6.0, 4.0)
        self.assertAlmostEqual(sx, 6.0 * 45.0 + 120.0, places=6)
        self.assertAlmostEqual(sy, 4.0 * 45.0 - 45.0, places=6)

        wx, wy = vp.screen_to_world(sx, sy)
        self.assertAlmostEqual(wx, 6.0, places=6)
        self.assertAlmostEqual(wy, 4.0, places=6)

    def test_cursor_centered_zoom_pins_world_point(self) -> None:
        vp = Viewport(base_grid_size=30.0, zoom=1.0, offset_x=40.0, offset_y=20.0)
        cursor_x, cursor_y = 310.0, 225.0
        world_before = vp.screen_to_world(cursor_x, cursor_y)

        changed = vp.zoom_at(1.25, cursor_x, cursor_y)
        self.assertTrue(changed)
        self.assertAlmostEqual(vp.zoom, 1.25, places=6)

        world_after = vp.screen_to_world(cursor_x, cursor_y)
        self.assertAlmostEqual(world_before[0], world_after[0], places=6)
        self.assertAlmostEqual(world_before[1], world_after[1], places=6)

    def test_zoom_clamps_to_min_and_max_limits(self) -> None:
        vp = Viewport()
        vp.zoom_at(100.0, 200.0, 200.0)
        self.assertEqual(vp.zoom, MAX_ZOOM)
        self.assertFalse(vp.zoom_at(1.5, 200.0, 200.0))

        vp.zoom_at(0.001, 200.0, 200.0)
        self.assertEqual(vp.zoom, MIN_ZOOM)
        self.assertFalse(vp.zoom_at(0.5, 200.0, 200.0))

    def test_pan_and_reset(self) -> None:
        vp = Viewport()
        vp.pan_by(50.0, -30.0)
        vp.zoom_at(1.5, 100.0, 100.0)
        vp.reset()
        self.assertEqual((vp.zoom, vp.offset_x, vp.offset_y), (1.0, 0.0, 0.0))
        self.assertEqual(vp.zoom_percent, 100)

    def test_visible_grid_bounds_tracks_pan_and_zoom(self) -> None:
        vp = Viewport(base_grid_size=30.0, zoom=1.0, offset_x=90.0, offset_y=60.0)
        min_gx, max_gx, min_gy, max_gy = vp.visible_grid_bounds(300.0, 300.0)
        # Screen x=0 -> world x=-3; screen x=300 -> world x=7 (plus 1-cell margin).
        self.assertEqual(min_gx, -4)
        self.assertEqual(max_gx, 8)
        self.assertEqual(min_gy, -3)
        self.assertEqual(max_gy, 9)


class TestViewportSnappingIntegration(unittest.TestCase):
    """Verify grid snapping, terminal priority, and wire routing under pan & zoom."""

    def test_terminal_snap_and_wire_polyline_accurate_when_panned_and_zoomed(self) -> None:
        c = Circuit("Zoom Snap")
        # R1 at (6, 6) has terminal 'a' at (4, 6) and 'b' at (8, 6).
        c.add_component(Resistor(1000.0, grid_x=6, grid_y=6, rotation=0))
        c.add_component(Resistor(2000.0, grid_x=14, grid_y=6, rotation=0))
        wire = c.connect("R1", "b", "R2", "a", waypoints=[(10, 4)])

        vp = Viewport(base_grid_size=30.0, zoom=1.5, offset_x=-75.0, offset_y=50.0)

        # Click 8 px away from R1.a's transformed screen coordinate.
        pin_sx, pin_sy = vp.world_to_screen(4.0, 6.0)
        target = resolve_wire_snap_target(
            pin_sx + 8.0, pin_sy - 4.0, c, viewport=vp, min_grid=None
        )
        self.assertEqual(target.kind, "terminal")
        self.assertEqual(target.terminal, ("R1", "a"))
        self.assertEqual((target.grid_x, target.grid_y), (4, 6))

        # Snap to a negative world grid point when panned into negative coordinates.
        neg_sx, neg_sy = vp.world_to_screen(-2.0, -3.0)
        self.assertEqual(
            snap_pixel_to_grid(neg_sx + 2.0, neg_sy - 2.0, viewport=vp, min_grid=None),
            (-2, -3),
        )

        # Wire polyline passes through transformed screen position of waypoint (10, 4).
        pts = wire_polyline_pixels(c, wire, viewport=vp)
        expected_wp = vp.world_to_screen(10.0, 4.0)
        self.assertIn(expected_wp, pts)


if __name__ == "__main__":
    unittest.main()
