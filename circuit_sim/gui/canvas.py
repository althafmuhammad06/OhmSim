"""Interactive 2D circuit workspace built on tkinter.Canvas."""

from collections.abc import Callable
import math
import tkinter as tk

from circuit_sim.engine import SimulationResult, TransientResult, format_engineering
from circuit_sim.gui.grid import (
    SnapTarget,
    build_orthogonal_route,
    point_to_segment_distance,
    resolve_wire_snap_target,
    snap_pixel_to_grid,
    wire_polyline_pixels,
)
from circuit_sim.gui.symbols import (
    draw_component,
    get_terminal_pixel_positions,
    get_terminal_world_positions,
)
from circuit_sim.gui.viewport import Viewport
from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
    Circuit,
    Component,
    DCVoltageSource,
    DEFAULT_WIRE_COLOR,
    Diode,
    Ground,
    Inductor,
    Lamp,
    LED,
    Resistor,
    Switch,
    Wire,
)

BG_COLOR = "#111827"
GRID_DOT_COLOR = "#273449"
WIRE_SELECTED_HALO = "#facc15"
SNAP_TERMINAL_COLOR = "#f97316"
SNAP_GRID_COLOR = "#38bdf8"
DRAG_THRESHOLD_PX: float = 6.0
ZOOM_STEP_FACTOR: float = 1.12


def create_default_component(comp_key: str, grid_x: int, grid_y: int) -> Component:
    """Factory creating a supported component with sensible defaults."""
    if comp_key == "dc_source":
        return DCVoltageSource(voltage=9.0, grid_x=grid_x, grid_y=grid_y)
    if comp_key == "ac_source":
        return ACVoltageSource(
            amplitude=10.0, frequency=50.0, waveform="sine", grid_x=grid_x, grid_y=grid_y
        )
    if comp_key == "ground":
        return Ground(grid_x=grid_x, grid_y=grid_y)
    if comp_key == "resistor":
        return Resistor(resistance=1000.0, grid_x=grid_x, grid_y=grid_y)
    if comp_key == "lamp":
        return Lamp(rated_voltage=10.0, rated_power=1.0, grid_x=grid_x, grid_y=grid_y)
    if comp_key == "capacitor":
        return Capacitor(capacitance=1e-6, grid_x=grid_x, grid_y=grid_y)
    if comp_key == "inductor":
        return Inductor(inductance=1e-3, grid_x=grid_x, grid_y=grid_y)
    if comp_key == "switch":
        return Switch(is_closed=False, grid_x=grid_x, grid_y=grid_y)
    if comp_key == "diode":
        return Diode(diode_type="silicon", grid_x=grid_x, grid_y=grid_y)
    if comp_key == "led":
        return LED(color="red", grid_x=grid_x, grid_y=grid_y)
    raise ValueError(f"Unknown component key: {comp_key}")


class CircuitCanvas(tk.Canvas):
    """2D schematic workspace with pan/zoom, move, waypoint wiring, and probes."""

    def __init__(
        self,
        master: tk.Misc,
        circuit: Circuit,
        on_selection_change: Callable[[Component | None], None],
        on_circuit_change: Callable[[str], None],
        on_status_message: Callable[[str], None],
        on_switch_toggled: Callable[[Switch], None] | None = None,
        on_probe_picked: Callable[[str, str], None] | None = None,
        on_canvas_interact: Callable[[], None] | None = None,
        on_wire_selected: Callable[[Wire | None], None] | None = None,
        on_viewport_change: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(
            master,
            bg=BG_COLOR,
            highlightthickness=0,
            cursor="arrow",
        )
        self.circuit: Circuit = circuit
        self.viewport: Viewport = Viewport()

        self._on_selection_change = on_selection_change
        self._on_circuit_change = on_circuit_change
        self._on_status_message = on_status_message
        self._on_switch_toggled = on_switch_toggled
        self._on_probe_picked = on_probe_picked
        self._on_canvas_interact = on_canvas_interact
        self._on_wire_selected = on_wire_selected
        self._on_viewport_change = on_viewport_change

        # Modes: "select", "place", "wire", "delete", "probe_node", "probe_component"
        self.mode: str = "select"
        self.place_component_key: str | None = None
        self.probe_role: str | None = None
        self.selected_component_id: str | None = None
        self.selected_wire_id: str | None = None

        # Wire drawing & snapping state.
        self.active_wire_color: str = DEFAULT_WIRE_COLOR
        self.wire_start_pin: tuple[str, str] | None = None
        self.wire_waypoints: list[tuple[int, int]] = []
        self._snap_target: SnapTarget | None = None

        # Component drag-move state (used only in Select mode).
        self._drag_comp_id: str | None = None
        self._drag_start_px: tuple[float, float] = (0.0, 0.0)
        self._drag_origin_grid: tuple[int, int] = (0, 0)
        self._is_dragging: bool = False
        self._drag_blocked: bool = False

        # Panning state (Middle-drag or Space + Left-drag).
        self._space_pan_armed: bool = False
        self._is_panning: bool = False
        self._pan_last_px: tuple[float, float] = (0.0, 0.0)

        self.sim_result: SimulationResult | None = None
        self.probe_markers: dict[str, str] = {}

        # Primary tool & editing events.
        self.bind("<Button-1>", self._on_left_click)
        self.bind("<B1-Motion>", self._on_left_drag)
        self.bind("<ButtonRelease-1>", self._on_left_release)
        self.bind("<Double-Button-1>", self._on_double_click)
        self.bind("<Button-3>", self._on_right_click)
        self.bind("<Motion>", self._on_mouse_move)
        self.bind("<Leave>", self._on_mouse_leave)
        self.bind("<Configure>", lambda _e: self.redraw())

        # Pan & Zoom events (Linux Button-4/5 + cross-platform MouseWheel + Middle drag).
        self.bind("<ButtonPress-2>", self._on_pan_start)
        self.bind("<B2-Motion>", self._on_pan_move)
        self.bind("<ButtonRelease-2>", self._on_pan_end)
        self.bind("<Button-4>", lambda e: self._handle_zoom(ZOOM_STEP_FACTOR, e))
        self.bind("<Button-5>", lambda e: self._handle_zoom(1.0 / ZOOM_STEP_FACTOR, e))
        self.bind("<MouseWheel>", self._on_mouse_wheel)

    def _mode_cursor(self) -> str:
        cursors = {
            "select": "arrow",
            "place": "crosshair",
            "wire": "tcross",
            "delete": "X_cursor",
            "probe_node": "target",
            "probe_component": "target",
        }
        return cursors.get(self.mode, "arrow")

    def set_mode(
        self,
        mode: str,
        comp_key: str | None = None,
        probe_role: str | None = None,
    ) -> None:
        """Switch canvas interaction mode and cancel any in-progress drag or wire."""
        self._revert_active_drag()
        self.mode = mode
        self.place_component_key = comp_key if mode == "place" else None
        self.probe_role = (
            probe_role if mode in ("probe_node", "probe_component") else None
        )
        self.wire_start_pin = None
        self.wire_waypoints.clear()
        self._snap_target = None

        if mode != "select":
            self.selected_wire_id = None

        if not self._is_panning:
            self.configure(
                cursor="hand2" if self._space_pan_armed else self._mode_cursor()
            )
        self.redraw()

    def set_space_pan_armed(self, armed: bool) -> None:
        """Arm or disarm touchpad-friendly Space + Left-drag panning."""
        self._space_pan_armed = armed
        if not self._is_panning and not self._is_dragging:
            self.configure(cursor="hand2" if armed else self._mode_cursor())

    def reset_view(self) -> None:
        """Reset camera pan and zoom back to 100% at the origin."""
        self.viewport.reset()
        self._snap_target = None
        self.redraw()
        if self._on_viewport_change:
            self._on_viewport_change(self.viewport.zoom_percent)
        self._on_status_message("View reset to 100%.")

    def set_active_wire_color(self, hex_color: str) -> None:
        """Set the colour used for newly drawn wires."""
        self.active_wire_color = hex_color
        if self.mode == "wire":
            self.redraw()

    def set_simulation_result(self, result: SimulationResult | None) -> None:
        """Attach or clear live simulation data used for schematic overlays."""
        self.sim_result = result
        self.redraw()

    def set_probe_markers(self, markers: dict[str, str]) -> None:
        """Update visual multimeter and oscilloscope probe badges on the workspace."""
        self.probe_markers = dict(markers)
        self.redraw()

    def get_selected_component(self) -> Component | None:
        """Return the currently selected Component object, or None."""
        if self.selected_component_id is None:
            return None
        return self.circuit.components.get(self.selected_component_id)

    def get_selected_wire(self) -> Wire | None:
        """Return the currently selected Wire object, or None."""
        if self.selected_wire_id is None:
            return None
        return self.circuit.wires.get(self.selected_wire_id)

    def recolor_selected_wire(self, hex_color: str, color_name: str) -> bool:
        """Recolour the currently selected wire and record it as an undoable edit."""
        wire = self.get_selected_wire()
        if wire is None:
            return False
        if wire.color.lower() == hex_color.lower():
            self._on_status_message(f"Wire {wire.wire_id} is already {color_name}.")
            return True

        self.circuit.set_wire_color(wire.wire_id, hex_color)
        self.redraw()
        self._on_circuit_change(f"Recolour {wire.wire_id}")
        self._on_status_message(f"Changed {wire.wire_id} colour to {color_name}.")
        return True

    def rotate_selected(self) -> None:
        """Rotate the selected component clockwise by 90 degrees."""
        comp = self.get_selected_component()
        if comp is None:
            self._on_status_message("Select a component first to rotate it.")
            return
        comp.rotate(90)
        self.redraw()
        self._on_selection_change(comp)
        self._on_circuit_change(f"Rotate {comp.component_id}")
        self._on_status_message(f"Rotated {comp.component_id} to {comp.rotation}°.")

    def delete_selected(self) -> None:
        """Delete the currently selected component or wire."""
        comp = self.get_selected_component()
        if comp is not None:
            comp_id = comp.component_id
            self.circuit.remove_component(comp_id)
            self.selected_component_id = None
            self.redraw()
            self._on_selection_change(None)
            self._on_circuit_change(f"Delete {comp_id}")
            self._on_status_message(f"Deleted component {comp_id}.")
            return

        wire = self.get_selected_wire()
        if wire is not None:
            wire_id = wire.wire_id
            self.circuit.remove_wire(wire_id)
            self.selected_wire_id = None
            self.redraw()
            if self._on_wire_selected:
                self._on_wire_selected(None)
            self._on_circuit_change(f"Delete {wire_id}")
            self._on_status_message(f"Deleted wire {wire_id}.")

    def has_active_action(self) -> bool:
        """Return True if a wire draw or component drag is currently in progress."""
        return self.wire_start_pin is not None or self._is_dragging

    def has_wire_waypoints(self) -> bool:
        """Return True if an active wire draft has placed grid bends."""
        return self.wire_start_pin is not None and len(self.wire_waypoints) > 0

    def pop_last_wire_waypoint(self) -> None:
        """Remove the most recently placed bend from an in-progress wire."""
        if self.has_wire_waypoints():
            removed = self.wire_waypoints.pop()
            self.redraw()
            self._on_status_message(f"Removed last wire bend at grid {removed}.")

    def cancel_active_action(self) -> None:
        """Cancel an in-progress wire connection or component drag."""
        if self._is_dragging:
            self._revert_active_drag()
            self.redraw()
            self._on_status_message("Cancelled component move.")
            return

        if self.wire_start_pin is not None:
            self.wire_start_pin = None
            self.wire_waypoints.clear()
            self.redraw()
            self._on_status_message("Cancelled wire connection.")

    def _clear_drag_state(self) -> None:
        self._drag_comp_id = None
        self._is_dragging = False
        self._drag_blocked = False
        if not self._is_panning:
            self.configure(
                cursor="hand2" if self._space_pan_armed else self._mode_cursor()
            )

    def _revert_active_drag(self) -> None:
        """Restore a dragged component back to its starting grid position."""
        if self._drag_comp_id is not None and self._is_dragging:
            comp = self.circuit.components.get(self._drag_comp_id)
            if comp is not None:
                comp.grid_x, comp.grid_y = self._drag_origin_grid
        self._clear_drag_state()

    def _is_grid_cell_occupied(
        self, grid_x: int, grid_y: int, exclude_id: str | None = None
    ) -> Component | None:
        """Return the component occupying (grid_x, grid_y), or None if free."""
        for existing in self.circuit.components.values():
            if existing.component_id == exclude_id:
                continue
            if existing.grid_x == grid_x and existing.grid_y == grid_y:
                return existing
        return None

    def _get_pin_grid_coords(self, pin: tuple[str, str]) -> tuple[int, int] | None:
        """Return the integer world grid coordinates of a component terminal."""
        comp = self.circuit.components.get(pin[0])
        if comp is None:
            return None
        wx, wy = get_terminal_world_positions(comp)[pin[1]]
        return (round(wx), round(wy))

    # ------------------------------------------------------------------
    # Pan & Zoom Handlers
    # ------------------------------------------------------------------

    def _on_mouse_wheel(self, event: tk.Event) -> None:
        if event.delta == 0:
            return
        factor = ZOOM_STEP_FACTOR if event.delta > 0 else (1.0 / ZOOM_STEP_FACTOR)
        self._handle_zoom(factor, event)

    def _handle_zoom(self, factor: float, event: tk.Event) -> None:
        if self._on_canvas_interact:
            self._on_canvas_interact()

        changed = self.viewport.zoom_at(factor, float(event.x), float(event.y))
        if not changed:
            return

        if self.mode == "wire":
            self._snap_target = resolve_wire_snap_target(
                float(event.x),
                float(event.y),
                self.circuit,
                viewport=self.viewport,
                min_grid=None,
            )
        self.redraw()
        if self._on_viewport_change:
            self._on_viewport_change(self.viewport.zoom_percent)

    def _on_pan_start(self, event: tk.Event) -> None:
        if self._on_canvas_interact:
            self._on_canvas_interact()
        self._is_panning = True
        self._pan_last_px = (float(event.x), float(event.y))
        self.configure(cursor="fleur")

    def _on_pan_move(self, event: tk.Event) -> None:
        if not self._is_panning:
            return
        x, y = float(event.x), float(event.y)
        dx = x - self._pan_last_px[0]
        dy = y - self._pan_last_px[1]
        self._pan_last_px = (x, y)
        self.viewport.pan_by(dx, dy)
        if self.mode == "wire":
            self._snap_target = resolve_wire_snap_target(
                x, y, self.circuit, viewport=self.viewport, min_grid=None
            )
        self.redraw()

    def _on_pan_end(self, _event: tk.Event) -> None:
        if not self._is_panning:
            return
        self._is_panning = False
        self.configure(
            cursor="hand2" if self._space_pan_armed else self._mode_cursor()
        )

    # ------------------------------------------------------------------
    # Mouse Event Handlers
    # ------------------------------------------------------------------

    def _on_left_click(self, event: tk.Event) -> None:
        if self._on_canvas_interact:
            self._on_canvas_interact()

        if self._space_pan_armed:
            self._on_pan_start(event)
            return

        x, y = float(event.x), float(event.y)

        if self.mode == "place":
            self._handle_place_click(x, y)
        elif self.mode == "wire":
            self._handle_wire_click(x, y)
        elif self.mode == "delete":
            self._handle_delete_click(x, y)
        elif self.mode == "probe_node":
            self._handle_probe_node_click(x, y)
        elif self.mode == "probe_component":
            self._handle_probe_component_click(x, y)
        else:
            self._handle_select_click(x, y)

    def _on_left_drag(self, event: tk.Event) -> None:
        """Pan when Space-panning is active, or drag the selected component in Select mode."""
        if self._is_panning:
            self._on_pan_move(event)
            return

        if self.mode != "select" or self._drag_comp_id is None:
            return

        comp = self.circuit.components.get(self._drag_comp_id)
        if comp is None:
            self._clear_drag_state()
            return

        x, y = float(event.x), float(event.y)
        if not self._is_dragging:
            if (
                math.hypot(x - self._drag_start_px[0], y - self._drag_start_px[1])
                < DRAG_THRESHOLD_PX
            ):
                return
            self._is_dragging = True
            self.configure(cursor="fleur")

        target_gx, target_gy = snap_pixel_to_grid(
            x, y, viewport=self.viewport, min_grid=None
        )
        if target_gx == comp.grid_x and target_gy == comp.grid_y:
            return

        blocker = self._is_grid_cell_occupied(
            target_gx, target_gy, exclude_id=comp.component_id
        )
        comp.grid_x = target_gx
        comp.grid_y = target_gy
        self._drag_blocked = blocker is not None
        self.redraw()

        if blocker is not None:
            self._on_status_message(
                f"Grid ({target_gx}, {target_gy}) is occupied by {blocker.component_id}."
            )
        else:
            self._on_status_message(
                f"Moving {comp.component_id} -> grid ({target_gx}, {target_gy})..."
            )

    def _on_left_release(self, event: tk.Event) -> None:
        """Finish Space-panning or finalize/revert a component drag move."""
        if self._is_panning:
            self._on_pan_end(event)
            return

        if self.mode != "select" or self._drag_comp_id is None:
            return

        comp = self.circuit.components.get(self._drag_comp_id)
        was_dragging = self._is_dragging
        was_blocked = self._drag_blocked
        origin_grid = self._drag_origin_grid
        self._clear_drag_state()

        if not was_dragging or comp is None:
            return

        if was_blocked:
            comp.grid_x, comp.grid_y = origin_grid
            self.redraw()
            self._on_status_message(
                f"Cannot drop {comp.component_id} on an occupied cell — returned to {origin_grid}."
            )
            return

        if (comp.grid_x, comp.grid_y) != origin_grid:
            self.redraw()
            self._on_selection_change(comp)
            self._on_circuit_change(f"Move {comp.component_id}")
            self._on_status_message(
                f"Moved {comp.component_id} to grid ({comp.grid_x}, {comp.grid_y})."
            )

    def _on_double_click(self, event: tk.Event) -> None:
        """Toggle a Switch immediately when double-clicked in Select mode."""
        if self.mode != "select" or self._space_pan_armed:
            return
        self._revert_active_drag()
        hit_comp = self._find_component_at(float(event.x), float(event.y))
        if isinstance(hit_comp, Switch):
            hit_comp.toggle()
            self.selected_component_id = hit_comp.component_id
            self.selected_wire_id = None
            self.redraw()
            if self._on_switch_toggled:
                self._on_switch_toggled(hit_comp)
            state_str = "CLOSED" if hit_comp.is_closed else "OPEN"
            self._on_status_message(f"Toggled {hit_comp.component_id} -> {state_str}.")

    def _on_right_click(self, _event: tk.Event) -> None:
        self.cancel_active_action()

    def _on_mouse_move(self, event: tk.Event) -> None:
        if self.mode == "wire" and not self._is_panning:
            self._snap_target = resolve_wire_snap_target(
                float(event.x),
                float(event.y),
                self.circuit,
                viewport=self.viewport,
                min_grid=None,
            )
            self.redraw()

    def _on_mouse_leave(self, _event: tk.Event) -> None:
        if self._snap_target is not None:
            self._snap_target = None
            self.redraw()

    def _handle_place_click(self, x: float, y: float) -> None:
        if not self.place_component_key:
            return

        grid_x, grid_y = snap_pixel_to_grid(
            x, y, viewport=self.viewport, min_grid=None
        )

        blocker = self._is_grid_cell_occupied(grid_x, grid_y)
        if blocker is not None:
            self._on_status_message(
                f"Grid cell ({grid_x}, {grid_y}) is already occupied by {blocker.component_id}."
            )
            return

        comp = create_default_component(self.place_component_key, grid_x, grid_y)
        self.circuit.add_component(comp)
        self.selected_component_id = comp.component_id
        self.selected_wire_id = None
        self.redraw()
        self._on_selection_change(comp)
        self._on_circuit_change(f"Place {comp.component_id}")
        self._on_status_message(
            f"Placed {comp.component_id} ({comp.component_type}) at grid ({grid_x}, {grid_y})."
        )

    def _handle_select_click(self, x: float, y: float) -> None:
        hit_comp = self._find_component_at(x, y)
        if hit_comp is not None:
            self.selected_component_id = hit_comp.component_id
            self.selected_wire_id = None
            self._drag_comp_id = hit_comp.component_id
            self._drag_start_px = (x, y)
            self._drag_origin_grid = (hit_comp.grid_x, hit_comp.grid_y)
            self._is_dragging = False
            self._drag_blocked = False
            self.redraw()
            self._on_selection_change(hit_comp)
            if self._on_wire_selected:
                self._on_wire_selected(None)
            self._on_status_message(
                f"Selected {hit_comp.component_id} ({hit_comp.properties_summary()}). Drag to move."
            )
            return

        self._clear_drag_state()
        self.selected_component_id = None
        hit_wire = self._find_wire_at(x, y)
        self.selected_wire_id = hit_wire.wire_id if hit_wire else None
        self.redraw()
        self._on_selection_change(None)
        if self._on_wire_selected:
            self._on_wire_selected(hit_wire)

        if hit_wire is not None:
            self._on_status_message(
                f"Selected wire {hit_wire.wire_id} ({hit_wire.start_component_id}.{hit_wire.start_terminal} "
                f"-> {hit_wire.end_component_id}.{hit_wire.end_terminal}). Pick a wire colour to recolour or press Delete."
            )
        else:
            self._on_status_message("Selection cleared.")

    def _handle_wire_click(self, x: float, y: float) -> None:
        target = resolve_wire_snap_target(
            x, y, self.circuit, viewport=self.viewport, min_grid=None
        )
        self._snap_target = target

        if self.wire_start_pin is None:
            if target.kind != "terminal" or target.terminal is None:
                self._on_status_message(
                    "Start a wire by clicking a component terminal (orange snap ring)."
                )
                self.redraw()
                return

            self.wire_start_pin = target.terminal
            self.wire_waypoints.clear()
            self.redraw()
            self._on_status_message(
                f"Wire started at {target.terminal[0]}.{target.terminal[1]}. "
                f"Click grid points to add bends, or click another terminal to finish."
            )
            return

        if target.kind == "terminal" and target.terminal is not None:
            start_comp, start_term = self.wire_start_pin
            end_comp, end_term = target.terminal

            if (start_comp, start_term) == (end_comp, end_term):
                self._on_status_message(
                    f"Cannot connect {start_comp}.{start_term} to itself. "
                    f"Click another terminal or press Esc to cancel."
                )
                return

            start_grid = self._get_pin_grid_coords(self.wire_start_pin)
            end_grid = (target.grid_x, target.grid_y)
            trimmed = [
                pt
                for pt in self.wire_waypoints
                if pt != start_grid and pt != end_grid
            ]

            self.wire_start_pin = None
            self.wire_waypoints.clear()

            try:
                wire = self.circuit.connect(
                    start_comp,
                    start_term,
                    end_comp,
                    end_term,
                    color=self.active_wire_color,
                    waypoints=trimmed,
                )
            except ValueError as exc:
                self.redraw()
                self._on_status_message(f"Wire rejected: {exc}")
                return

            self.redraw()
            self._on_selection_change(self.get_selected_component())
            self._on_circuit_change(f"Wire {wire.wire_id}")
            self._on_status_message(
                f"Connected {start_comp}.{start_term} to {end_comp}.{end_term} ({wire.wire_id})."
            )
            return

        bend = (target.grid_x, target.grid_y)
        last_anchor = (
            self.wire_waypoints[-1]
            if self.wire_waypoints
            else self._get_pin_grid_coords(self.wire_start_pin)
        )
        if bend == last_anchor:
            self._on_status_message(
                "Pick a different grid point to add a bend (zero-length segment skipped)."
            )
            return

        self.wire_waypoints.append(bend)
        self.redraw()
        self._on_status_message(
            f"Added bend at grid {bend}. Click another grid point, click a target terminal, "
            f"BackSpace to undo bend, or Esc to cancel."
        )

    def _handle_delete_click(self, x: float, y: float) -> None:
        hit_comp = self._find_component_at(x, y)
        if hit_comp is not None:
            comp_id = hit_comp.component_id
            self.circuit.remove_component(comp_id)
            if self.selected_component_id == comp_id:
                self.selected_component_id = None
            if self.selected_wire_id not in self.circuit.wires:
                self.selected_wire_id = None
            self.redraw()
            self._on_selection_change(self.get_selected_component())
            self._on_circuit_change(f"Delete {comp_id}")
            self._on_status_message(f"Deleted component {comp_id}.")
            return

        hit_wire = self._find_wire_at(x, y)
        if hit_wire is not None:
            wire_id = hit_wire.wire_id
            self.circuit.remove_wire(wire_id)
            if self.selected_wire_id == wire_id:
                self.selected_wire_id = None
            self.redraw()
            self._on_selection_change(self.get_selected_component())
            self._on_circuit_change(f"Delete {wire_id}")
            self._on_status_message(f"Deleted wire {wire_id}.")
            return

        self._on_status_message("Click a component or wire to delete it.")

    def _handle_probe_node_click(self, x: float, y: float) -> None:
        node_id: str | None = None

        target = resolve_wire_snap_target(
            x,
            y,
            self.circuit,
            terminal_radius=18.0,
            viewport=self.viewport,
            min_grid=None,
        )
        if target.kind == "terminal" and target.terminal is not None:
            node_id = self.circuit.get_terminal(
                target.terminal[0], target.terminal[1]
            ).node_id
        else:
            hit_wire = self._find_wire_at(x, y, tolerance=10.0)
            if hit_wire is not None:
                node_id = self.circuit.get_terminal(
                    hit_wire.start_component_id, hit_wire.start_terminal
                ).node_id

        if node_id is None:
            self._on_status_message(
                "Click a connected terminal pin or wire to attach the probe."
            )
            return

        role = self.probe_role or "red"
        if self._on_probe_picked:
            self._on_probe_picked(role, node_id)

    def _handle_probe_component_click(self, x: float, y: float) -> None:
        hit_comp = self._find_component_at(x, y)
        if hit_comp is None or isinstance(hit_comp, Ground):
            self._on_status_message(
                "Click a non-ground component to measure its branch current."
            )
            return

        role = self.probe_role or "ammeter"
        if self._on_probe_picked:
            self._on_probe_picked(role, hit_comp.component_id)

    # ------------------------------------------------------------------
    # Viewport-Aware Pure-Math Hit Testing
    # ------------------------------------------------------------------

    def _find_component_at(self, screen_x: float, screen_y: float) -> Component | None:
        wx, wy = self.viewport.screen_to_world(screen_x, screen_y)
        for comp in reversed(list(self.circuit.components.values())):
            if isinstance(comp, Ground):
                if abs(wx - comp.grid_x) <= 0.9 and -1.15 <= (wy - comp.grid_y) <= 0.85:
                    return comp
            else:
                is_vertical = comp.rotation in (90, 270)
                half_w = 0.85 if is_vertical else 1.95
                half_h = 1.95 if is_vertical else 0.85
                if abs(wx - comp.grid_x) <= half_w and abs(wy - comp.grid_y) <= half_h:
                    return comp
        return None

    def _find_wire_at(
        self, screen_x: float, screen_y: float, tolerance: float = 8.0
    ) -> Wire | None:
        for wire in self.circuit.wires.values():
            pts = wire_polyline_pixels(self.circuit, wire, viewport=self.viewport)
            for idx in range(len(pts) - 1):
                x1, y1 = pts[idx]
                x2, y2 = pts[idx + 1]
                if (
                    point_to_segment_distance(screen_x, screen_y, x1, y1, x2, y2)
                    <= tolerance
                ):
                    return wire
        return None

    def _get_node_anchor(self, node_id: str) -> tuple[float, float] | None:
        """Return a representative screen pixel coordinate for drawing a badge on node_id."""
        node = self.circuit.nodes.get(node_id)
        if node is None or not node.terminals:
            return None
        term = node.terminals[0]
        comp = self.circuit.components.get(term.component_id)
        if comp is None:
            return None
        return get_terminal_pixel_positions(comp, self.viewport).get(term.name)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def redraw(self) -> None:
        """Clear and redraw grid, wires, preview, components, snap cues, and overlays."""
        self.delete("all")
        self._draw_grid()
        self._draw_wires()
        self._draw_wire_preview()

        for comp in self.circuit.components.values():
            draw_component(
                self,
                comp,
                is_selected=(comp.component_id == self.selected_component_id),
                active_pin=self.wire_start_pin,
                viewport=self.viewport,
            )

        self._draw_snap_cue()
        self._draw_drag_conflict_overlay()
        self._draw_simulation_overlays()
        self._draw_probe_markers()

    def _draw_grid(self) -> None:
        width = max(self.winfo_width(), 900)
        height = max(self.winfo_height(), 600)
        min_gx, max_gx, min_gy, max_gy = self.viewport.visible_grid_bounds(
            float(width), float(height)
        )
        stride = 2 if self.viewport.effective_grid_size < 16.0 else 1
        start_gx = min_gx - (min_gx % stride)
        start_gy = min_gy - (min_gy % stride)
        dot_r = 1.0 if self.viewport.zoom < 1.4 else 1.5

        for gx in range(start_gx, max_gx + 1, stride):
            for gy in range(start_gy, max_gy + 1, stride):
                sx, sy = self.viewport.world_to_screen(gx, gy)
                if 0 <= sx <= width and 0 <= sy <= height:
                    self.create_oval(
                        sx - dot_r,
                        sy - dot_r,
                        sx + dot_r,
                        sy + dot_r,
                        fill=GRID_DOT_COLOR,
                        outline="",
                    )

    def _draw_wires(self) -> None:
        zoom = self.viewport.zoom
        for wire in self.circuit.wires.values():
            pts = wire_polyline_pixels(self.circuit, wire, viewport=self.viewport)
            flat_coords: list[float] = []
            for px, py in pts:
                flat_coords.extend((px, py))

            is_selected = wire.wire_id == self.selected_wire_id
            if is_selected:
                self.create_line(
                    *flat_coords,
                    fill=WIRE_SELECTED_HALO,
                    width=max(4.0, 6.0 * zoom),
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                )

            self.create_line(
                *flat_coords,
                fill=wire.color,
                width=max(1.5, (3.0 if is_selected else 2.5) * zoom),
                capstyle=tk.ROUND,
                joinstyle=tk.ROUND,
            )

            if is_selected:
                r = max(2.5, 3.0 * zoom)
                for gx, gy in wire.waypoints:
                    wx, wy = self.viewport.world_to_screen(gx, gy)
                    self.create_oval(
                        wx - r,
                        wy - r,
                        wx + r,
                        wy + r,
                        fill=WIRE_SELECTED_HALO,
                        outline="#0f172a",
                        width=1,
                    )

    def _draw_wire_preview(self) -> None:
        if self.wire_start_pin is None:
            return
        comp_id, term_name = self.wire_start_pin
        comp = self.circuit.components.get(comp_id)
        if comp is None:
            return

        zoom = self.viewport.zoom
        start_px = get_terminal_pixel_positions(comp, self.viewport)[term_name]

        if self.wire_waypoints:
            last_gx, last_gy = self.wire_waypoints[-1]
            last_px = self.viewport.world_to_screen(last_gx, last_gy)
            committed_pts = build_orthogonal_route(
                start_px,
                self.wire_waypoints[:-1],
                last_px,
                viewport=self.viewport,
            )
            flat_committed: list[float] = []
            for px, py in committed_pts:
                flat_committed.extend((px, py))
            if len(flat_committed) >= 4:
                self.create_line(
                    *flat_committed,
                    fill=self.active_wire_color,
                    width=max(1.5, 2.5 * zoom),
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                )
            r = max(2.5, 3.0 * zoom)
            for gx, gy in self.wire_waypoints:
                wx, wy = self.viewport.world_to_screen(gx, gy)
                self.create_oval(
                    wx - r,
                    wy - r,
                    wx + r,
                    wy + r,
                    fill=self.active_wire_color,
                    outline="#0f172a",
                    width=1,
                )
            tail_start = last_px
        else:
            tail_start = start_px

        if self._snap_target is not None:
            tail_end = (self._snap_target.pixel_x, self._snap_target.pixel_y)
            tail_pts = build_orthogonal_route(
                tail_start, (), tail_end, viewport=self.viewport
            )
            flat_tail: list[float] = []
            for px, py in tail_pts:
                flat_tail.extend((px, py))
            if len(flat_tail) >= 4:
                self.create_line(
                    *flat_tail,
                    fill=self.active_wire_color,
                    width=max(1.5, 2.0 * zoom),
                    dash=(5, 4),
                    capstyle=tk.ROUND,
                )

    def _draw_snap_cue(self) -> None:
        """Draw a visual snap indicator under the cursor while in Wire mode."""
        if self.mode != "wire" or self._snap_target is None or self._is_panning:
            return

        px = self._snap_target.pixel_x
        py = self._snap_target.pixel_y

        if self._snap_target.kind == "terminal" and self._snap_target.terminal:
            self.create_oval(
                px - 10,
                py - 10,
                px + 10,
                py + 10,
                outline=SNAP_TERMINAL_COLOR,
                width=2,
            )
            pin_label = (
                f"{self._snap_target.terminal[0]}.{self._snap_target.terminal[1]}"
            )
            self.create_text(
                px + 13,
                py - 12,
                text=pin_label,
                fill=SNAP_TERMINAL_COLOR,
                font=("TkDefaultFont", 8, "bold"),
                anchor="w",
            )
        else:
            self.create_oval(
                px - 4,
                py - 4,
                px + 4,
                py + 4,
                outline=SNAP_GRID_COLOR,
                fill="#0f172a",
                width=2,
            )
            self.create_line(px - 8, py, px + 8, py, fill=SNAP_GRID_COLOR, width=1)
            self.create_line(px, py - 8, px, py + 8, fill=SNAP_GRID_COLOR, width=1)

    def _draw_drag_conflict_overlay(self) -> None:
        """Highlight an invalid occupied drop cell in red while dragging."""
        if not (self._is_dragging and self._drag_blocked and self._drag_comp_id):
            return
        comp = self.circuit.components.get(self._drag_comp_id)
        if comp is None:
            return
        cx, cy = self.viewport.world_to_screen(comp.grid_x, comp.grid_y)
        r = 34.0 * self.viewport.zoom
        self.create_rectangle(
            cx - r,
            cy - r,
            cx + r,
            cy + r,
            outline="#ef4444",
            width=2,
            dash=(4, 3),
        )
        self.create_text(
            cx,
            cy - r - 10,
            text="OCCUPIED",
            fill="#ef4444",
            font=("TkDefaultFont", 8, "bold"),
        )

    def _draw_simulation_overlays(self) -> None:
        if self.sim_result is None or not self.sim_result.converged:
            return

        is_transient = isinstance(self.sim_result, TransientResult)
        suffix = "rms" if is_transient else ""

        for node_id, voltage in self.sim_result.node_voltages.items():
            if node_id == "GND":
                continue
            anchor = self._get_node_anchor(node_id)
            if anchor is None:
                continue
            px, py = anchor
            tag_text = f"{node_id}: {format_engineering(voltage, 'V')}{suffix}"
            self.create_rectangle(
                px - 2,
                py - 22,
                px + len(tag_text) * 6 + 6,
                py - 8,
                fill="#0f172a",
                outline="#38bdf8",
                width=1,
            )
            self.create_text(
                px + 2,
                py - 15,
                text=tag_text,
                fill="#7dd3fc",
                font=("TkDefaultFont", 8, "bold"),
                anchor="w",
            )

        for comp in self.circuit.components.values():
            if isinstance(comp, LED) and comp.state == "OVERCURRENT":
                cx, cy = self.viewport.world_to_screen(comp.grid_x, comp.grid_y)
                self.create_text(
                    cx,
                    cy - 42 * self.viewport.zoom,
                    text="OVERCURRENT!",
                    fill="#ef4444",
                    font=("TkDefaultFont", 8, "bold"),
                )
            elif isinstance(comp, Lamp) and comp.state == "OVERLOAD":
                cx, cy = self.viewport.world_to_screen(comp.grid_x, comp.grid_y)
                self.create_text(
                    cx,
                    cy - 42 * self.viewport.zoom,
                    text="OVERLOAD!",
                    fill="#ef4444",
                    font=("TkDefaultFont", 8, "bold"),
                )

    def _draw_probe_markers(self) -> None:
        red_node = self.probe_markers.get("red_node")
        if red_node:
            anchor = self._get_node_anchor(red_node)
            if anchor:
                px, py = anchor
                self.create_oval(
                    px - 9, py - 9, px + 9, py + 9, outline="#ef4444", width=2
                )
                self.create_text(
                    px - 14,
                    py + 12,
                    text="R+",
                    fill="#f87171",
                    font=("TkDefaultFont", 8, "bold"),
                )

        black_node = self.probe_markers.get("black_node")
        if black_node:
            anchor = self._get_node_anchor(black_node)
            if anchor:
                px, py = anchor
                offset_x = 14 if black_node == red_node else -14
                self.create_oval(
                    px - 11, py - 11, px + 11, py + 11, outline="#e2e8f0", width=2
                )
                self.create_text(
                    px + offset_x,
                    py + 12,
                    text="B-",
                    fill="#e2e8f0",
                    font=("TkDefaultFont", 8, "bold"),
                )

        ammeter_comp_id = self.probe_markers.get("component")
        if ammeter_comp_id and ammeter_comp_id in self.circuit.components:
            comp = self.circuit.components[ammeter_comp_id]
            cx, cy = self.viewport.world_to_screen(comp.grid_x, comp.grid_y)
            offset = 26.0 * self.viewport.zoom
            self.create_oval(
                cx + offset,
                cy - offset - 8,
                cx + offset + 16,
                cy - offset + 8,
                fill="#0284c7",
                outline="#e0f2fe",
                width=1,
            )
            self.create_text(
                cx + offset + 8,
                cy - offset,
                text="A",
                fill="#ffffff",
                font=("TkDefaultFont", 8, "bold"),
            )

        # Oscilloscope CH1 (Yellow) & CH2 (Cyan) probe badges.
        ch1_node = self.probe_markers.get("ch1_node")
        if ch1_node:
            anchor = self._get_node_anchor(ch1_node)
            if anchor:
                px, py = anchor
                self.create_rectangle(
                    px + 8,
                    py + 6,
                    px + 34,
                    py + 20,
                    fill="#854d0e",
                    outline="#facc15",
                    width=1,
                )
                self.create_text(
                    px + 21,
                    py + 13,
                    text="CH1",
                    fill="#fef08a",
                    font=("TkDefaultFont", 7, "bold"),
                )

        ch2_node = self.probe_markers.get("ch2_node")
        if ch2_node:
            anchor = self._get_node_anchor(ch2_node)
            if anchor:
                px, py = anchor
                dy = 22 if ch2_node == ch1_node else 6
                self.create_rectangle(
                    px + 8,
                    py + dy,
                    px + 34,
                    py + dy + 14,
                    fill="#155e75",
                    outline="#22d3ee",
                    width=1,
                )
                self.create_text(
                    px + 21,
                    py + dy + 7,
                    text="CH2",
                    fill="#cffafe",
                    font=("TkDefaultFont", 7, "bold"),
                )
