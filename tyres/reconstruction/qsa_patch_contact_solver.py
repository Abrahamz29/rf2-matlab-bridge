"""Bounded full-3D PatchV1 contact relaxation with explicit adaptive history."""
from __future__ import annotations

from dataclasses import dataclass, replace
from time import monotonic

from .qsa_automated import AdaptiveHistory, adaptive_update
from .qsa_convergence import CompletionMetric, completion_metric, native_total_mass
from .qsa_step import nonaxisymmetric_step


@dataclass(frozen=True)
class PatchContactProgress:
    state: object
    contact: tuple[float, ...]
    history: AdaptiveHistory
    steps: int
    completion: CompletionMetric | None
    stopped: str
    getter_calls: int = 0


def advance_patch_contact(state, contact, history: AdaptiveHistory, *,
                          assembly_inputs: dict, gas, step_factor: float,
                          time_scale_s: float, goal_load_n: float,
                          steps_done: int, step_limit: int,
                          deadline_seconds: float,
                          step_function=nonaxisymmetric_step,
                          force_getter=None,
                          getters_per_block: int = 0) -> PatchContactProgress:
    """Advance at most `step_limit` total steps; check completion each 100.

    A fresh test starts with `steps_done=0`. Caller supplies native-order
    adaptive history from the prior test and retains the returned history.
    The cap can interrupt a test; a checkpoint must preserve full state,
    contact magnitudes, history and `steps` together.
    """
    if (type(steps_done) is not int or type(step_limit) is not int or
            not 0 <= steps_done < step_limit <= 30000 or
            not 0 < deadline_seconds <= 7200 or
            len(contact) != len(state.positions) or
            not isinstance(history, AdaptiveHistory) or
            getters_per_block not in (0, 2) or
            (getters_per_block and force_getter is None)):
        raise ValueError("Bounded Patch contact state and limits required")
    started = monotonic()
    total_mass = native_total_mass(state.masses)
    steps = steps_done
    completion = None
    stopped = "step_limit"
    getter_calls = 0
    while steps < step_limit:
        if steps > steps_done and monotonic() - started >= deadline_seconds:
            stopped = "wall_time_limit"
            break
        result = step_function(
            state, assembly_inputs=assembly_inputs, gas=gas,
            step_factor=step_factor, time_scale=time_scale_s,
            auto_damping=True, goal_load=goal_load_n, capture_stages=False)
        state = result.state
        contact = result.assembly.plane_magnitudes
        steps += 1
        metric = completion_metric(
            state.forces, total_mass=total_mass,
            full_state_count=len(state.positions), axisymmetric=False)
        adaptive = adaptive_update(
            history, mean_force=metric.mean_force_norm, ramp=state.ramp,
            user_dt_multiplier=step_factor, round_to_int=round)
        history = adaptive.history
        state = replace(state, ramp=adaptive.ramp)
        if steps % 100 == 0:
            completion = metric
            if metric.complete:
                stopped = "converged_block"
                break
            for _ in range(getters_per_block):
                state, _, contact = force_getter(
                    state, assembly_inputs=assembly_inputs, gas=gas)
                getter_calls += 1
    return PatchContactProgress(state, tuple(contact), history, steps,
                                completion, stopped, getter_calls)
