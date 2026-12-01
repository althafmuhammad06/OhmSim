"""Interactive 2D circuit workspace built on tkinter.Canvas."""

from collections.abc import Callable
import math
import tkinter as tk

from circuit_sim.engine import SimulationResult, format_engineering
from circuit_sim.gui.symbols import (
    GRID_SIZE,
    draw_component,
    get_terminal_pixel_positions,
)
from circuit_sim.models import (
    Capacitor,
    Circuit,
    Component,
    DCVoltageSource,
    Diode,
    Ground,
    Inductor,
    LED,
    Resistor,
    Switch,
    Wire,
)

BG_COLOR = "#111827"
GRID_DOT_COLOR = "#273449"
WIRE_COLOR = "#38bdf8"
WIRE_GND_COLOR = "#22c55e"
WIRE_PREVIEW_COLOR = "#f97316"
DRAG_THRESHOLD_PX: float = 6.0


def create_default_component(comp_key: str, grid_x: int, grid_y: int) -> Component:
    """Factory creating a Milestone 1 component with sensible defaults."""
    if comp_key == "dc_source":
        return DCVoltageSource(voltage=9.0, grid_x=grid_x, grid_y=grid_y)
    if comp_key == "ground":
        return Ground(grid_x=grid_x, grid_y=grid_y)
    if comp_key == "resistor":
        return Resistor(resistance=1000.0, grid_x=grid_x, grid_y=grid_y)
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


def _point_to_segment_distance(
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


class CircuitCanvas(tk.Canvas):
    """2D schematic workspace supporting place, select, move, wire, delete, switches, and probes."""

    def __init__(
        self,
        master: tk.Misc,
        circuit: Circuit,
        on_selection_change: Callable[[Component | None], None],
        on_circuit_change: Callable[[str], None],
        on_status_message: Callable[[str], None],
        on_switch_toggled: Callable[[Switch], None] | None = None,
        on_probe_picked: Callable[[str, str], None] | None = None,
    ) -> None:
        super().__init__(
            master,
            bg=BG_COLOR,
            highlightthickness=0,
            cursor="arrow",
        )
        self.circuit: Circuit = circuit
        self._on_selection_change = on_selection_change
        self._on_circuit_change = on_circuit_change
        self._on_status_message = on_status_message
        self._on_switch_toggled = on_switch_toggled
        self._on_probe_picked = on_probe_picked

        # Modes: "select", "place", "wire", "delete", "probe_node", "probe_component"
        self.mode: str = "select"
        self.place_component_key: str | None = None
        self.probe_role: str | None = None
        self.selected_component_id: str | None = None
        self.wire_start_pin: tuple[str, str] | None = None
        self._mouse_pos: tuple[float, float] | None = None

        # Component drag-move state (used only in Select mode).
        self._drag_comp_id: str | None = None
        self._drag_start_px: tuple[float, float] = (0.0, 0.0)
        self._drag_origin_grid: tuple[int, int] = (0, 0)
        self._is_dragging: bool = False
        self._drag_blocked: bool = False

        self.sim_result: SimulationResult | None = None
        self.probe_markers: dict[str, str] = {}

        self.bind("<Button-1>", self._on_left_click)
        self.bind("<B1-Motion>", self._on_left_drag)
        self.bind("<ButtonRelease-1>", self._on_left_release)
        self.bind("<Double-Button-1>", self._on_double_click)
        self.bind("<Button-3>", self._on_right_click)
        self.bind("<Motion>", self._on_mouse_move)
        self.bind("<Configure>", lambda _e: self.redraw())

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
        self.probe_role = probe_role if mode in ("probe_node", "probe_component") else None
        self.wire_start_pin = None

        cursors = {
            "select": "arrow",
            "place": "crosshair",
            "wire": "tcross",
            "delete": "X_cursor",
            "probe_node": "target",
            "probe_component": "target",
        }
        self.configure(cursor=cursors.get(mode, "arrow"))
        self.redraw()

    def set_simulation_result(self, result: SimulationResult | None) -> None:
        """Attach or clear live simulation data used for schematic overlays."""
        self.sim_result = result
        self.redraw()

    def set_probe_markers(self, markers: dict[str, str]) -> None:
        """Update visual multimeter probe badges on the workspace."""
        self.probe_markers = dict(markers)
        self.redraw()

    def get_selected_component(self) -> Component | None:
        """Return the currently selected Component object, or None."""
        if self.selected_component_id is None:
            return None
        return self.circuit.components.get(self.selected_component_id)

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
        """Delete the currently selected component and its attached wires."""
        comp = self.get_selected_component()
        if comp is None:
            return
        comp_id = comp.component_id
        self.circuit.remove_component(comp_id)
        self.selected_component_id = None
        self.redraw()
        self._on_selection_change(None)
        self._on_circuit_change(f"Delete {comp_id}")
        self._on_status_message(f"Deleted component {comp_id}.")

    def has_active_action(self) -> bool:
        """Return True if a wire draw or component drag is currently in progress."""
        return self.wire_start_pin is not None or self._is_dragging

    def cancel_active_action(self) -> None:
        """Cancel an in-progress wire connection or component drag."""
        if self._is_dragging:
            self._revert_active_drag()
            self.redraw()
            self._on_status_message("Cancelled component move.")
            return

        if self.wire_start_pin is not None:
            self.wire_start_pin = None
            self.redraw()
            self._on_status_message("Cancelled wire connection.")

    def _clear_drag_state(self) -> None:
        self._drag_comp_id = None
        self._is_dragging = False
        self._drag_blocked = False
        if self.mode == "select":
            self.configure(cursor="arrow")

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

    # ------------------------------------------------------------------
    # Mouse Event Handlers
    # ------------------------------------------------------------------

    def _on_left_click(self, event: tk.Event) -> None:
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
        """Drag the selected component across snapped grid cells in Select mode."""
        if self.mode != "select" or self._drag_comp_id is None:
            return

        comp = self.circuit.components.get(self._drag_comp_id)
        if comp is None:
            self._clear_drag_state()
            return

        x, y = float(event.x), float(event.y)
        if not self._is_dragging:
            if math.hypot(x - self._drag_start_px[0], y - self._drag_start_px[1]) < DRAG_THRESHOLD_PX:
                return
            self._is_dragging = True
            self.configure(cursor="fleur")

        target_gx = max(2, round(x / GRID_SIZE))
        target_gy = max(2, round(y / GRID_SIZE))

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

    def _on_left_release(self, _event: tk.Event) -> None:
        """Finalize or revert a component drag move on mouse release."""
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
        if self.mode != "select":
            return
        self._revert_active_drag()
        hit_comp = self._find_component_at(float(event.x), float(event.y))
        if isinstance(hit_comp, Switch):
            hit_comp.toggle()
            self.selected_component_id = hit_comp.component_id
            self.redraw()
            if self._on_switch_toggled:
                self._on_switch_toggled(hit_comp)
            state_str = "CLOSED" if hit_comp.is_closed else "OPEN"
            self._on_status_message(f"Toggled {hit_comp.component_id} -> {state_str}.")

    def _on_right_click(self, _event: tk.Event) -> None:
        self.cancel_active_action()

    def _on_mouse_move(self, event: tk.Event) -> None:
        if self.mode == "wire" and self.wire_start_pin is not None:
            self._mouse_pos = (float(event.x), float(event.y))
            self.redraw()

    def _handle_place_click(self, x: float, y: float) -> None:
        if not self.place_component_key:
            return

        grid_x = max(2, round(x / GRID_SIZE))
        grid_y = max(2, round(y / GRID_SIZE))

        blocker = self._is_grid_cell_occupied(grid_x, grid_y)
        if blocker is not None:
            self._on_status_message(
                f"Grid cell ({grid_x}, {grid_y}) is already occupied by {blocker.component_id}."
            )
            return

        comp = create_default_component(self.place_component_key, grid_x, grid_y)
        self.circuit.add_component(comp)
        self.selected_component_id = comp.component_id
        self.redraw()
        self._on_selection_change(comp)
        self._on_circuit_change(f"Place {comp.component_id}")
        self._on_status_message(
            f"Placed {comp.component_id} ({comp.component_type}) at grid ({grid_x}, {grid_y})."
        )

    def _handle_select_click(self, x: float, y: float) -> None:
        hit_comp = self._find_component_at(x, y)
        self.selected_component_id = hit_comp.component_id if hit_comp else None

        if hit_comp is not None:
            self._drag_comp_id = hit_comp.component_id
            self._drag_start_px = (x, y)
            self._drag_origin_grid = (hit_comp.grid_x, hit_comp.grid_y)
            self._is_dragging = False
            self._drag_blocked = False
        else:
            self._clear_drag_state()

        self.redraw()
        self._on_selection_change(hit_comp)
        if hit_comp:
            self._on_status_message(
                f"Selected {hit_comp.component_id} ({hit_comp.properties_summary()}). Drag to move."
            )
        else:
            self._on_status_message("Selection cleared.")

    def _handle_wire_click(self, x: float, y: float) -> None:
        pin = self._find_terminal_at(x, y)
        if pin is None:
            if self.wire_start_pin is not None:
                self._on_status_message(
                    "Click a destination terminal circle (or press Esc / Right-Click to cancel)."
                )
            else:
                self._on_status_message(
                    "Click directly on a component terminal circle to start a wire."
                )
            return

        if self.wire_start_pin is None:
            self.wire_start_pin = pin
            self.redraw()
            self._on_status_message(
                f"Wire started at {pin[0]}.{pin[1]}. Click a second terminal to connect."
            )
            return

        start_comp, start_term = self.wire_start_pin
        end_comp, end_term = pin
        self.wire_start_pin = None
        self._mouse_pos = None

        try:
            wire = self.circuit.connect(start_comp, start_term, end_comp, end_term)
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

    def _handle_delete_click(self, x: float, y: float) -> None:
        hit_comp = self._find_component_at(x, y)
        if hit_comp is not None:
            comp_id = hit_comp.component_id
            self.circuit.remove_component(comp_id)
            if self.selected_component_id == comp_id:
                self.selected_component_id = None
            self.redraw()
            self._on_selection_change(self.get_selected_component())
            self._on_circuit_change(f"Delete {comp_id}")
            self._on_status_message(f"Deleted component {comp_id}.")
            return

        hit_wire = self._find_wire_at(x, y)
        if hit_wire is not None:
            wire_id = hit_wire.wire_id
            self.circuit.remove_wire(wire_id)
            self.redraw()
            self._on_selection_change(self.get_selected_component())
            self._on_circuit_change(f"Delete {wire_id}")
            self._on_status_message(f"Deleted wire {wire_id}.")
            return

        self._on_status_message("Click a component or wire to delete it.")

    def _handle_probe_node_click(self, x: float, y: float) -> None:
        node_id: str | None = None

        pin = self._find_terminal_at(x, y, radius=18.0)
        if pin is not None:
            node_id = self.circuit.get_terminal(pin[0], pin[1]).node_id
        else:
            hit_wire = self._find_wire_at(x, y, tolerance=10.0)
            if hit_wire is not None:
                node_id = self.circuit.get_terminal(
                    hit_wire.start_component_id, hit_wire.start_terminal
                ).node_id

        if node_id is None:
            self._on_status_message(
                "Click a connected terminal pin or wire to attach the multimeter probe."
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
    # Pure-Math Hit Testing
    # ------------------------------------------------------------------

    def _find_terminal_at(
        self, x: float, y: float, radius: float = 14.0
    ) -> tuple[str, str] | None:
        best_pin: tuple[str, str] | None = None
        best_dist = radius

        for comp in self.circuit.components.values():
            for term_name, (px, py) in get_terminal_pixel_positions(comp).items():
                dist = math.hypot(x - px, y - py)
                if dist <= best_dist:
                    best_dist = dist
                    best_pin = (comp.component_id, term_name)
        return best_pin

    def _find_component_at(self, x: float, y: float) -> Component | None:
        for comp in reversed(list(self.circuit.components.values())):
            cx = comp.grid_x * GRID_SIZE
            cy = comp.grid_y * GRID_SIZE
            if isinstance(comp, Ground):
                if abs(x - cx) <= 26 and -34 <= (y - cy) <= 24:
                    return comp
            else:
                is_vertical = comp.rotation in (90, 270)
                half_w = 24 if is_vertical else 58
                half_h = 58 if is_vertical else 24
                if abs(x - cx) <= half_w and abs(y - cy) <= half_h:
                    return comp
        return None

    def _wire_polyline(self, wire: Wire) -> list[tuple[float, float]]:
        """Compute clean orthogonal (L-bend) screen coordinates for a wire."""
        start_comp = self.circuit.components[wire.start_component_id]
        end_comp = self.circuit.components[wire.end_component_id]
        x1, y1 = get_terminal_pixel_positions(start_comp)[wire.start_terminal]
        x2, y2 = get_terminal_pixel_positions(end_comp)[wire.end_terminal]

        if x1 == x2 or y1 == y2:
            return [(x1, y1), (x2, y2)]
        return [(x1, y1), (x2, y1), (x2, y2)]

    def _find_wire_at(self, x: float, y: float, tolerance: float = 8.0) -> Wire | None:
        for wire in self.circuit.wires.values():
            pts = self._wire_polyline(wire)
            for idx in range(len(pts) - 1):
                x1, y1 = pts[idx]
                x2, y2 = pts[idx + 1]
                if _point_to_segment_distance(x, y, x1, y1, x2, y2) <= tolerance:
                    return wire
        return None

    def _get_node_anchor(self, node_id: str) -> tuple[float, float] | None:
        """Return a representative pixel coordinate for drawing a badge on node_id."""
        node = self.circuit.nodes.get(node_id)
        if node is None or not node.terminals:
            return None
        term = node.terminals[0]
        comp = self.circuit.components.get(term.component_id)
        if comp is None:
            return None
        return get_terminal_pixel_positions(comp).get(term.name)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def redraw(self) -> None:
        """Clear and redraw grid, wires, components, simulation overlays, and probes."""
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
            )

        self._draw_drag_conflict_overlay()
        self._draw_simulation_overlays()
        self._draw_probe_markers()

    def _draw_grid(self) -> None:
        width = max(self.winfo_width(), 900)
        height = max(self.winfo_height(), 600)
        for gx in range(GRID_SIZE, width, GRID_SIZE):
            for gy in range(GRID_SIZE, height, GRID_SIZE):
                self.create_oval(
                    gx - 1,
                    gy - 1,
                    gx + 1,
                    gy + 1,
                    fill=GRID_DOT_COLOR,
                    outline="",
                )

    def _draw_wires(self) -> None:
        for wire in self.circuit.wires.values():
            pts = self._wire_polyline(wire)
            start_node = self.circuit.get_terminal(
                wire.start_component_id, wire.start_terminal
            ).node_id
            color = WIRE_GND_COLOR if start_node == "GND" else WIRE_COLOR

            flat_coords: list[float] = []
            for px, py in pts:
                flat_coords.extend((px, py))
            self.create_line(
                *flat_coords,
                fill=color,
                width=2,
                capstyle=tk.ROUND,
                joinstyle=tk.ROUND,
            )

    def _draw_wire_preview(self) -> None:
        if self.wire_start_pin is None or self._mouse_pos is None:
            return
        comp_id, term_name = self.wire_start_pin
        comp = self.circuit.components.get(comp_id)
        if comp is None:
            return
        x1, y1 = get_terminal_pixel_positions(comp)[term_name]
        x2, y2 = self._mouse_pos
        self.create_line(
            x1,
            y1,
            x2,
            y1,
            x2,
            y2,
            fill=WIRE_PREVIEW_COLOR,
            width=2,
            dash=(5, 4),
        )

    def _draw_drag_conflict_overlay(self) -> None:
        """Highlight an invalid occupied drop cell in red while dragging."""
        if not (self._is_dragging and self._drag_blocked and self._drag_comp_id):
            return
        comp = self.circuit.components.get(self._drag_comp_id)
        if comp is None:
            return
        cx = comp.grid_x * GRID_SIZE
        cy = comp.grid_y * GRID_SIZE
        self.create_rectangle(
            cx - 34,
            cy - 34,
            cx + 34,
            cy + 34,
            outline="#ef4444",
            width=2,
            dash=(4, 3),
        )
        self.create_text(
            cx,
            cy - 44,
            text="OCCUPIED",
            fill="#ef4444",
            font=("TkDefaultFont", 8, "bold"),
        )

    def _draw_simulation_overlays(self) -> None:
        if self.sim_result is None or not self.sim_result.converged:
            return

        # Draw compact voltage tags on non-ground electrical nodes.
        for node_id, voltage in self.sim_result.node_voltages.items():
            if node_id == "GND":
                continue
            anchor = self._get_node_anchor(node_id)
            if anchor is None:
                continue
            px, py = anchor
            tag_text = f"{node_id}: {format_engineering(voltage, 'V')}"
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

        # Highlight overcurrent alerts directly above affected LEDs.
        for comp in self.circuit.components.values():
            if isinstance(comp, LED) and comp.state == "OVERCURRENT":
                cx = comp.grid_x * GRID_SIZE
                cy = comp.grid_y * GRID_SIZE
                self.create_text(
                    cx,
                    cy - 42,
                    text="OVERCURRENT!",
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
            cx = comp.grid_x * GRID_SIZE
            cy = comp.grid_y * GRID_SIZE
            self.create_oval(
                cx + 26,
                cy - 34,
                cx + 42,
                cy - 18,
                fill="#0284c7",
                outline="#e0f2fe",
                width=1,
            )
            self.create_text(
                cx + 34,
                cy - 26,
                text="A",
                fill="#ffffff",
                font=("TkDefaultFont", 8, "bold"),
            )
