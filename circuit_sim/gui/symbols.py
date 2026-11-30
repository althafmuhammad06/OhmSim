"""2D schematic symbol geometry, terminal pin layouts, and Canvas renderers."""

import tkinter as tk

from circuit_sim.models import (
    Capacitor,
    Component,
    DCVoltageSource,
    Diode,
    Ground,
    Inductor,
    LED,
    Resistor,
    Switch,
)

GRID_SIZE: int = 30  # Pixels per grid unit.

# Visual palette tuned for dark-mode clarity.
COLOR_COMPONENT = "#e2e8f0"
COLOR_SELECTED = "#facc15"
COLOR_PIN_IDLE = "#94a3b8"
COLOR_PIN_CONNECTED = "#38bdf8"
COLOR_PIN_GROUND = "#22c55e"
COLOR_PIN_ACTIVE = "#f97316"
COLOR_LABEL = "#cbd5e1"
COLOR_SUBLABEL = "#94a3b8"

LED_COLOR_MAP: dict[str, str] = {
    "red": "#ef4444",
    "yellow": "#eab308",
    "green": "#22c55e",
    "blue": "#3b82f6",
    "white": "#f8fafc",
}


def rotate_offset(dx: float, dy: float, rotation: int) -> tuple[float, float]:
    """Rotate a local (dx, dy) offset clockwise in screen coordinates (+y down)."""
    angle = rotation % 360
    if angle == 0:
        return (dx, dy)
    if angle == 90:
        return (-dy, dx)
    if angle == 180:
        return (-dx, -dy)
    if angle == 270:
        return (dy, -dx)
    raise ValueError(f"Unsupported rotation angle: {rotation}")


def get_terminal_local_offsets(component: Component) -> dict[str, tuple[float, float]]:
    """Return unrotated (dx, dy) offsets in grid units for each component terminal."""
    if isinstance(component, Ground):
        return {"gnd": (0.0, -1.0)}
    if isinstance(component, DCVoltageSource):
        return {"pos": (-2.0, 0.0), "neg": (2.0, 0.0)}
    if isinstance(component, Diode):  # Covers both Diode and LED.
        return {"anode": (-2.0, 0.0), "cathode": (2.0, 0.0)}
    # Resistor, Capacitor, Inductor, Switch share standard ("a", "b") pins.
    return {"a": (-2.0, 0.0), "b": (2.0, 0.0)}


def get_terminal_pixel_positions(
    component: Component,
) -> dict[str, tuple[float, float]]:
    """Return absolute Canvas (x, y) pixel positions for all terminals."""
    cx = component.grid_x * GRID_SIZE
    cy = component.grid_y * GRID_SIZE
    positions: dict[str, tuple[float, float]] = {}

    for name, (dx, dy) in get_terminal_local_offsets(component).items():
        rx, ry = rotate_offset(dx, dy, component.rotation)
        positions[name] = (cx + rx * GRID_SIZE, cy + ry * GRID_SIZE)
    return positions


def _to_canvas(
    component: Component, local_x: float, local_y: float
) -> tuple[float, float]:
    """Convert local grid units (relative to component center) to Canvas pixels."""
    rx, ry = rotate_offset(local_x, local_y, component.rotation)
    return (
        component.grid_x * GRID_SIZE + rx * GRID_SIZE,
        component.grid_y * GRID_SIZE + ry * GRID_SIZE,
    )


def _draw_polyline(
    canvas: tk.Canvas,
    component: Component,
    points: list[tuple[float, float]],
    color: str,
    width: int = 2,
) -> None:
    """Draw a rotated polyline defined in local grid coordinates."""
    coords: list[float] = []
    for lx, ly in points:
        px, py = _to_canvas(component, lx, ly)
        coords.extend((px, py))
    canvas.create_line(*coords, fill=color, width=width, capstyle=tk.ROUND, joinstyle=tk.ROUND)


def _draw_polygon(
    canvas: tk.Canvas,
    component: Component,
    points: list[tuple[float, float]],
    outline: str,
    fill: str = "",
    width: int = 2,
) -> None:
    """Draw a rotated polygon defined in local grid coordinates."""
    coords: list[float] = []
    for lx, ly in points:
        px, py = _to_canvas(component, lx, ly)
        coords.extend((px, py))
    canvas.create_polygon(*coords, outline=outline, fill=fill, width=width)


def _short_value_label(component: Component) -> str:
    """Return a compact schematic annotation shown beside the component."""
    if isinstance(component, Resistor):
        r = component.resistance
        if r >= 1e6:
            return f"{r / 1e6:g} MΩ"
        if r >= 1e3:
            return f"{r / 1e3:g} kΩ"
        return f"{r:g} Ω"
    if isinstance(component, Capacitor):
        c = component.capacitance
        if c >= 1e-3:
            return f"{c * 1e3:g} mF"
        if c >= 1e-6:
            return f"{c * 1e6:g} µF"
        return f"{c * 1e9:g} nF"
    if isinstance(component, Inductor):
        ind = component.inductance
        if ind >= 1.0:
            return f"{ind:g} H"
        if ind >= 1e-3:
            return f"{ind * 1e3:g} mH"
        return f"{ind * 1e6:g} µH"
    if isinstance(component, DCVoltageSource):
        return f"{component.voltage:g} V"
    if isinstance(component, Switch):
        return "CLOSED" if component.is_closed else "OPEN"
    if isinstance(component, LED):
        return f"{component.color.capitalize()} ({component.forward_voltage:g}V)"
    if isinstance(component, Diode):
        return f"{component.diode_type[:2].upper()} ({component.forward_voltage:g}V)"
    if isinstance(component, Ground):
        return "0 V"
    return ""


def draw_component(
    canvas: tk.Canvas,
    component: Component,
    is_selected: bool = False,
    active_pin: tuple[str, str] | None = None,
) -> None:
    """Render a component's schematic symbol, terminal pins, and text labels."""
    stroke = COLOR_SELECTED if is_selected else COLOR_COMPONENT
    cx = component.grid_x * GRID_SIZE
    cy = component.grid_y * GRID_SIZE

    # Selection highlight box.
    if is_selected:
        if isinstance(component, Ground):
            canvas.create_rectangle(
                cx - 28,
                cy - 36,
                cx + 28,
                cy + 28,
                outline=COLOR_SELECTED,
                dash=(4, 3),
                width=1,
            )
        else:
            is_vertical = component.rotation in (90, 270)
            half_w = 26 if is_vertical else 66
            half_h = 66 if is_vertical else 26
            canvas.create_rectangle(
                cx - half_w,
                cy - half_h,
                cx + half_w,
                cy + half_h,
                outline=COLOR_SELECTED,
                dash=(4, 3),
                width=1,
            )

    # Dispatch schematic drawing (check LED before Diode since LED inherits Diode).
    if isinstance(component, Resistor):
        _draw_resistor(canvas, component, stroke)
    elif isinstance(component, Capacitor):
        _draw_capacitor(canvas, component, stroke)
    elif isinstance(component, Inductor):
        _draw_inductor(canvas, component, stroke)
    elif isinstance(component, DCVoltageSource):
        _draw_dc_source(canvas, component, stroke)
    elif isinstance(component, Ground):
        _draw_ground(canvas, component, stroke)
    elif isinstance(component, Switch):
        _draw_switch(canvas, component, stroke)
    elif isinstance(component, LED):
        _draw_led(canvas, component, stroke)
    elif isinstance(component, Diode):
        _draw_diode(canvas, component, stroke)

    # Draw terminal pin circles.
    for term_name, (px, py) in get_terminal_pixel_positions(component).items():
        term = component.get_terminal(term_name)
        is_active = active_pin == (component.component_id, term_name)
        if is_active:
            pin_fill = COLOR_PIN_ACTIVE
            radius = 6
        elif term.node_id == "GND":
            pin_fill = COLOR_PIN_GROUND
            radius = 5
        elif term.node_id is not None:
            pin_fill = COLOR_PIN_CONNECTED
            radius = 5
        else:
            pin_fill = COLOR_PIN_IDLE
            radius = 4

        canvas.create_oval(
            px - radius,
            py - radius,
            px + radius,
            py + radius,
            fill=pin_fill,
            outline="#0f172a",
            width=1,
        )

    # Draw component ID and value label neatly outside the symbol.
    value_text = _short_value_label(component)
    if isinstance(component, Ground):
        label_x, label_y = cx, cy + 28
        canvas.create_text(
            label_x,
            label_y,
            text=component.component_id,
            fill=COLOR_LABEL,
            font=("TkDefaultFont", 9, "bold"),
        )
    elif component.rotation in (90, 270):
        canvas.create_text(
            cx + 28,
            cy - 7,
            text=component.component_id,
            fill=COLOR_LABEL,
            font=("TkDefaultFont", 9, "bold"),
            anchor="w",
        )
        canvas.create_text(
            cx + 28,
            cy + 9,
            text=value_text,
            fill=COLOR_SUBLABEL,
            font=("TkDefaultFont", 8),
            anchor="w",
        )
    else:
        canvas.create_text(
            cx,
            cy - 26,
            text=component.component_id,
            fill=COLOR_LABEL,
            font=("TkDefaultFont", 9, "bold"),
        )
        canvas.create_text(
            cx,
            cy + 26,
            text=value_text,
            fill=COLOR_SUBLABEL,
            font=("TkDefaultFont", 8),
        )


def _draw_resistor(canvas: tk.Canvas, comp: Resistor, color: str) -> None:
    """IEEE zigzag resistor symbol."""
    points = [
        (-2.0, 0.0),
        (-1.05, 0.0),
        (-0.85, -0.4),
        (-0.5, 0.4),
        (-0.15, -0.4),
        (0.2, 0.4),
        (0.55, -0.4),
        (0.85, 0.4),
        (1.05, 0.0),
        (2.0, 0.0),
    ]
    _draw_polyline(canvas, comp, points, color, width=2)


def _draw_capacitor(canvas: tk.Canvas, comp: Capacitor, color: str) -> None:
    """Parallel-plate capacitor symbol."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.22, 0.0)], color, width=2)
    _draw_polyline(canvas, comp, [(-0.22, -0.6), (-0.22, 0.6)], color, width=3)
    _draw_polyline(canvas, comp, [(0.22, -0.6), (0.22, 0.6)], color, width=3)
    _draw_polyline(canvas, comp, [(0.22, 0.0), (2.0, 0.0)], color, width=2)


def _draw_inductor(canvas: tk.Canvas, comp: Inductor, color: str) -> None:
    """Four-coil inductor symbol constructed from smooth polygonal loops."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-1.2, 0.0)], color, width=2)
    _draw_polyline(canvas, comp, [(1.2, 0.0), (2.0, 0.0)], color, width=2)

    coil_points: list[tuple[float, float]] = [(-1.2, 0.0)]
    for i in range(4):
        x0 = -1.2 + i * 0.6
        coil_points.extend(
            [
                (x0 + 0.08, -0.35),
                (x0 + 0.3, -0.48),
                (x0 + 0.52, -0.35),
                (x0 + 0.6, 0.0),
            ]
        )
    _draw_polyline(canvas, comp, coil_points, color, width=2)


def _draw_dc_source(canvas: tk.Canvas, comp: DCVoltageSource, color: str) -> None:
    """DC battery / voltage source with long (+) and short thick (-) plates."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.28, 0.0)], color, width=2)
    _draw_polyline(canvas, comp, [(-0.28, -0.7), (-0.28, 0.7)], color, width=2)
    _draw_polyline(canvas, comp, [(0.28, -0.35), (0.28, 0.35)], color, width=4)
    _draw_polyline(canvas, comp, [(0.28, 0.0), (2.0, 0.0)], color, width=2)

    # Polarity markers '+' near pos terminal and '-' near neg terminal.
    px, py = _to_canvas(comp, -0.75, -0.45)
    nx, ny = _to_canvas(comp, 0.75, -0.45)
    canvas.create_text(px, py, text="+", fill="#f87171", font=("TkDefaultFont", 10, "bold"))
    canvas.create_text(nx, ny, text="-", fill="#60a5fa", font=("TkDefaultFont", 11, "bold"))


def _draw_ground(canvas: tk.Canvas, comp: Ground, color: str) -> None:
    """Earth ground reference symbol."""
    gnd_color = COLOR_SELECTED if color == COLOR_SELECTED else COLOR_PIN_GROUND
    _draw_polyline(canvas, comp, [(0.0, -1.0), (0.0, 0.0)], gnd_color, width=2)
    _draw_polyline(canvas, comp, [(-0.65, 0.0), (0.65, 0.0)], gnd_color, width=3)
    _draw_polyline(canvas, comp, [(-0.42, 0.28), (0.42, 0.28)], gnd_color, width=2)
    _draw_polyline(canvas, comp, [(-0.2, 0.56), (0.2, 0.56)], gnd_color, width=2)


def _draw_switch(canvas: tk.Canvas, comp: Switch, color: str) -> None:
    """SPST switch showing either an open angled lever or a closed contact."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.75, 0.0)], color, width=2)
    _draw_polyline(canvas, comp, [(0.75, 0.0), (2.0, 0.0)], color, width=2)

    # Contact dots.
    for lx in (-0.75, 0.75):
        px, py = _to_canvas(comp, lx, 0.0)
        canvas.create_oval(px - 3, py - 3, px + 3, py + 3, fill=color, outline=color)

    if comp.is_closed:
        _draw_polyline(canvas, comp, [(-0.75, 0.0), (0.75, 0.0)], "#22c55e", width=3)
    else:
        _draw_polyline(canvas, comp, [(-0.75, 0.0), (0.65, -0.58)], color, width=2)


def _draw_diode(canvas: tk.Canvas, comp: Diode, color: str) -> None:
    """Standard diode triangle (anode -> cathode) and cathode bar."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.45, 0.0)], color, width=2)
    _draw_polyline(canvas, comp, [(0.45, 0.0), (2.0, 0.0)], color, width=2)
    _draw_polygon(
        canvas,
        comp,
        [(-0.45, -0.5), (-0.45, 0.5), (0.45, 0.0)],
        outline=color,
        fill="#1e293b",
        width=2,
    )
    _draw_polyline(canvas, comp, [(0.45, -0.52), (0.45, 0.52)], color, width=3)


def _draw_led(canvas: tk.Canvas, comp: LED, color: str) -> None:
    """LED symbol with light-emission arrows and state-aware color fill."""
    led_tint = LED_COLOR_MAP.get(comp.color, "#ef4444")
    is_lit = comp.state in ("LIT", "DIM", "OVERCURRENT")

    if is_lit:
        cx = comp.grid_x * GRID_SIZE
        cy = comp.grid_y * GRID_SIZE
        halo_color = "#dc2626" if comp.state == "OVERCURRENT" else led_tint
        canvas.create_oval(
            cx - 24,
            cy - 24,
            cx + 24,
            cy + 24,
            outline=halo_color,
            width=2,
            dash=(3, 2) if comp.state == "OVERCURRENT" else (),
        )

    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.45, 0.0)], color, width=2)
    _draw_polyline(canvas, comp, [(0.45, 0.0), (2.0, 0.0)], color, width=2)
    _draw_polygon(
        canvas,
        comp,
        [(-0.45, -0.5), (-0.45, 0.5), (0.45, 0.0)],
        outline=color,
        fill=led_tint if is_lit else "#1e293b",
        width=2,
    )
    _draw_polyline(canvas, comp, [(0.45, -0.52), (0.45, 0.52)], color, width=3)

    # Two small diagonal arrows representing light emission.
    arrow_color = led_tint if is_lit else COLOR_SUBLABEL
    _draw_polyline(canvas, comp, [(0.05, -0.55), (0.45, -0.95)], arrow_color, width=2)
    _draw_polyline(canvas, comp, [(0.42, -0.55), (0.82, -0.95)], arrow_color, width=2)
