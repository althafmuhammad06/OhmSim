"""Time-stepping Backward Euler transient circuit solver for AC & switching circuits."""

from dataclasses import dataclass, field
import math

import numpy as np

from circuit_sim.engine.dc_solver import ComponentReading, SimulationResult
from circuit_sim.engine.diagnostics import validate_circuit
from circuit_sim.engine.mna_core import (
    ACTIVE_CURRENT_THRESHOLD,
    CLOSED_BRANCH_RESISTANCE,
    SHORT_CIRCUIT_CURRENT_A,
    is_component_connected,
    solve_nonlinear_step,
)
from circuit_sim.models import (
    ACVoltageSource,
    Capacitor,
    Circuit,
    DCVoltageSource,
    Diode,
    Ground,
    Inductor,
    LED,
    Resistor,
    Switch,
)

MAX_TRANSIENT_STEPS: int = 2000
MIN_TRANSIENT_STEPS: int = 100


@dataclass
class TransientResult(SimulationResult):
    """Output of a time-stepping transient simulation, extending SimulationResult."""

    times: np.ndarray = field(default_factory=lambda: np.array([], dtype=float))
    dt: float = 0.0
    steady_start_index: int = 0
    node_waveforms: dict[str, np.ndarray] = field(default_factory=dict)
    node_rms: dict[str, float] = field(default_factory=dict)
    node_avg: dict[str, float] = field(default_factory=dict)
    component_voltage_waveforms: dict[str, np.ndarray] = field(default_factory=dict)
    component_current_waveforms: dict[str, np.ndarray] = field(default_factory=dict)
    analysis_mode: str = "TRANSIENT"


class TransientSolver:
    """Backward Euler time-stepping MNA solver for AC, rectifier, and RC/RL circuits.

    - Capacitors use Backward Euler: G_eq = C / dt, I_eq = G_eq * v_prev.
    - Inductors use Backward Euler: G_eq = dt / L, I_eq = -i_prev.
    - Diodes and LEDs use warm-started piecewise-linear iteration per time step.
    - Steady-state RMS, Average (DC), and Peak metrics are computed over the final
      complete AC period (or final 25% of the window for DC-only transients).
    """

    def __init__(self, max_step_iterations: int = 30) -> None:
        self.max_step_iterations: int = max_step_iterations

    def _choose_time_grid(
        self,
        circuit: Circuit,
        duration: float | None,
        num_steps: int | None,
        cycles: int,
    ) -> tuple[np.ndarray, float, int]:
        """Select (times, dt, steady_start_index) automatically or from overrides."""
        ac_freqs = [
            comp.frequency
            for comp in circuit.components.values()
            if isinstance(comp, ACVoltageSource) and is_component_connected(comp)
        ]

        if ac_freqs:
            f_min = min(ac_freqs)
            f_max = max(ac_freqs)
            period_slow = 1.0 / f_min

            if duration is None and num_steps is None:
                # Choose an exact integer number of steps per slow cycle for exact RMS.
                desired_per_cycle = max(100, int(math.ceil(40.0 * (f_max / f_min))))
                steps_per_cycle = max(
                    40, min(desired_per_cycle, MAX_TRANSIENT_STEPS // max(cycles, 1))
                )
                total_steps = max(MIN_TRANSIENT_STEPS, cycles * steps_per_cycle)
                resolved_duration = cycles * period_slow
                dt = resolved_duration / total_steps
                times = np.linspace(0.0, resolved_duration, total_steps + 1)
                steady_start = len(times) - steps_per_cycle
                return times, dt, max(0, steady_start)

            resolved_duration = (
                float(duration) if duration is not None else cycles * period_slow
            )
            if num_steps is None:
                auto_steps = int(round(resolved_duration * f_max * 100.0))
                total_steps = max(
                    MIN_TRANSIENT_STEPS, min(MAX_TRANSIENT_STEPS, auto_steps)
                )
            else:
                total_steps = max(10, int(num_steps))

            dt = resolved_duration / total_steps
            times = np.linspace(0.0, resolved_duration, total_steps + 1)
            if resolved_duration >= period_slow:
                steps_in_period = max(1, int(round(period_slow / dt)))
                steady_start = max(0, len(times) - steps_in_period)
            else:
                steady_start = 0
            return times, dt, steady_start

        # No AC sources (e.g., DC RC/RL step response).
        resolved_duration = float(duration) if duration is not None else 0.05
        total_steps = (
            max(10, int(num_steps)) if num_steps is not None else 500
        )
        dt = resolved_duration / total_steps
        times = np.linspace(0.0, resolved_duration, total_steps + 1)
        steady_start = int(len(times) * 0.75)
        return times, dt, steady_start

    def solve(
        self,
        circuit: Circuit,
        duration: float | None = None,
        num_steps: int | None = None,
        cycles: int = 5,
    ) -> TransientResult:
        """Run a Backward Euler transient simulation over the selected time window."""
        circuit.reset_simulation_states()
        report = validate_circuit(circuit)

        if not report.is_valid:
            return TransientResult(
                converged=False,
                warnings=list(report.warnings),
                errors=list(report.errors),
            )

        if duration is not None and duration <= 0:
            return TransientResult(
                converged=False,
                errors=[f"Transient duration must be positive, got {duration} s."],
            )

        warnings = list(report.warnings)
        times, dt, steady_start = self._choose_time_grid(
            circuit, duration, num_steps, cycles
        )
        num_points = len(times)

        # Pre-allocate waveform buffers for all nodes and components.
        node_ids = sorted(circuit.nodes.keys())
        node_waveforms: dict[str, np.ndarray] = {
            nid: np.zeros(num_points, dtype=float) for nid in node_ids
        }
        comp_v_waves: dict[str, np.ndarray] = {
            cid: np.zeros(num_points, dtype=float) for cid in circuit.components
        }
        comp_i_waves: dict[str, np.ndarray] = {
            cid: np.zeros(num_points, dtype=float) for cid in circuit.components
        }

        connected_caps = [
            comp
            for comp in circuit.components.values()
            if isinstance(comp, Capacitor) and is_component_connected(comp)
        ]
        connected_inds = [
            comp
            for comp in circuit.components.values()
            if isinstance(comp, Inductor) and is_component_connected(comp)
        ]
        connected_sources = [
            comp
            for comp in circuit.components.values()
            if isinstance(comp, (DCVoltageSource, ACVoltageSource))
            and is_component_connected(comp)
        ]

        # Zero-state initial energy storage (capacitors uncharged, inductors zero current).
        cap_v_prev: dict[str, float] = {c.component_id: 0.0 for c in connected_caps}
        ind_i_prev: dict[str, float] = {ind.component_id: 0.0 for ind in connected_inds}

        diode_states: dict[str, bool] | None = None
        total_iterations = 0

        for step_idx, t_now in enumerate(times):
            t_val = float(t_now)

            source_voltages: dict[str, float] = {}
            for src in connected_sources:
                if isinstance(src, ACVoltageSource):
                    source_voltages[src.component_id] = src.voltage_at(t_val)
                else:
                    source_voltages[src.component_id] = src.voltage

            cap_companions: dict[str, tuple[float, float]] = {}
            for cap in connected_caps:
                g_eq = cap.capacitance / dt
                i_eq = g_eq * cap_v_prev[cap.component_id]
                cap_companions[cap.component_id] = (g_eq, i_eq)

            ind_companions: dict[str, tuple[float, float]] = {}
            for ind in connected_inds:
                g_eq = dt / ind.inductance
                ind_companions[ind.component_id] = (g_eq, ind_i_prev[ind.component_id])

            (
                ok,
                node_v,
                src_i,
                diode_states,
                step_iters,
                err_msg,
            ) = solve_nonlinear_step(
                circuit=circuit,
                source_voltages=source_voltages,
                max_iterations=self.max_step_iterations,
                initial_diode_states=diode_states,
                cap_companions=cap_companions,
                ind_companions=ind_companions,
            )
            total_iterations += step_iters

            if not ok:
                return TransientResult(
                    converged=False,
                    warnings=warnings,
                    errors=[f"Transient step failed at t={t_val:.6g} s: {err_msg}"],
                    iterations=total_iterations,
                    times=times[:step_idx],
                    dt=dt,
                )

            for nid in node_ids:
                node_waveforms[nid][step_idx] = node_v.get(nid, 0.0)

            # Update instantaneous component voltages, currents, and reactive states.
            for cid, comp in circuit.components.items():
                if isinstance(comp, Ground) or not is_component_connected(comp):
                    continue

                v_drop = 0.0
                curr = 0.0

                if isinstance(comp, Resistor):
                    v_drop = (
                        node_v[comp.get_terminal("a").node_id or "GND"]
                        - node_v[comp.get_terminal("b").node_id or "GND"]
                    )
                    curr = v_drop / comp.resistance

                elif isinstance(comp, Capacitor):
                    v_drop = (
                        node_v[comp.get_terminal("a").node_id or "GND"]
                        - node_v[comp.get_terminal("b").node_id or "GND"]
                    )
                    g_eq, i_eq = cap_companions[cid]
                    curr = g_eq * v_drop - i_eq
                    cap_v_prev[cid] = v_drop

                elif isinstance(comp, Inductor):
                    v_drop = (
                        node_v[comp.get_terminal("a").node_id or "GND"]
                        - node_v[comp.get_terminal("b").node_id or "GND"]
                    )
                    g_eq, i_prev = ind_companions[cid]
                    curr = g_eq * v_drop + i_prev
                    ind_i_prev[cid] = curr

                elif isinstance(comp, Switch):
                    v_drop = (
                        node_v[comp.get_terminal("a").node_id or "GND"]
                        - node_v[comp.get_terminal("b").node_id or "GND"]
                    )
                    curr = v_drop / CLOSED_BRANCH_RESISTANCE if comp.is_closed else 0.0

                elif isinstance(comp, (DCVoltageSource, ACVoltageSource)):
                    v_drop = (
                        node_v[comp.get_terminal("pos").node_id or "GND"]
                        - node_v[comp.get_terminal("neg").node_id or "GND"]
                    )
                    if comp.internal_resistance == 0.0:
                        curr = src_i.get(cid, 0.0)
                    else:
                        curr = (source_voltages[cid] - v_drop) / comp.internal_resistance

                elif isinstance(comp, Diode):
                    v_drop = (
                        node_v[comp.get_terminal("anode").node_id or "GND"]
                        - node_v[comp.get_terminal("cathode").node_id or "GND"]
                    )
                    is_on = diode_states.get(cid, False) if diode_states else False
                    curr = (
                        max(0.0, (v_drop - comp.forward_voltage) / comp.on_resistance)
                        if is_on
                        else 0.0
                    )

                comp_v_waves[cid][step_idx] = v_drop
                comp_i_waves[cid][step_idx] = curr

        # Compute steady-state RMS, Average, Peak, and average real power summaries.
        node_rms: dict[str, float] = {}
        node_avg: dict[str, float] = {}
        for nid, wave in node_waveforms.items():
            window = wave[steady_start:]
            rms_val = float(np.sqrt(np.mean(window**2)))
            avg_val = float(np.mean(window))
            node_rms[nid] = 0.0 if abs(rms_val) < 1e-12 else rms_val
            node_avg[nid] = 0.0 if abs(avg_val) < 1e-12 else avg_val

        readings = self._summarize_components(
            circuit, comp_v_waves, comp_i_waves, steady_start, warnings
        )

        return TransientResult(
            converged=True,
            node_voltages=dict(node_rms),
            component_readings=readings,
            warnings=warnings,
            errors=[],
            iterations=total_iterations,
            times=times,
            dt=dt,
            steady_start_index=steady_start,
            node_waveforms=node_waveforms,
            node_rms=node_rms,
            node_avg=node_avg,
            component_voltage_waveforms=comp_v_waves,
            component_current_waveforms=comp_i_waves,
            analysis_mode="TRANSIENT",
        )

    def _summarize_components(
        self,
        circuit: Circuit,
        comp_v_waves: dict[str, np.ndarray],
        comp_i_waves: dict[str, np.ndarray],
        steady_start: int,
        warnings: list[str],
    ) -> dict[str, ComponentReading]:
        """Compute steady-state RMS, Average, Peak, Power, and state per component."""
        readings: dict[str, ComponentReading] = {}

        for cid, comp in circuit.components.items():
            if isinstance(comp, Ground):
                comp.voltage_drop = 0.0
                comp.current = 0.0
                comp.state = "REFERENCE"
                readings[cid] = ComponentReading(
                    cid, 0.0, 0.0, 0.0, "REFERENCE", is_ac=True
                )
                continue

            if not is_component_connected(comp):
                comp.voltage_drop = 0.0
                comp.current = 0.0
                comp.state = "UNCONNECTED"
                readings[cid] = ComponentReading(
                    cid, 0.0, 0.0, 0.0, "UNCONNECTED", is_ac=True
                )
                continue

            v_win = comp_v_waves[cid][steady_start:]
            i_win = comp_i_waves[cid][steady_start:]

            v_rms = float(np.sqrt(np.mean(v_win**2)))
            i_rms = float(np.sqrt(np.mean(i_win**2)))
            v_avg = float(np.mean(v_win))
            i_avg = float(np.mean(i_win))
            v_pk = float(np.max(np.abs(v_win)))
            i_pk = float(np.max(np.abs(i_win)))
            p_avg = float(np.mean(v_win * i_win))

            state = "ACTIVE" if i_rms > ACTIVE_CURRENT_THRESHOLD else "IDLE"

            if isinstance(comp, Switch):
                state = "CLOSED" if comp.is_closed else "OPEN"
            elif isinstance(comp, ACVoltageSource):
                state = "AC_ACTIVE"
            elif isinstance(comp, DCVoltageSource):
                state = "ACTIVE"
            elif isinstance(comp, Capacitor):
                state = "AC_REACTIVE" if i_rms > ACTIVE_CURRENT_THRESHOLD else "CHARGED"
            elif isinstance(comp, Inductor):
                state = "AC_REACTIVE" if i_rms > ACTIVE_CURRENT_THRESHOLD else "IDLE"
            elif isinstance(comp, LED):
                if i_rms > comp.max_current or i_pk > comp.max_current * 2.0:
                    state = "OVERCURRENT"
                    warnings.append(
                        f"Overcurrent on {cid}: I_rms={i_rms * 1000:.2f} mA "
                        f"(peak {i_pk * 1000:.1f} mA) exceeds safe rating."
                    )
                elif i_avg >= comp.min_current or i_rms >= comp.min_current:
                    state = "LIT"
                elif i_pk > 1e-5:
                    state = "DIM"
                else:
                    state = "OFF"
            elif isinstance(comp, Diode):
                conducted_frac = float(np.mean(i_win > ACTIVE_CURRENT_THRESHOLD))
                if conducted_frac > 0.95:
                    state = "FORWARD_BIASED"
                elif conducted_frac > 0.02:
                    state = "RECTIFYING"
                else:
                    state = "REVERSE_BIASED"

            if i_pk > SHORT_CIRCUIT_CURRENT_A:
                warnings.append(
                    f"Possible short circuit: {cid} peak current is {i_pk:.2f} A "
                    f"(exceeds {SHORT_CIRCUIT_CURRENT_A:g} A)."
                )

            comp.voltage_drop = v_rms
            comp.current = i_rms
            comp.state = state

            readings[cid] = ComponentReading(
                component_id=cid,
                voltage_drop=v_rms,
                current=i_rms,
                power=p_avg,
                state=state,
                average_voltage=v_avg,
                average_current=i_avg,
                peak_voltage=v_pk,
                peak_current=i_pk,
                is_ac=True,
            )

        return readings
