"""Reusable grid-snapping, terminal-priority snap resolution, and wire routing helpers."""

from collections.abc import Sequence
from dataclasses import dataclass
import math

from circuit_sim.gui.symbols import (
    GRID_SIZE,
    get_terminal_pixel_positions,
    get_terminal_world_positions,
)
from circuit_sim.gui.viewport import Viewport
from circuit_sim.models import Circuit, Wire


@dataclass(frozen=True)
class SnapTarget:
    """Represents the exact grid point or component terminal under the cursor."""

    kind: str  # "terminal" or "grid"
    grid_x: int
    grid_y: int
    pixel_x: float
    pixel_y: float
    terminal: tuple[str, str] | None = None


def _resolve_viewport(
    viewport: Viewport | None, grid_size: int = GRID_SIZE
) -> Viewport:
    if viewport is not None:
        return viewport
    return Viewport(base_grid_size=float(grid_size))


def snap_pixel_to_grid(
    x: float,
    y: float,
    grid_size: int = GRID_SIZE,
    min_grid: int | None = 1,
    viewport: Viewport | None = None,
) -> tuple[int, int]:
    """Snap a screen pixel position (x, y) to the nearest integer world grid coordinate."""
    vp = _resolve_viewport(viewport, grid_size)
    wx, wy = vp.screen_to_world(x, y)
    gx = round(wx)
    gy = round(wy)
    if min_grid is not None:
        gx = max(min_grid, gx)
        gy = max(min_grid, gy)
    return (gx, gy)


def resolve_wire_snap_target(
    x: float,
    y: float,
    circuit: Circuit,
    grid_size: int = GRID_SIZE,
    terminal_radius: float = 16.0,
    viewport: Viewport | None = None,
    min_grid: int | None = 1,
) -> SnapTarget:
    """Resolve screen cursor coordinates to a snap target, prioritizing component terminals.

    If a component terminal lies within `terminal_radius` screen pixels, snap to that
    terminal. Otherwise, snap to the nearest integer world grid intersection.
    """
    vp = _resolve_viewport(viewport, grid_size)
    best_pin: tuple[str, str] | None = None
    best_pos: tuple[float, float] = (0.0, 0.0)
    best_world: tuple[float, float] = (0.0, 0.0)
    best_dist = terminal_radius

    for comp in circuit.components.values():
        world_map = get_terminal_world_positions(comp)
        pixel_map = get_terminal_pixel_positions(comp, vp)
        for term_name, (px, py) in pixel_map.items():
            dist = math.hypot(x - px, y - py)
            if dist <= best_dist:
                best_dist = dist
                best_pin = (comp.component_id, term_name)
                best_pos = (px, py)
                best_world = world_map[term_name]

    if best_pin is not None:
        px, py = best_pos
        wx, wy = best_world
        return SnapTarget(
            kind="terminal",
            grid_x=round(wx),
            grid_y=round(wy),
            pixel_x=px,
            pixel_y=py,
            terminal=best_pin,
        )

    gx, gy = snap_pixel_to_grid(
        x, y, grid_size=grid_size, min_grid=min_grid, viewport=vp
    )
    sx, sy = vp.world_to_screen(gx, gy)
    return SnapTarget(
        kind="grid",
        grid_x=gx,
        grid_y=gy,
        pixel_x=sx,
        pixel_y=sy,
        terminal=None,
    )


def build_orthogonal_route(
    start_px: tuple[float, float],
    waypoints_grid: Sequence[tuple[int, int]],
    end_px: tuple[float, float],
    grid_size: int = GRID_SIZE,
    viewport: Viewport | None = None,
) -> list[tuple[float, float]]:
    """Convert start pixel, world grid waypoints, and end pixel into an orthogonal polyline."""
    vp = _resolve_viewport(viewport, grid_size)
    anchors: list[tuple[float, float]] = [start_px]
    for gx, gy in waypoints_grid:
        anchors.append(vp.world_to_screen(gx, gy))
    anchors.append(end_px)

    route: list[tuple[float, float]] = [anchors[0]]
    for target_x, target_y in anchors[1:]:
        prev_x, prev_y = route[-1]
        same_x = abs(prev_x - target_x) < 1e-6
        same_y = abs(prev_y - target_y) < 1e-6
        if same_x and same_y:
            continue
        if not same_x and not same_y:
            route.append((target_x, prev_y))
        route.append((target_x, target_y))

    return route


def wire_polyline_pixels(
    circuit: Circuit,
    wire: Wire,
    grid_size: int = GRID_SIZE,
    viewport: Viewport | None = None,
) -> list[tuple[float, float]]:
    """Compute the full orthogonal screen-pixel polyline for a Wire in the circuit."""
    vp = _resolve_viewport(viewport, grid_size)
    start_comp = circuit.components[wire.start_component_id]
    end_comp = circuit.components[wire.end_component_id]
    start_px = get_terminal_pixel_positions(start_comp, vp)[wire.start_terminal]
    end_px = get_terminal_pixel_positions(end_comp, vp)[wire.end_terminal]
    return build_orthogonal_route(
        start_px, wire.waypoints, end_px, grid_size=grid_size, viewport=vp
    )


def point_to_segment_distance(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    """Return shortest Euclidean distance from point (px, py) to segment (x1,y1)-(x2,y2)."""
    dx = x2 - x1
    dy = y2 - y1
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0.0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / seg_len_sq))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)
