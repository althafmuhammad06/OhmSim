"""Collapsible 2-channel digital oscilloscope widget built on tkinter.Canvas."""

from collections.abc import Callable
from dataclasses import dataclass
import math
import tkinter as tk

import customtkinter as ctk
import numpy as np

from circuit_sim.engine import SimulationResult, TransientResult, format_engineering
from circuit_sim.models import Circuit

NONE_NODE = "(off)"

# Visual palette tuned for dark oscilloscope CRT clarity.
SCOPE_BG = "#090f1d"
SCOPE_GRID_MINOR = "#172338"
SCOPE_GRID_AXIS = "#334155"
SCOPE_CURSOR_COLOR = "#94a3b8"
CH1_COLOR = "#facc15"  # Yellow
CH2_COLOR = "#22d3ee"  # Cyan

NUM_DIV_X: int = 10
NUM_DIV_Y: int = 8  # +4 div top to -4 div bottom, 0 V centered.

TIME_PER_DIV_OPTIONS: list[tuple[str, float]] = [
    ("0.1 ms", 1e-4),
    ("0.2 ms", 2e-4),
    ("0.5 ms", 5e-4),
    ("1 ms", 1e-3),
    ("2 ms", 2e-3),
    ("5 ms", 5e-3),
    ("10 ms", 1e-2),
    ("20 ms", 2e-2),
    ("50 ms", 5e-2),
]

VOLTS_PER_DIV_OPTIONS: list[tuple[str, float]] = [
    ("0.5 V", 0.5),
    ("1 V", 1.0),
    ("2 V", 2.0),
    ("5 V", 5.0),
    ("10 V", 10.0),
    ("20 V", 20.0),
]


@dataclass(frozen=True)
class ChannelStats:
    """Summary metrics computed over the steady-state portion of a channel trace."""

    v_min: float
    v_max: float
    v_pp: float
    v_rms: float
    v_avg: float


def extract_channel_waveform(
    result: SimulationResult | None,
    node_id: str | None,
    fallback_duration: float = 0.05,
) -> tuple[np.ndarray, np.ndarray, int] | None:
    """Return (times, voltages, steady_start_idx) for `node_id`, supporting AC & DC."""
    if result is None or not result.converged or not node_id:
        return None

    if isinstance(result, TransientResult):
        if node_id not in result.node_waveforms or len(result.times) < 2:
            return None
        return (result.times, result.node_waveforms[node_id], result.steady_start_index)

    # Pure DC fallback: synthesize a clean flat trace at the solved DC node voltage.
    if node_id not in result.node_voltages:
        return None
    v_dc = result.node_voltages[node_id]
    times = np.array([0.0, fallback_duration], dtype=float)
    voltages = np.array([v_dc, v_dc], dtype=float)
    return (times, voltages, 0)


def compute_channel_stats(
    voltages: np.ndarray, steady_start_index: int = 0
) -> ChannelStats:
    """Calculate Vmin, Vmax, Vpp, Vrms, and Vavg over the steady-state window."""
    window = voltages[steady_start_index:] if steady_start_index < len(voltages) else voltages
    if len(window) == 0:
        return ChannelStats(0.0, 0.0, 0.0, 0.0, 0.0)
    v_min = float(np.min(window))
    v_max = float(np.max(window))
    v_rms = float(np.sqrt(np.mean(window**2)))
    v_avg = float(np.mean(window))
    return ChannelStats(
        v_min=v_min,
        v_max=v_max,
        v_pp=v_max - v_min,
        v_rms=0.0 if abs(v_rms) < 1e-12 else v_rms,
        v_avg=0.0 if abs(v_avg) < 1e-12 else v_avg,
    )


def find_trigger_start_time(
    times: np.ndarray,
    trigger_wave: np.ndarray | None,
    window_duration: float,
    auto_trigger: bool = True,
) -> float:
    """Return the window start time t0 for displaying `window_duration` seconds.

    In Auto trigger mode, searches for the latest rising midpoint crossing that
    still leaves a full `window_duration` of samples available so periodic waves
    lock steadily on the left edge of the graticule.
    """
    if len(times) < 2:
        return 0.0

    t_end = float(times[-1])
    if not auto_trigger or t_end <= window_duration:
        return 0.0

    max_start_t = t_end - window_duration
    if trigger_wave is None or len(trigger_wave) != len(times):
        return max(0.0, max_start_t)

    # Compute midpoint level from the second half (settled region).
    settled = trigger_wave[len(trigger_wave) // 2 :]
    v_low = float(np.min(settled))
    v_high = float(np.max(settled))
    if (v_high - v_low) < 1e-4:
        return max(0.0, max_start_t)

    level = 0.5 * (v_low + v_high)
    max_idx = int(np.searchsorted(times, max_start_t, side="right")) - 1
    max_idx = max(0, min(max_idx, len(times) - 2))

    # Walk backward from max_idx so we pick a steady-state rising crossing.
    for idx in range(max_idx, -1, -1):
        v0 = float(trigger_wave[idx])
        v1 = float(trigger_wave[idx + 1])
        if v0 < level <= v1:
            frac = (level - v0) / (v1 - v0) if v1 != v0 else 0.0
            return float(times[idx] + frac * (times[idx + 1] - times[idx]))

    return max(0.0, max_start_t)


def choose_auto_scales(
    times: np.ndarray | None,
    waves: list[np.ndarray],
) -> tuple[str, str]:
    """Select clean (time_div_label, volts_div_label) presets for the active traces."""
    # Choose Time/div so ~2–3 cycles (half of a 5-cycle capture) fill 10 divisions.
    time_label = "5 ms"
    if times is not None and len(times) >= 2 and float(times[-1]) > 0.0:
        total_t = float(times[-1])
        target_div_t = (total_t * 0.5) / NUM_DIV_X
        time_label = TIME_PER_DIV_OPTIONS[-1][0]
        for label, val in TIME_PER_DIV_OPTIONS:
            if val >= target_div_t * 0.85:
                time_label = label
                break

    # Choose V/div so the peak amplitude fits comfortably inside +/-3.4 divisions.
    max_abs = 0.0
    for wave in waves:
        if len(wave) > 0:
            max_abs = max(max_abs, float(np.max(np.abs(wave))))

    volts_label = "5 V"
    if max_abs > 1e-6:
        target_div_v = max_abs / 3.4
        volts_label = VOLTS_PER_DIV_OPTIONS[-1][0]
        for label, val in VOLTS_PER_DIV_OPTIONS:
            if val >= target_div_v:
                volts_label = label
                break

    return (time_label, volts_label)


class OscilloscopePanel(ctk.CTkFrame):
    """Collapsible 2-channel voltage-vs-time oscilloscope docked under the canvas."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        on_request_pick: Callable[[str], None],
        on_probes_changed: Callable[[], None],
        on_close: Callable[[], None],
    ) -> None:
        super().__init__(master, height=225, corner_radius=8, fg_color="#1e293b")
        self.grid_propagate(False)

        self._on_request_pick = on_request_pick
        self._on_probes_changed = on_probes_changed
        self._on_close = on_close

        self._circuit: Circuit | None = None
        self._sim_result: SimulationResult | None = None

        self.ch1_node: str | None = None
        self.ch2_node: str | None = None
        self._ch1_enabled = ctk.BooleanVar(value=True)
        self._ch2_enabled = ctk.BooleanVar(value=True)
        self._auto_trigger = True

        self._time_div_map = dict(TIME_PER_DIV_OPTIONS)
        self._volts_div_map = dict(VOLTS_PER_DIV_OPTIONS)
        self._time_per_div: float = self._time_div_map["5 ms"]
        self._volts_per_div: float = self._volts_div_map["5 V"]

        # Interactive cursor state.
        self._cursor_x: float | None = None
        self._last_t_start: float = 0.0
        self._last_ch1_data: tuple[np.ndarray, np.ndarray] | None = None
        self._last_ch2_data: tuple[np.ndarray, np.ndarray] | None = None

        self._build_ui()

    def _build_ui(self) -> None:
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Left side: oscilloscope plotting canvas.
        plot_frame = ctk.CTkFrame(self, corner_radius=6, fg_color=SCOPE_BG)
        plot_frame.grid(row=0, column=0, sticky="nsew", padx=(6, 4), pady=6)
        plot_frame.grid_rowconfigure(0, weight=1)
        plot_frame.grid_columnconfigure(0, weight=1)

        self.scope_canvas = tk.Canvas(
            plot_frame,
            bg=SCOPE_BG,
            highlightthickness=0,
            cursor="crosshair",
        )
        self.scope_canvas.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
        self.scope_canvas.bind("<Configure>", lambda _e: self.redraw())
        self.scope_canvas.bind("<Motion>", self._on_cursor_move)
        self.scope_canvas.bind("<Leave>", self._on_cursor_leave)

        # Right side: compact channel & scale controls.
        ctrl = ctk.CTkFrame(self, width=252, corner_radius=6, fg_color="#0f172a")
        ctrl.grid(row=0, column=1, sticky="ns", padx=(4, 6), pady=6)
        ctrl.grid_propagate(False)

        # Header row: Title + Auto + Close.
        hdr = ctk.CTkFrame(ctrl, fg_color="transparent")
        hdr.pack(fill="x", padx=8, pady=(6, 4))

        ctk.CTkLabel(
            hdr,
            text="Oscilloscope",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(side="left")

        ctk.CTkButton(
            hdr,
            text="✕",
            width=26,
            height=22,
            fg_color="#334155",
            hover_color="#7f1d1d",
            command=self._on_close,
        ).pack(side="right", padx=(4, 0))

        ctk.CTkButton(
            hdr,
            text="Auto",
            width=46,
            height=22,
            fg_color="#1d4ed8",
            hover_color="#2563eb",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.auto_scale,
        ).pack(side="right")

        # Channel 1 row (Yellow).
        ch1_row = ctk.CTkFrame(ctrl, fg_color="transparent")
        ch1_row.pack(fill="x", padx=8, pady=2)

        ctk.CTkCheckBox(
            ch1_row,
            text="CH1",
            variable=self._ch1_enabled,
            width=54,
            checkbox_width=15,
            checkbox_height=15,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=CH1_COLOR,
            fg_color="#ca8a04",
            command=self._on_channel_toggle,
        ).pack(side="left")

        self.ch1_menu = ctk.CTkOptionMenu(
            ch1_row,
            values=[NONE_NODE],
            width=110,
            height=24,
            font=ctk.CTkFont(size=11),
            command=self._on_ch1_selected,
        )
        self.ch1_menu.pack(side="left", padx=4, fill="x", expand=True)

        ctk.CTkButton(
            ch1_row,
            text="Pick",
            width=42,
            height=24,
            fg_color="#a16207",
            hover_color="#ca8a04",
            font=ctk.CTkFont(size=11),
            command=lambda: self._on_request_pick("scope_ch1"),
        ).pack(side="left")

        # Channel 2 row (Cyan).
        ch2_row = ctk.CTkFrame(ctrl, fg_color="transparent")
        ch2_row.pack(fill="x", padx=8, pady=2)

        ctk.CTkCheckBox(
            ch2_row,
            text="CH2",
            variable=self._ch2_enabled,
            width=54,
            checkbox_width=15,
            checkbox_height=15,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=CH2_COLOR,
            fg_color="#0891b2",
            command=self._on_channel_toggle,
        ).pack(side="left")

        self.ch2_menu = ctk.CTkOptionMenu(
            ch2_row,
            values=[NONE_NODE],
            width=110,
            height=24,
            font=ctk.CTkFont(size=11),
            command=self._on_ch2_selected,
        )
        self.ch2_menu.pack(side="left", padx=4, fill="x", expand=True)

        ctk.CTkButton(
            ch2_row,
            text="Pick",
            width=42,
            height=24,
            fg_color="#0e7490",
            hover_color="#0891b2",
            font=ctk.CTkFont(size=11),
            command=lambda: self._on_request_pick("scope_ch2"),
        ).pack(side="left")

        # Scale row: Time/div + V/div.
        scale_row = ctk.CTkFrame(ctrl, fg_color="transparent")
        scale_row.pack(fill="x", padx=8, pady=(5, 2))

        ctk.CTkLabel(
            scale_row, text="T/div:", font=ctk.CTkFont(size=10), text_color="#94a3b8"
        ).pack(side="left")
        self.time_div_menu = ctk.CTkOptionMenu(
            scale_row,
            values=[label for label, _ in TIME_PER_DIV_OPTIONS],
            width=74,
            height=24,
            font=ctk.CTkFont(size=11),
            command=self._on_time_div_changed,
        )
        self.time_div_menu.set("5 ms")
        self.time_div_menu.pack(side="left", padx=(2, 6))

        ctk.CTkLabel(
            scale_row, text="V/div:", font=ctk.CTkFont(size=10), text_color="#94a3b8"
        ).pack(side="left")
        self.volts_div_menu = ctk.CTkOptionMenu(
            scale_row,
            values=[label for label, _ in VOLTS_PER_DIV_OPTIONS],
            width=64,
            height=24,
            font=ctk.CTkFont(size=11),
            command=self._on_volts_div_changed,
        )
        self.volts_div_menu.set("5 V")
        self.volts_div_menu.pack(side="left", padx=(2, 0))

        # Trigger row.
        trig_row = ctk.CTkFrame(ctrl, fg_color="transparent")
        trig_row.pack(fill="x", padx=8, pady=(3, 2))

        ctk.CTkLabel(
            trig_row, text="Trigger:", font=ctk.CTkFont(size=10), text_color="#94a3b8"
        ).pack(side="left", padx=(0, 4))
        self.trig_switch = ctk.CTkSegmentedButton(
            trig_row,
            values=["Auto", "t=0"],
            height=22,
            font=ctk.CTkFont(size=10),
            command=self._on_trigger_changed,
        )
        self.trig_switch.set("Auto")
        self.trig_switch.pack(side="left", fill="x", expand=True)

        # Compact steady-state measurement readouts.
        self.ch1_metrics_label = ctk.CTkLabel(
            ctrl,
            text="CH1: --",
            font=ctk.CTkFont(family="monospace", size=10),
            text_color=CH1_COLOR,
            anchor="w",
        )
        self.ch1_metrics_label.pack(fill="x", padx=8, pady=(4, 0))

        self.ch2_metrics_label = ctk.CTkLabel(
            ctrl,
            text="CH2: --",
            font=ctk.CTkFont(family="monospace", size=10),
            text_color=CH2_COLOR,
            anchor="w",
        )
        self.ch2_metrics_label.pack(fill="x", padx=8, pady=(1, 4))

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_channels(self, ch1_node: str | None, ch2_node: str | None) -> None:
        """Programmatically assign CH1 and CH2 nodes (e.g., when loading a demo)."""
        self.ch1_node = ch1_node
        self.ch2_node = ch2_node
        self._ch1_enabled.set(ch1_node is not None)
        self._ch2_enabled.set(ch2_node is not None)
        if self._circuit is not None:
            self.refresh(self._circuit, self._sim_result)

    def set_probe_from_canvas(self, role: str, node_id: str) -> None:
        """Assign CH1 or CH2 from a click on the schematic canvas."""
        if role == "scope_ch1":
            self.ch1_node = node_id
            self._ch1_enabled.set(True)
            self.ch1_menu.set(node_id)
        elif role == "scope_ch2":
            self.ch2_node = node_id
            self._ch2_enabled.set(True)
            self.ch2_menu.set(node_id)
        self._on_probes_changed()
        self.redraw()

    def reset_probes(self) -> None:
        """Clear assigned oscilloscope probes."""
        self.ch1_node = None
        self.ch2_node = None
        self.ch1_menu.set(NONE_NODE)
        self.ch2_menu.set(NONE_NODE)
        self._on_probes_changed()
        self.redraw()

    def get_active_probes(self) -> dict[str, str]:
        """Return active oscilloscope probe nodes for schematic canvas badges."""
        markers: dict[str, str] = {}
        if self._ch1_enabled.get() and self.ch1_node:
            markers["ch1_node"] = self.ch1_node
        if self._ch2_enabled.get() and self.ch2_node:
            markers["ch2_node"] = self.ch2_node
        return markers

    def refresh(
        self,
        circuit: Circuit,
        sim_result: SimulationResult | None,
        auto_fit: bool = False,
    ) -> None:
        """Sync node dropdown options with `circuit` and redraw traces."""
        self._circuit = circuit
        self._sim_result = sim_result

        node_ids = sorted(n for n in circuit.nodes if n != "GND")
        if "GND" in circuit.nodes:
            node_ids.append("GND")
        options = [NONE_NODE, *node_ids]

        self.ch1_menu.configure(values=options)
        self.ch2_menu.configure(values=options)

        if self.ch1_node not in node_ids:
            self.ch1_node = node_ids[0] if node_ids else None
        if self.ch2_node not in node_ids:
            self.ch2_node = node_ids[1] if len(node_ids) > 1 else None

        self.ch1_menu.set(self.ch1_node or NONE_NODE)
        self.ch2_menu.set(self.ch2_node or NONE_NODE)

        if auto_fit:
            self.auto_scale()
        else:
            self.redraw()

    def auto_scale(self) -> None:
        """Automatically pick clean Time/div and V/div for the currently active traces."""
        times: np.ndarray | None = None
        waves: list[np.ndarray] = []

        for enabled, node_id in (
            (self._ch1_enabled.get(), self.ch1_node),
            (self._ch2_enabled.get(), self.ch2_node),
        ):
            if not enabled or not node_id:
                continue
            extracted = extract_channel_waveform(self._sim_result, node_id)
            if extracted is not None:
                t_arr, v_arr, _ = extracted
                times = t_arr
                waves.append(v_arr)

        if waves:
            t_label, v_label = choose_auto_scales(times, waves)
            self.time_div_menu.set(t_label)
            self.volts_div_menu.set(v_label)
            self._time_per_div = self._time_div_map[t_label]
            self._volts_per_div = self._volts_div_map[v_label]

        self.redraw()

    # ------------------------------------------------------------------
    # Control Callbacks
    # ------------------------------------------------------------------

    def _on_channel_toggle(self) -> None:
        self._on_probes_changed()
        self.redraw()

    def _on_ch1_selected(self, value: str) -> None:
        self.ch1_node = None if value == NONE_NODE else value
        if self.ch1_node is not None:
            self._ch1_enabled.set(True)
        self._on_probes_changed()
        self.redraw()

    def _on_ch2_selected(self, value: str) -> None:
        self.ch2_node = None if value == NONE_NODE else value
        if self.ch2_node is not None:
            self._ch2_enabled.set(True)
        self._on_probes_changed()
        self.redraw()

    def _on_time_div_changed(self, label: str) -> None:
        self._time_per_div = self._time_div_map[label]
        self.redraw()

    def _on_volts_div_changed(self, label: str) -> None:
        self._volts_per_div = self._volts_div_map[label]
        self.redraw()

    def _on_trigger_changed(self, value: str) -> None:
        self._auto_trigger = value == "Auto"
        self.redraw()

    def _on_cursor_move(self, event: tk.Event) -> None:
        self._cursor_x = float(event.x)
        self.redraw()

    def _on_cursor_leave(self, _event: tk.Event) -> None:
        self._cursor_x = None
        self.redraw()

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def redraw(self) -> None:
        """Render the oscilloscope graticule, traces, hover cursor, and metrics."""
        canvas = self.scope_canvas
        canvas.delete("all")

        width = max(canvas.winfo_width(), 420)
        height = max(canvas.winfo_height(), 180)
        pad_l, pad_r, pad_t, pad_b = 46, 12, 14, 22
        plot_w = max(40, width - pad_l - pad_r)
        plot_h = max(40, height - pad_t - pad_b)
        mid_y = pad_t + plot_h / 2.0

        self._draw_graticule(canvas, pad_l, pad_t, plot_w, plot_h, mid_y)

        window_duration = NUM_DIV_X * self._time_per_div

        ch1_ext = (
            extract_channel_waveform(self._sim_result, self.ch1_node, window_duration)
            if self._ch1_enabled.get()
            else None
        )
        ch2_ext = (
            extract_channel_waveform(self._sim_result, self.ch2_node, window_duration)
            if self._ch2_enabled.get()
            else None
        )

        self._update_metrics_label(self.ch1_metrics_label, "CH1", ch1_ext)
        self._update_metrics_label(self.ch2_metrics_label, "CH2", ch2_ext)

        self._last_ch1_data = (ch1_ext[0], ch1_ext[1]) if ch1_ext else None
        self._last_ch2_data = (ch2_ext[0], ch2_ext[1]) if ch2_ext else None

        if ch1_ext is None and ch2_ext is None:
            msg = (
                "Click ▶ Run to capture waveforms"
                if self._sim_result is None or not self._sim_result.converged
                else "Select a node on CH1 or CH2 to plot"
            )
            canvas.create_text(
                pad_l + plot_w / 2.0,
                mid_y,
                text=msg,
                fill="#64748b",
                font=("TkDefaultFont", 10),
            )
            return

        # Pick trigger channel (prefer CH1, fall back to CH2).
        ref_ext = ch1_ext if ch1_ext is not None else ch2_ext
        assert ref_ext is not None
        t_start = find_trigger_start_time(
            ref_ext[0],
            ref_ext[1],
            window_duration,
            auto_trigger=self._auto_trigger,
        )
        self._last_t_start = t_start

        # Draw traces (CH2 first, CH1 on top).
        if ch2_ext is not None:
            self._draw_trace(
                canvas,
                ch2_ext[0],
                ch2_ext[1],
                t_start,
                window_duration,
                pad_l,
                pad_t,
                plot_w,
                plot_h,
                mid_y,
                CH2_COLOR,
            )
        if ch1_ext is not None:
            self._draw_trace(
                canvas,
                ch1_ext[0],
                ch1_ext[1],
                t_start,
                window_duration,
                pad_l,
                pad_t,
                plot_w,
                plot_h,
                mid_y,
                CH1_COLOR,
            )

        # Draw X-axis time scale annotation in bottom-right corner.
        canvas.create_text(
            pad_l + plot_w - 4,
            pad_t + plot_h + 12,
            text=f"Window: {format_engineering(window_duration, 's')} ({self.time_div_menu.get()}/div)",
            fill="#64748b",
            font=("TkDefaultFont", 8),
            anchor="e",
        )
        canvas.create_text(
            pad_l + 4,
            pad_t + plot_h + 12,
            text=f"t0 = {format_engineering(t_start, 's')}",
            fill="#64748b",
            font=("TkDefaultFont", 8),
            anchor="w",
        )

        # Hover measurement cursor.
        if self._cursor_x is not None and pad_l <= self._cursor_x <= pad_l + plot_w:
            self._draw_cursor(
                canvas,
                self._cursor_x,
                t_start,
                window_duration,
                pad_l,
                pad_t,
                plot_w,
                plot_h,
            )

    def _draw_graticule(
        self,
        canvas: tk.Canvas,
        pad_l: float,
        pad_t: float,
        plot_w: float,
        plot_h: float,
        mid_y: float,
    ) -> None:
        # Outer border.
        canvas.create_rectangle(
            pad_l,
            pad_t,
            pad_l + plot_w,
            pad_t + plot_h,
            outline=SCOPE_GRID_AXIS,
            width=1,
        )

        # Vertical divisions (10 div).
        for col in range(1, NUM_DIV_X):
            x = pad_l + (col / NUM_DIV_X) * plot_w
            is_center = col == NUM_DIV_X // 2
            canvas.create_line(
                x,
                pad_t,
                x,
                pad_t + plot_h,
                fill=SCOPE_GRID_AXIS if is_center else SCOPE_GRID_MINOR,
                dash=() if is_center else (2, 3),
            )

        # Horizontal divisions (8 div, centered at 0 V) + voltage labels on left.
        for row in range(NUM_DIV_Y + 1):
            y = pad_t + (row / NUM_DIV_Y) * plot_h
            div_from_center = (NUM_DIV_Y // 2) - row
            is_zero = div_from_center == 0
            if 0 < row < NUM_DIV_Y:
                canvas.create_line(
                    pad_l,
                    y,
                    pad_l + plot_w,
                    y,
                    fill=SCOPE_GRID_AXIS if is_zero else SCOPE_GRID_MINOR,
                    dash=() if is_zero else (2, 3),
                )
            if row % 2 == 0:
                v_label = div_from_center * self._volts_per_div
                label_txt = "0V" if is_zero else f"{v_label:+g}V"
                canvas.create_text(
                    pad_l - 4,
                    y,
                    text=label_txt,
                    fill="#94a3b8" if is_zero else "#64748b",
                    font=("TkDefaultFont", 8),
                    anchor="e",
                )

    def _draw_trace(
        self,
        canvas: tk.Canvas,
        times: np.ndarray,
        voltages: np.ndarray,
        t_start: float,
        window_duration: float,
        pad_l: float,
        pad_t: float,
        plot_w: float,
        plot_h: float,
        mid_y: float,
        color: str,
    ) -> None:
        t_end = t_start + window_duration
        i0 = max(0, int(np.searchsorted(times, t_start, side="left")) - 1)
        i1 = min(len(times), int(np.searchsorted(times, t_end, side="right")) + 1)
        if i1 - i0 < 2:
            return

        t_slice = times[i0:i1]
        v_slice = voltages[i0:i1]

        # Downsample gracefully if there are more points than pixels.
        step = max(1, len(t_slice) // max(int(plot_w * 2), 200))
        px_per_div_y = plot_h / NUM_DIV_Y

        coords: list[float] = []
        for idx in range(0, len(t_slice), step):
            t_val = float(t_slice[idx])
            v_val = float(v_slice[idx])
            if t_val < t_start:
                t_val = t_start
                v_val = float(np.interp(t_start, times, voltages))
            elif t_val > t_end:
                t_val = t_end
                v_val = float(np.interp(t_end, times, voltages))

            x = pad_l + ((t_val - t_start) / window_duration) * plot_w
            y = mid_y - (v_val / self._volts_per_div) * px_per_div_y
            y = max(pad_t, min(pad_t + plot_h, y))
            coords.extend((x, y))

        if len(coords) >= 4:
            canvas.create_line(
                *coords,
                fill=color,
                width=2.0,
                capstyle=tk.ROUND,
                joinstyle=tk.ROUND,
            )

    def _draw_cursor(
        self,
        canvas: tk.Canvas,
        cursor_x: float,
        t_start: float,
        window_duration: float,
        pad_l: float,
        pad_t: float,
        plot_w: float,
        plot_h: float,
    ) -> None:
        canvas.create_line(
            cursor_x,
            pad_t,
            cursor_x,
            pad_t + plot_h,
            fill=SCOPE_CURSOR_COLOR,
            dash=(3, 3),
            width=1,
        )
        t_cursor = t_start + ((cursor_x - pad_l) / plot_w) * window_duration
        parts = [f"t={format_engineering(t_cursor, 's')}"]

        if self._last_ch1_data is not None:
            t_arr, v_arr = self._last_ch1_data
            if t_arr[0] <= t_cursor <= t_arr[-1]:
                v1 = float(np.interp(t_cursor, t_arr, v_arr))
                parts.append(f"CH1={v1:+.2f}V")

        if self._last_ch2_data is not None:
            t_arr, v_arr = self._last_ch2_data
            if t_arr[0] <= t_cursor <= t_arr[-1]:
                v2 = float(np.interp(t_cursor, t_arr, v_arr))
                parts.append(f"CH2={v2:+.2f}V")

        banner = "  |  ".join(parts)
        text_w = len(banner) * 6 + 10
        box_x2 = pad_l + plot_w - 4
        box_x1 = max(pad_l + 4, box_x2 - text_w)
        canvas.create_rectangle(
            box_x1,
            pad_t + 3,
            box_x2,
            pad_t + 19,
            fill="#0f172a",
            outline="#475569",
            width=1,
        )
        canvas.create_text(
            box_x2 - 5,
            pad_t + 11,
            text=banner,
            fill="#e2e8f0",
            font=("TkDefaultFont", 8, "bold"),
            anchor="e",
        )

    def _update_metrics_label(
        self,
        label: ctk.CTkLabel,
        ch_name: str,
        extracted: tuple[np.ndarray, np.ndarray, int] | None,
    ) -> None:
        if extracted is None:
            label.configure(text=f"{ch_name}: --")
            return
        _, v_arr, steady_idx = extracted
        stats = compute_channel_stats(v_arr, steady_idx)
        label.configure(
            text=(
                f"{ch_name}: {stats.v_pp:.2f}Vpp | "
                f"{stats.v_rms:.2f}Vrms | {stats.v_avg:+.2f}Vdc"
            )
        )
