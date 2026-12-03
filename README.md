# OhmSim

**An accessible, interactive 2D DC and AC circuit simulator built for students and educators.**

OhmSim is a lightweight desktop circuit simulator designed for high school students, undergraduate engineering students, and teachers who want to build, test, and demonstrate electronic circuits visually. Unlike full-scale industrial SPICE suites that have a steep learning curve, OhmSim focuses on straightforward schematic navigation, immediate visual feedback, and built-in virtual instruments—making it easy to explore both DC and AC circuits right out of the box.

![OhmSim Workspace Overview](docs/screenshots/workspace_overview.png)

---

## Live Simulation & Oscilloscope

OhmSim automatically detects whether a circuit is DC-only or contains AC sources, running either an instant DC steady-state solver or a time-stepping Backward Euler transient solver. Live `Vrms` node tags, colour-coded wires, the **Virtual Multimeter**, and the collapsible **2-Channel Oscilloscope** update together in real time:

![Full-Wave Bridge Rectifier with Live Oscilloscope and Multimeter](docs/screenshots/bridge_rectifier_scope.png)

---

## Key Features

* **DC & AC Power Sources:** Ideal and non-ideal DC voltage sources plus AC sources supporting **Sine, Square, Sawtooth, and Triangle** waveforms with live **Peak $\leftrightarrow$ RMS** synchronization, DC offset, and phase control.
* **Essential Electronic Components:** 10 built-in components including Resistors, Capacitors, Inductors, SPST Switches (double-click to toggle), Diodes, Ground, plus visual **LEDs** and **Incandescent Lamps** that glow, dim, or flag overload/overcurrent live.
* **Collapsible 2-Channel Oscilloscope:** Built-in voltage-vs-time scope with adjustable `Time/div`, `V/div`, `Auto` / `t=0` triggering, click-to-probe channels (`CH1` Yellow / `CH2` Cyan), live `Vpp` / `Vrms` / `Vdc` metrics, and a hover measurement cursor.
* **Virtual Multimeter:** Measure node-to-node Voltage (DC or AC True RMS / Avg / Peak), component branch Current, and equivalent Resistance (with live-circuit safety protection).
* **Interactive 2D Workspace:** Grid-snapped placement, cursor-centered pan and zoom (`40%–250%`), drag-to-move components, colour-coded multi-bend orthogonal wires, and full Undo/Redo history.
* **7 Built-in Educational Demos:** Ready-to-run DC and AC starter circuits accessible directly from the **Load Demo...** toolbar menu.
* **JSON Save & Load:** Save and reload custom circuits as human-readable `.json` files (Schema v2, backward-compatible with v1).

---

## Available Components

| Category | Component | Key Configurable Properties |
|---|---|---|
| **Power & Reference** | DC Voltage Source (`V`) | Voltage (V), Internal Resistance ($\Omega$), Source Type |
| **Power & Reference** | AC Voltage Source (`VAC`) | Waveform (Sine, Square, Sawtooth, Triangle), AC Peak / RMS (synced), Frequency (Hz/kHz), DC Offset, Phase ($^\circ$), Internal Resistance |
| **Power & Reference** | Ground (`GND`) | Fixed `0 V` reference node (multiple grounds merge automatically) |
| **Passive** | Resistor (`R`) | Resistance ($\Omega$, $\text{k}\Omega$, $\text{M}\Omega$) |
| **Passive** | Capacitor (`C`) | Capacitance ($\text{nF}$, $\mu\text{F}$, $\text{mF}$, $\text{F}$) |
| **Passive** | Inductor (`L`) | Inductance ($\mu\text{H}$, $\text{mH}$, $\text{H}$) |
| **Loads** | Incandescent Lamp (`LP`) | Rated Voltage (V), Rated Power (W) — filament $R = V^2 / P$, glows `OFF` / `DIM` / `LIT` / `OVERLOAD` on DC & AC |
| **Control** | SPST Switch (`SW`) | `OPEN` / `CLOSED` (double-click on canvas in Select mode to toggle) |
| **Semiconductors** | Diode (`D`) | Presets (Silicon `0.7 V`, Germanium `0.3 V`, Schottky `0.25 V`, Ideal `0 V`) or custom $V_f$ |
| **Semiconductors** | LED (`LED`) | Color presets (Red, Yellow, Green, Blue, White), $V_f$, Max Safe Current — displays `OFF`, `DIM`, `LIT`, `OVERCURRENT!` |

---

## Installation & Running OhmSim

### Option A: Prebuilt Standalone Binaries (No Python Required)

Download the latest single-file executable for your operating system from the [GitHub Releases](https://github.com/althafmuhammad06/OhmSim/releases) page:

* **Linux (`OhmSim-Linux`):**
  ```bash
  chmod +x OhmSim-Linux
  ./OhmSim-Linux
  ```
* **Windows (`OhmSim-Windows.exe`):**
  * Double-click `OhmSim-Windows.exe` to launch.
  * *Note:* Because the executable is unsigned, Windows Defender SmartScreen may show a warning (*"Windows protected your PC"*). Click **More info → Run anyway** to start the app.

### Option B: Run From Source (Linux)

**Requirements:**
* Python 3.10+ (tested on Python 3.14)
* System `tkinter` library (`sudo pacman -S tk` on Arch/EndeavourOS, `sudo apt install python3-tk` on Ubuntu/Debian)
* Python dependencies in `requirements.txt` (`customtkinter>=5.2.0`, `numpy>=2.0.0`)

**Setup & Launch:**
```bash
git clone https://github.com/althafmuhammad06/OhmSim.git
cd OhmSim
python3 -m venv .venv
source .venv/bin/activate        # Fish shell: source .venv/bin/activate.fish
pip install -r requirements.txt
python3 main.py
```

**Run the Automated Test Suite (56 tests):**
```bash
python3 -m unittest discover -s tests -v
```

---

## Quick-Start Tutorial

1. **Load a Demo:** Click **`Load Demo...`** in the top toolbar and select **`Full-Wave Bridge Rectifier (AC)`**. The schematic loads and the bottom **Oscilloscope** opens automatically.
2. **Run the Simulation:** Click **`▶ Run`** (top right). The status badge switches to **`AC RUN`**, node voltages appear on the canvas, and the oscilloscope displays the live waveforms.
3. **Toggle the Filter Capacitor Live:** Double-click **`SW1`** on the schematic in **Select** mode to close the $100\,\mu\text{F}$ smoothing capacitor—watch the pulsating rectified output immediately smooth into low-ripple DC.
4. **Measure with Instruments:**
   * Hover your mouse over the **Oscilloscope** screen to read instantaneous time and voltage with the vertical cursor.
   * Use the **Virtual Multimeter** (`V`, `A`, `Ω`) on the right panel and click **`Pick`** to probe any node or component directly on the canvas.

---

## Controls & Keyboard Shortcuts

| Action | Mouse / Shortcut |
|---|---|
| Select / Drag component | Left-click / Left-drag in **Select** mode |
| Toggle SPST Switch | Double-click switch on canvas (Select mode) |
| Place component | Pick part from left sidebar → Left-click grid |
| Draw multi-bend wire | **Wire** mode → click pin → click grid dots for bends → click target pin |
| Change / Recolour wire | Click `▾` beside **Wire** (recolours selected wire, or sets active colour) |
| Undo last wire bend | `BackSpace` (while wiring) |
| Cancel wire / drag / return to Select | `Esc` or Right-click |
| Rotate selected component (90° CW) | `R` or **Rotate** button |
| Delete selected component or wire | `Delete` or `BackSpace` |
| Pan canvas | Middle-click drag, or hold `Space` + Left-drag |
| Zoom (cursor-centered, 40%–250%) | Mouse scroll wheel |
| Reset view to 100% | `Ctrl+0` or click the `%` zoom button |
| Undo / Redo | `Ctrl+Z` / `Ctrl+Y` (or `Ctrl+Shift+Z`) |
| Save / Load JSON circuit | `Ctrl+S` / `Ctrl+O` |
| Apply property edit | `Enter` inside any Properties field |

---

## Included Example Circuits (`Load Demo...`)

| Demo Preset | Analysis | Concept Demonstrated |
|---|---|---|
| `Switched Red LED (9 V)` | DC | Series current-limiting resistor ($330\,\Omega$), SPST switch control, LED forward drop ($2\text{ V}$) |
| `Series Voltage Divider (10 V)` | DC | Potential division across $2\text{ k}\Omega$ and $3\text{ k}\Omega$ ($6.0\text{ V}$ midpoint) |
| `Parallel Current Divider (12 V)` | DC | Branch current splitting across $100\,\Omega \parallel 200\,\Omega$ ($120\text{ mA}$ vs. $60\text{ mA}$) |
| `Diode Forward vs. Reverse Bias` | DC | Side-by-side conducting vs. blocking silicon diodes ($V_f = 0.7\text{ V}$) |
| `Half-Wave Rectifier (AC)` | Transient AC | Negative half-cycle clipping + switchable $100\,\mu\text{F}$ filter capacitor (`SW1`) |
| `Full-Wave Bridge Rectifier (AC)` | Transient AC | 4-diode full-wave rectification + switchable $100\,\mu\text{F}$ ripple filter (`SW1`) |
| `RC Low-Pass Filter (AC)` | Transient AC | Cutoff attenuation ($-3\text{ dB}$) and $-45^\circ$ phase lag at $f \approx f_c$ ($160\text{ Hz}$) |

---

## How OhmSim Works

1. **Graph-Based Node Discovery (BFS):** Whenever wires are added or removed, `Circuit.rebuild_nodes()` runs a Breadth-First Search (BFS) across connected terminals to group equipotential pins into electrical nodes (`n1`, `n2`, ...) and automatically merges all `Ground` symbols into a single `0 V` reference node (`GND`).
2. **Modified Nodal Analysis (MNA):** The solver stamps each component into a linear system $A\mathbf{x} = \mathbf{b}$ solved with `numpy.linalg.solve()`. Floating nodes isolated by open switches or off diodes are stabilized with a tiny conductance ($G_{\min} = 10^{-10}\text{ S}$) so the matrix stays nonsingular.
3. **Nonlinear Diode & LED Iteration:** Diodes and LEDs use an iterative piecewise-linear model ($V_f$ in series with a small $R_{\text{on}}$ when conducting; open when blocking), with single-diode damping to prevent oscillation cycles.
4. **Backward Euler Transient AC Engine:** When an `ACVoltageSource` is present, `TransientSolver` steps forward in time using Backward Euler companion models for Capacitors ($G_{\text{eq}} = C / \Delta t$) and Inductors ($G_{\text{eq}} = \Delta t / L$), warm-starting diode states between steps and computing True RMS, Average, and Peak metrics over the settled cycle.

---

## Project Folder Structure

```text
OhmSim/
├── main.py                              # Application entry point
├── requirements.txt                     # Runtime dependencies (customtkinter, numpy)
├── LICENSE                              # GNU GPL v3.0
├── .github/workflows/release.yml        # Automated Linux & Windows single-file builds
├── docs/screenshots/                    # README & report screenshots
├── circuit_sim/
│   ├── models/                          # Component classes, Circuit graph & BFS nodes
│   ├── engine/                          # Shared MNA core, DC/Transient solvers, diagnostics, multimeter
│   ├── io/                              # JSON Schema v2 serializer, Undo/Redo history, demo presets
│   └── gui/                             # CustomTkinter UI, 2D canvas, oscilloscope, symbols, viewport
└── tests/                               # 10 unittest modules (56 automated tests)
```

---

## Limitations & Known Issues

* **Educational Component Models:** Diodes and LEDs use a piecewise-linear threshold model rather than the exponential Shockley equation, and incandescent lamps use a constant linear filament resistance ($R = V^2 / P$) rather than a temperature-dependent resistance curve.
* **Supported Component Scope:** Multi-terminal active/magnetic devices (such as BJTs, MOSFETs, op-amps, SPDT switches, and transformers) are not yet included in this release.
* **Ground Requirement:** Every simulatable circuit must include at least one `Ground (GND)` component to establish a `0 V` reference potential.
* **Fixed-Window Transient Capture:** The transient solver simulates a fixed multi-cycle window (`5` cycles by default) using a uniform time step $\Delta t$, rather than continuous real-time streaming or adaptive step-size control.

---

## Credits & Licence

Developed as a mini-project for **Algorithmic Thinking with Python** at the **College of Engineering Trivandrum (CET)**.

This project is licensed under the **GNU General Public License v3.0 (GPL-3.0)** — see the [LICENSE](LICENSE) file for details.