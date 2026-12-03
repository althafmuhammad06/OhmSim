"""2D schematic symbol geometry, terminal pin layouts, and Canvas renderers."""

import tkinter as tk

from circuit_sim.gui.viewport import BASE_GRID_SIZE, DEFAULT_VIEWPORT, Viewport
from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
    Component,
    DCVoltageSource,
    Diode,
    Ground,
    Inductor,
    Lamp,
    LED,
    Resistor,
    Switch,
)

GRID_SIZE: int = int(BASE_GRID_SIZE)  # Default 100% pixels per grid unit.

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
    if isinstance(component, (DCVoltageSource, ACVoltageSource)):
        return {"pos": (-2.0, 0.0), "neg": (2.0, 0.0)}
    if isinstance(component, Diode):  # Covers both Diode and LED.
        return {"anode": (-2.0, 0.0), "cathode": (2.0, 0.0)}
    # Resistor, Lamp, Capacitor, Inductor, Switch share standard ("a", "b") pins.
    return {"a": (-2.0, 0.0), "b": (2.0, 0.0)}


def get_terminal_world_positions(
    component: Component,
) -> dict[str, tuple[float, float]]:
    """Return world grid coordinates (wx, wy) for all terminals of a component."""
    positions: dict[str, tuple[float, float]] = {}
    for name, (dx, dy) in get_terminal_local_offsets(component).items():
        rx, ry = rotate_offset(dx, dy, component.rotation)
        positions[name] = (component.grid_x + rx, component.grid_y + ry)
    return positions


def get_terminal_pixel_positions(
    component: Component,
    viewport: Viewport | None = None,
) -> dict[str, tuple[float, float]]:
    """Return Canvas screen pixel positions for all terminals under `viewport`."""
    vp = viewport or DEFAULT_VIEWPORT
    return {
        name: vp.world_to_screen(wx, wy)
        for name, (wx, wy) in get_terminal_world_positions(component).items()
    }


def _to_canvas(
    component: Component, local_x: float, local_y: float, viewport: Viewport
) -> tuple[float, float]:
    """Convert local grid units (relative to component center) to screen pixels."""
    rx, ry = rotate_offset(local_x, local_y, component.rotation)
    return viewport.world_to_screen(component.grid_x + rx, component.grid_y + ry)


def _scaled_width(base_width: float, viewport: Viewport) -> float:
    return max(1.0, base_width * viewport.zoom)


def _scaled_font(base_size: int, viewport: Viewport, bold: bool = False) -> tuple:
    size = max(6, round(base_size * viewport.zoom))
    return ("TkDefaultFont", size, "bold") if bold else ("TkDefaultFont", size)


def _draw_polyline(
    canvas: tk.Canvas,
    component: Component,
    points: list[tuple[float, float]],
    color: str,
    viewport: Viewport,
    width: float = 2.0,
) -> None:
    """Draw a rotated polyline defined in local grid coordinates."""
    coords: list[float] = []
    for lx, ly in points:
        px, py = _to_canvas(component, lx, ly, viewport)
        coords.extend((px, py))
    canvas.create_line(
        *coords,
        fill=color,
        width=_scaled_width(width, viewport),
        capstyle=tk.ROUND,
        joinstyle=tk.ROUND,
    )


def _draw_polygon(
    canvas: tk.Canvas,
    component: Component,
    points: list[tuple[float, float]],
    outline: str,
    viewport: Viewport,
    fill: str = "",
    width: float = 2.0,
) -> None:
    """Draw a rotated polygon defined in local grid coordinates."""
    coords: list[float] = []
    for lx, ly in points:
        px, py = _to_canvas(component, lx, ly, viewport)
        coords.extend((px, py))
    canvas.create_polygon(
        *coords,
        outline=outline,
        fill=fill,
        width=_scaled_width(width, viewport),
    )


def _short_value_label(component: Component) -> str:
    """Return a compact schematic annotation shown beside the component."""
    if isinstance(component, Lamp):
        return f"{component.rated_voltage:g}V · {component.rated_power:g}W"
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
    if isinstance(component, ACVoltageSource):
        freq = component.frequency
        freq_str = f"{freq / 1e3:g}kHz" if freq >= 1e3 else f"{freq:g}Hz"
        return f"{component.amplitude:g}Vp · {freq_str}"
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
    viewport: Viewport | None = None,
) -> None:
    """Render a component's schematic symbol, terminal pins, and text labels."""
    vp = viewport or DEFAULT_VIEWPORT
    stroke = COLOR_SELECTED if is_selected else COLOR_COMPONENT
    cx, cy = vp.world_to_screen(component.grid_x, component.grid_y)
    zoom = vp.zoom

    # Selection highlight box.
    if is_selected:
        if isinstance(component, Ground):
            canvas.create_rectangle(
                cx - 28 * zoom,
                cy - 36 * zoom,
                cx + 28 * zoom,
                cy + 28 * zoom,
                outline=COLOR_SELECTED,
                dash=(4, 3),
                width=1,
            )
        else:
            is_vertical = component.rotation in (90, 270)
            half_w = (26 if is_vertical else 66) * zoom
            half_h = (66 if is_vertical else 26) * zoom
            canvas.create_rectangle(
                cx - half_w,
                cy - half_h,
                cx + half_w,
                cy + half_h,
                outline=COLOR_SELECTED,
                dash=(4, 3),
                width=1,
            )

    # Dispatch schematic drawing (check subclasses Lamp and LED before base classes).
    if isinstance(component, Lamp):
        _draw_lamp(canvas, component, stroke, vp)
    elif isinstance(component, Resistor):
        _draw_resistor(canvas, component, stroke, vp)
    elif isinstance(component, Capacitor):
        _draw_capacitor(canvas, component, stroke, vp)
    elif isinstance(component, Inductor):
        _draw_inductor(canvas, component, stroke, vp)
    elif isinstance(component, DCVoltageSource):
        _draw_dc_source(canvas, component, stroke, vp)
    elif isinstance(component, ACVoltageSource):
        _draw_ac_source(canvas, component, stroke, vp)
    elif isinstance(component, Ground):
        _draw_ground(canvas, component, stroke, vp)
    elif isinstance(component, Switch):
        _draw_switch(canvas, component, stroke, vp)
    elif isinstance(component, LED):
        _draw_led(canvas, component, stroke, vp)
    elif isinstance(component, Diode):
        _draw_diode(canvas, component, stroke, vp)

    # Draw terminal pin circles.
    for term_name, (px, py) in get_terminal_pixel_positions(component, vp).items():
        term = component.get_terminal(term_name)
        is_active = active_pin == (component.component_id, term_name)
        if is_active:
            pin_fill = COLOR_PIN_ACTIVE
            radius = max(3.5, 6.0 * zoom)
        elif term.node_id == "GND":
            pin_fill = COLOR_PIN_GROUND
            radius = max(3.0, 5.0 * zoom)
        elif term.node_id is not None:
            pin_fill = COLOR_PIN_CONNECTED
            radius = max(3.0, 5.0 * zoom)
        else:
            pin_fill = COLOR_PIN_IDLE
            radius = max(2.5, 4.0 * zoom)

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
        canvas.create_text(
            cx,
            cy + 28 * zoom,
            text=component.component_id,
            fill=COLOR_LABEL,
            font=_scaled_font(9, vp, bold=True),
        )
    elif component.rotation in (90, 270):
        canvas.create_text(
            cx + 28 * zoom,
            cy - 7 * zoom,
            text=component.component_id,
            fill=COLOR_LABEL,
            font=_scaled_font(9, vp, bold=True),
            anchor="w",
        )
        canvas.create_text(
            cx + 28 * zoom,
            cy + 9 * zoom,
            text=value_text,
            fill=COLOR_SUBLABEL,
            font=_scaled_font(8, vp),
            anchor="w",
        )
    else:
        canvas.create_text(
            cx,
            cy - 28 * zoom,
            text=component.component_id,
            fill=COLOR_LABEL,
            font=_scaled_font(9, vp, bold=True),
        )
        canvas.create_text(
            cx,
            cy + 28 * zoom,
            text=value_text,
            fill=COLOR_SUBLABEL,
            font=_scaled_font(8, vp),
        )


def _draw_resistor(
    canvas: tk.Canvas, comp: Resistor, color: str, vp: Viewport
) -> None:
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
    _draw_polyline(canvas, comp, points, color, vp, width=2.0)


def _draw_lamp(
    canvas: tk.Canvas, comp: Lamp, color: str, vp: Viewport
) -> None:
    """Standard circle-with-X incandescent lamp symbol with state-based warm glow."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.65, 0.0)], color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(0.65, 0.0), (2.0, 0.0)], color, vp, width=2.0)

    cx, cy = vp.world_to_screen(comp.grid_x, comp.grid_y)
    radius = 0.65 * vp.effective_grid_size

    state = comp.state
    if state == "OVERLOAD":
        bulb_fill = "#fef08a"
        filament_color = "#dc2626"
        halo_r = radius * 1.45
        canvas.create_oval(
            cx - halo_r,
            cy - halo_r,
            cx + halo_r,
            cy + halo_r,
            outline="#ef4444",
            width=_scaled_width(2.0, vp),
            dash=(3, 2),
        )
    elif state == "LIT":
        bulb_fill = "#facc15"
        filament_color = "#713f12"
        halo_scale = min(1.5, 1.25 + 0.2 * min(comp.brightness, 1.2))
        halo_r = radius * halo_scale
        canvas.create_oval(
            cx - halo_r,
            cy - halo_r,
            cx + halo_r,
            cy + halo_r,
            outline="#fde047",
            width=_scaled_width(2.0, vp),
        )
    elif state == "DIM":
        bulb_fill = "#78350f"
        filament_color = "#fbbf24"
        halo_r = radius * 1.22
        canvas.create_oval(
            cx - halo_r,
            cy - halo_r,
            cx + halo_r,
            cy + halo_r,
            outline="#d97706",
            width=_scaled_width(1.5, vp),
        )
    else:
        bulb_fill = "#1e293b"
        filament_color = color

    canvas.create_oval(
        cx - radius,
        cy - radius,
        cx + radius,
        cy + radius,
        fill=bulb_fill,
        outline=color,
        width=_scaled_width(2.0, vp),
    )

    # Crossed filament X inside the glass envelope.
    diag = radius * 0.66
    canvas.create_line(
        cx - diag,
        cy - diag,
        cx + diag,
        cy + diag,
        fill=filament_color,
        width=_scaled_width(2.0, vp),
        capstyle=tk.ROUND,
    )
    canvas.create_line(
        cx - diag,
        cy + diag,
        cx + diag,
        cy - diag,
        fill=filament_color,
        width=_scaled_width(2.0, vp),
        capstyle=tk.ROUND,
    )


def _draw_capacitor(
    canvas: tk.Canvas, comp: Capacitor, color: str, vp: Viewport
) -> None:
    """Parallel-plate capacitor symbol."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.22, 0.0)], color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(-0.22, -0.6), (-0.22, 0.6)], color, vp, width=3.0)
    _draw_polyline(canvas, comp, [(0.22, -0.6), (0.22, 0.6)], color, vp, width=3.0)
    _draw_polyline(canvas, comp, [(0.22, 0.0), (2.0, 0.0)], color, vp, width=2.0)


def _draw_inductor(
    canvas: tk.Canvas, comp: Inductor, color: str, vp: Viewport
) -> None:
    """Four-coil inductor symbol constructed from smooth polygonal loops."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-1.2, 0.0)], color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(1.2, 0.0), (2.0, 0.0)], color, vp, width=2.0)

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
    _draw_polyline(canvas, comp, coil_points, color, vp, width=2.0)


def _draw_dc_source(
    canvas: tk.Canvas, comp: DCVoltageSource, color: str, vp: Viewport
) -> None:
    """DC battery / voltage source with long (+) and short thick (-) plates."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.28, 0.0)], color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(-0.28, -0.7), (-0.28, 0.7)], color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(0.28, -0.35), (0.28, 0.35)], color, vp, width=4.0)
    _draw_polyline(canvas, comp, [(0.28, 0.0), (2.0, 0.0)], color, vp, width=2.0)

    px, py = _to_canvas(comp, -0.75, -0.45, vp)
    nx, ny = _to_canvas(comp, 0.75, -0.45, vp)
    canvas.create_text(
        px, py, text="+", fill="#f87171", font=_scaled_font(10, vp, bold=True)
    )
    canvas.create_text(
        nx, ny, text="-", fill="#60a5fa", font=_scaled_font(11, vp, bold=True)
    )


def _draw_ac_source(
    canvas: tk.Canvas, comp: ACVoltageSource, color: str, vp: Viewport
) -> None:
    """Circular AC voltage source displaying a mini waveform glyph inside."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.68, 0.0)], color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(0.68, 0.0), (2.0, 0.0)], color, vp, width=2.0)

    cx, cy = vp.world_to_screen(comp.grid_x, comp.grid_y)
    radius = 0.68 * vp.effective_grid_size
    canvas.create_oval(
        cx - radius,
        cy - radius,
        cx + radius,
        cy + radius,
        fill="#1e293b",
        outline=color,
        width=_scaled_width(2.0, vp),
    )

    px, py = _to_canvas(comp, -1.05, -0.42, vp)
    nx, ny = _to_canvas(comp, 1.05, -0.42, vp)
    canvas.create_text(
        px, py, text="+", fill="#f87171", font=_scaled_font(9, vp, bold=True)
    )
    canvas.create_text(
        nx, ny, text="-", fill="#60a5fa", font=_scaled_font(10, vp, bold=True)
    )

    glyph_scale = radius * 0.58
    if comp.waveform == "square":
        rel_pts = [
            (-1.0, 0.0),
            (-1.0, -0.65),
            (0.0, -0.65),
            (0.0, 0.65),
            (1.0, 0.65),
            (1.0, 0.0),
        ]
    elif comp.waveform == "sawtooth":
        rel_pts = [
            (-1.0, 0.55),
            (0.0, -0.6),
            (0.0, 0.55),
            (1.0, -0.6),
        ]
    elif comp.waveform == "triangle":
        rel_pts = [
            (-1.0, 0.0),
            (-0.5, -0.65),
            (0.5, 0.65),
            (1.0, 0.0),
        ]
    else:
        rel_pts = [
            (-1.0, 0.0),
            (-0.75, -0.52),
            (-0.5, -0.7),
            (-0.25, -0.52),
            (0.0, 0.0),
            (0.25, 0.52),
            (0.5, 0.7),
            (0.75, 0.52),
            (1.0, 0.0),
        ]

    coords: list[float] = []
    for gx, gy in rel_pts:
        coords.extend((cx + gx * glyph_scale, cy + gy * glyph_scale))
    canvas.create_line(
        *coords,
        fill="#38bdf8",
        width=_scaled_width(2.0, vp),
        capstyle=tk.ROUND,
        joinstyle=tk.ROUND,
    )


def _draw_ground(
    canvas: tk.Canvas, comp: Ground, color: str, vp: Viewport
) -> None:
    """Earth ground reference symbol."""
    gnd_color = COLOR_SELECTED if color == COLOR_SELECTED else COLOR_PIN_GROUND
    _draw_polyline(canvas, comp, [(0.0, -1.0), (0.0, 0.0)], gnd_color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(-0.65, 0.0), (0.65, 0.0)], gnd_color, vp, width=3.0)
    _draw_polyline(canvas, comp, [(-0.42, 0.28), (0.42, 0.28)], gnd_color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(-0.2, 0.56), (0.2, 0.56)], gnd_color, vp, width=2.0)


def _draw_switch(
    canvas: tk.Canvas, comp: Switch, color: str, vp: Viewport
) -> None:
    """SPST switch showing either an open angled lever or a closed contact."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.75, 0.0)], color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(0.75, 0.0), (2.0, 0.0)], color, vp, width=2.0)

    dot_r = max(2.0, 3.0 * vp.zoom)
    for lx in (-0.75, 0.75):
        px, py = _to_canvas(comp, lx, 0.0, vp)
        canvas.create_oval(
            px - dot_r, py - dot_r, px + dot_r, py + dot_r, fill=color, outline=color
        )

    if comp.is_closed:
        _draw_polyline(
            canvas, comp, [(-0.75, 0.0), (0.75, 0.0)], "#22c55e", vp, width=3.0
        )
    else:
        _draw_polyline(
            canvas, comp, [(-0.75, 0.0), (0.65, -0.58)], color, vp, width=2.0
        )


def _draw_diode(
    canvas: tk.Canvas, comp: Diode, color: str, vp: Viewport
) -> None:
    """Standard diode triangle (anode -> cathode) and cathode bar."""
    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.45, 0.0)], color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(0.45, 0.0), (2.0, 0.0)], color, vp, width=2.0)
    _draw_polygon(
        canvas,
        comp,
        [(-0.45, -0.5), (-0.45, 0.5), (0.45, 0.0)],
        outline=color,
        viewport=vp,
        fill="#1e293b",
        width=2.0,
    )
    _draw_polyline(canvas, comp, [(0.45, -0.52), (0.45, 0.52)], color, vp, width=3.0)


def _draw_led(
    canvas: tk.Canvas, comp: LED, color: str, vp: Viewport
) -> None:
    """LED symbol with light-emission arrows and state-aware color fill."""
    led_tint = LED_COLOR_MAP.get(comp.color, "#ef4444")
    is_lit = comp.state in ("LIT", "DIM", "OVERCURRENT")

    if is_lit:
        cx, cy = vp.world_to_screen(comp.grid_x, comp.grid_y)
        halo_r = 24.0 * vp.zoom
        halo_color = "#dc2626" if comp.state == "OVERCURRENT" else led_tint
        canvas.create_oval(
            cx - halo_r,
            cy - halo_r,
            cx + halo_r,
            cy + halo_r,
            outline=halo_color,
            width=_scaled_width(2.0, vp),
            dash=(3, 2) if comp.state == "OVERCURRENT" else (),
        )

    _draw_polyline(canvas, comp, [(-2.0, 0.0), (-0.45, 0.0)], color, vp, width=2.0)
    _draw_polyline(canvas, comp, [(0.45, 0.0), (2.0, 0.0)], color, vp, width=2.0)
    _draw_polygon(
        canvas,
        comp,
        [(-0.45, -0.5), (-0.45, 0.5), (0.45, 0.0)],
        outline=color,
        viewport=vp,
        fill=led_tint if is_lit else "#1e293b",
        width=2.0,
    )
    _draw_polyline(canvas, comp, [(0.45, -0.52), (0.45, 0.52)], color, vp, width=3.0)

    arrow_color = led_tint if is_lit else COLOR_SUBLABEL
    _draw_polyline(
        canvas, comp, [(0.05, -0.55), (0.45, -0.95)], arrow_color, vp, width=2.0
    )
    _draw_polyline(
        canvas, comp, [(0.42, -0.55), (0.82, -0.95)], arrow_color, vp, width=2.0
    )
