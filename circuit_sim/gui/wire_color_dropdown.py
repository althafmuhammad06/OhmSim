"""Wayland-safe in-window colour dropdown panel anchored below the Wire tool."""

from collections.abc import Callable
import tkinter as tk

import customtkinter as ctk

from circuit_sim.models import DEFAULT_WIRE_COLOR

# Preset wire colours tuned for dark-mode clarity (charcoal represents black wires).
WIRE_COLOR_PRESETS: list[tuple[str, str]] = [
    ("Black", "#52525b"),
    ("Red", "#ef4444"),
    ("Blue", DEFAULT_WIRE_COLOR),
    ("Green", "#22c55e"),
    ("Yellow", "#facc15"),
    ("Orange", "#f97316"),
]


def get_wire_color_name(hex_color: str) -> str:
    """Return the readable preset name for a wire hex colour, or the hex string."""
    lowered = hex_color.lower().strip()
    for name, code in WIRE_COLOR_PRESETS:
        if code.lower() == lowered:
            return name
    return hex_color


class WireColorDropdown(ctk.CTkFrame):
    """Compact colour picker overlay placed directly below the toolbar Wire button."""

    def __init__(
        self,
        master: ctk.CTk,
        on_select_color: Callable[[str, str], None],
        initial_color: str = DEFAULT_WIRE_COLOR,
    ) -> None:
        super().__init__(
            master,
            corner_radius=8,
            fg_color="#1e293b",
            border_width=1,
            border_color="#475569",
        )
        self._on_select_color = on_select_color
        self._selected_color: str = initial_color
        self._is_open: bool = False
        self._buttons: dict[str, ctk.CTkButton] = {}

        ctk.CTkLabel(
            self,
            text="Wire Colour",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#e2e8f0",
        ).pack(anchor="w", padx=10, pady=(8, 4))

        grid_frame = ctk.CTkFrame(self, fg_color="transparent")
        grid_frame.pack(padx=8, pady=(0, 8))

        for idx, (name, hex_code) in enumerate(WIRE_COLOR_PRESETS):
            row = idx // 2
            col = idx % 2
            text_color = "#0f172a" if name in ("Yellow", "Green", "Blue") else "#f8fafc"
            btn = ctk.CTkButton(
                grid_frame,
                text=name,
                width=84,
                height=28,
                corner_radius=6,
                fg_color=hex_code,
                hover_color=hex_code,
                text_color=text_color,
                font=ctk.CTkFont(size=11, weight="bold"),
                border_width=2,
                border_color="#1e293b",
                command=lambda n=name, c=hex_code: self._handle_pick(n, c),
            )
            btn.grid(row=row, column=col, padx=4, pady=4)
            self._buttons[hex_code.lower()] = btn

        self.set_selected_color(initial_color)

    @property
    def is_open(self) -> bool:
        """Return True while the dropdown overlay is visible."""
        return self._is_open

    def set_selected_color(self, hex_color: str) -> None:
        """Highlight the button matching `hex_color`."""
        self._selected_color = hex_color
        target = hex_color.lower().strip()
        for code, btn in self._buttons.items():
            base_name = get_wire_color_name(code)
            if code == target:
                btn.configure(border_color="#ffffff", text=f"✓ {base_name}")
            else:
                btn.configure(border_color="#1e293b", text=base_name)

    def open_below(self, anchor_widget: tk.Misc, root_window: tk.Misc) -> None:
        """Place the dropdown directly underneath `anchor_widget` inside `root_window`."""
        root_window.update_idletasks()
        x = anchor_widget.winfo_rootx() - root_window.winfo_rootx()
        y = (
            anchor_widget.winfo_rooty()
            - root_window.winfo_rooty()
            + anchor_widget.winfo_height()
            + 4
        )
        # Keep the dropdown inside the window bounds if placed near the right edge.
        max_x = max(8, root_window.winfo_width() - 210)
        self.place(x=min(max(8, x), max_x), y=y)
        self.lift()
        self._is_open = True

    def close(self) -> None:
        """Hide the dropdown overlay."""
        if self._is_open:
            self.place_forget()
            self._is_open = False

    def toggle_below(self, anchor_widget: tk.Misc, root_window: tk.Misc) -> None:
        """Open if closed, or close if already open."""
        if self._is_open:
            self.close()
        else:
            self.open_below(anchor_widget, root_window)

    def _handle_pick(self, name: str, hex_code: str) -> None:
        self.set_selected_color(hex_code)
        self.close()
        self._on_select_color(name, hex_code)
