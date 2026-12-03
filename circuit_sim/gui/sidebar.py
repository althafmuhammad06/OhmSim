"""Component library sidebar for selecting parts to place on the workspace."""

from collections.abc import Callable

import customtkinter as ctk

COMPONENT_CATALOG: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Power & Reference",
        [
            ("dc_source", "DC Source (9 V)"),
            ("ac_source", "AC Source (10 Vp)"),
            ("ground", "Ground (GND)"),
        ],
    ),
    (
        "Passive",
        [
            ("resistor", "Resistor (1 kΩ)"),
            ("capacitor", "Capacitor (1 µF)"),
            ("inductor", "Inductor (1 mH)"),
        ],
    ),
    (
        "Loads",
        [
            ("lamp", "Incandescent Lamp"),
        ],
    ),
    (
        "Control",
        [
            ("switch", "Switch (SPST)"),
        ],
    ),
    (
        "Semiconductors",
        [
            ("diode", "Diode (Silicon)"),
            ("led", "LED (Red)"),
        ],
    ),
]


class ComponentSidebar(ctk.CTkScrollableFrame):
    """Left panel listing all supported electronic components."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        on_select_component_type: Callable[[str], None],
    ) -> None:
        super().__init__(master, width=200, corner_radius=8)
        self._on_select = on_select_component_type
        self._buttons: dict[str, ctk.CTkButton] = {}
        self._active_key: str | None = None

        title = ctk.CTkLabel(
            self,
            text="Component Library",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        title.pack(anchor="w", padx=10, pady=(8, 4))

        hint = ctk.CTkLabel(
            self,
            text="Click a part, then click\nthe grid to place it.",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
            justify="left",
        )
        hint.pack(anchor="w", padx=10, pady=(0, 10))

        for category, items in COMPONENT_CATALOG:
            cat_label = ctk.CTkLabel(
                self,
                text=category.upper(),
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color="#64748b",
            )
            cat_label.pack(anchor="w", padx=10, pady=(10, 4))

            for comp_key, display_name in items:
                btn = ctk.CTkButton(
                    self,
                    text=display_name,
                    anchor="w",
                    height=34,
                    corner_radius=6,
                    fg_color="#1e293b",
                    hover_color="#334155",
                    command=lambda k=comp_key: self._handle_click(k),
                )
                btn.pack(fill="x", padx=8, pady=3)
                self._buttons[comp_key] = btn

    def _handle_click(self, comp_key: str) -> None:
        self.set_active(comp_key)
        self._on_select(comp_key)

    def set_active(self, comp_key: str | None) -> None:
        """Highlight the currently armed component button (or clear highlight)."""
        self._active_key = comp_key
        for key, btn in self._buttons.items():
            if key == comp_key:
                btn.configure(fg_color="#2563eb", hover_color="#1d4ed8")
            else:
                btn.configure(fg_color="#1e293b", hover_color="#334155")
