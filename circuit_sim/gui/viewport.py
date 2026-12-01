"""Camera viewport converting between world grid coordinates and screen pixels."""

import math

BASE_GRID_SIZE: float = 30.0
MIN_ZOOM: float = 0.4
MAX_ZOOM: float = 2.5


class Viewport:
    """Manages 2D pan offsets and cursor-centered zoom for the circuit canvas.

    World coordinates are measured in grid units (e.g., grid_x=4, grid_y=9).
    Screen coordinates are measured in canvas pixels (sx, sy).
    """

    def __init__(
        self,
        base_grid_size: float = BASE_GRID_SIZE,
        zoom: float = 1.0,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
    ) -> None:
        if base_grid_size <= 0:
            raise ValueError(f"base_grid_size must be positive, got {base_grid_size}.")
        self.base_grid_size: float = float(base_grid_size)
        self.zoom: float = max(MIN_ZOOM, min(MAX_ZOOM, float(zoom)))
        self.offset_x: float = float(offset_x)
        self.offset_y: float = float(offset_y)

    @property
    def effective_grid_size(self) -> float:
        """Current pixel spacing between adjacent grid intersections."""
        return self.base_grid_size * self.zoom

    @property
    def zoom_percent(self) -> int:
        """Zoom level rounded to the nearest whole percentage (e.g., 100)."""
        return round(self.zoom * 100)

    def world_to_screen(self, world_x: float, world_y: float) -> tuple[float, float]:
        """Convert world grid coordinates to canvas screen pixel coordinates."""
        step = self.effective_grid_size
        return (world_x * step + self.offset_x, world_y * step + self.offset_y)

    def screen_to_world(self, screen_x: float, screen_y: float) -> tuple[float, float]:
        """Convert canvas screen pixel coordinates to world grid coordinates."""
        step = self.effective_grid_size
        return ((screen_x - self.offset_x) / step, (screen_y - self.offset_y) / step)

    def pan_by(self, dx_px: float, dy_px: float) -> None:
        """Shift the camera view by (dx_px, dy_px) screen pixels."""
        self.offset_x += dx_px
        self.offset_y += dy_px

    def zoom_at(self, factor: float, screen_x: float, screen_y: float) -> bool:
        """Zoom by `factor` while keeping the world point under (screen_x, screen_y) fixed.

        Returns True if the zoom level actually changed, False if clamped at a limit.
        """
        if factor <= 0:
            raise ValueError(f"Zoom factor must be positive, got {factor}.")

        new_zoom = max(MIN_ZOOM, min(MAX_ZOOM, self.zoom * factor))
        if math.isclose(new_zoom, self.zoom, rel_tol=1e-9, abs_tol=1e-9):
            return False

        # Anchor world coordinates under the cursor before applying the new zoom.
        world_x, world_y = self.screen_to_world(screen_x, screen_y)
        self.zoom = new_zoom
        new_step = self.effective_grid_size
        self.offset_x = screen_x - world_x * new_step
        self.offset_y = screen_y - world_y * new_step
        return True

    def reset(self) -> None:
        """Restore default 100% zoom and (0, 0) pan offset."""
        self.zoom = 1.0
        self.offset_x = 0.0
        self.offset_y = 0.0

    def visible_grid_bounds(
        self, canvas_width: float, canvas_height: float
    ) -> tuple[int, int, int, int]:
        """Return (min_gx, max_gx, min_gy, max_gy) integer grid indices visible on screen."""
        left_w, top_w = self.screen_to_world(0.0, 0.0)
        right_w, bottom_w = self.screen_to_world(canvas_width, canvas_height)
        return (
            math.floor(left_w) - 1,
            math.ceil(right_w) + 1,
            math.floor(top_w) - 1,
            math.ceil(bottom_w) + 1,
        )


DEFAULT_VIEWPORT = Viewport()
