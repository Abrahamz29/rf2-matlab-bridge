"""Solver budgets keep native gates and authenticate retained counters."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tyres.reconstruction.native_structural_schedule import NativeStructuralSchedule
from tyres.tools import tyre_build_grid as grid
from tyres.tools import tyre_build_grid_patch as patch


class AxisBlocks:
    """Observe the scheduler without replacing a real solver in a build."""

    def __init__(self, steps, terminal):
        self._state = SimpleNamespace(counter=steps - 1)
        self.terminal = terminal
        self.events = []

    def advance(self, history, chunk, **settings):
        self._state.counter += chunk
        steps = self._state.counter + 1
        self.completion_checked = steps % 1000 == 0
        self.events.append(("advance", chunk))
        # A low residual between boundaries must never certify completion.
        return history, SimpleNamespace(complete=not self.completion_checked or steps == self.terminal)

    def apply_display(self, counter):
        counter = (counter + 1) & 0xffffffff
        self.events.append(("display", counter))
        return counter, counter % 8 == 0

    def refresh(self):
        self.events.append("getter")


def schedule_blocks(solver, **options):
    schedule = object.__new__(NativeStructuralSchedule)
    history = SimpleNamespace(counter=solver._state.counter + 1, stagnant_samples=0)
    return schedule.axis(solver, history, step_factor=1., time_scale=1e-6,
                         total_mass=1., display_counter=6, **options)


def test_extended_axis_keeps_absolute_gates_and_late_display():
    solver = AxisBlocks(60137, 62000)
    stage = schedule_blocks(solver, max_steps=3000, case_limit=300000)
    assert stage.steps == 62000 and stage.stopped == "converged_block"
    assert stage.display_counter == 8 and stage.terminal_display_pending
    assert solver._terminal_display_pending is stage
    assert solver.events == [("advance", 863), ("display", 7), "getter", "getter", ("advance", 1000)]
    with pytest.raises(ValueError):
        schedule_blocks(solver, max_steps=1, case_limit=300000)


def test_midblock_residual_and_deadline():
    solver = AxisBlocks(60000, 61000)
    with pytest.raises(ValueError):
        schedule_blocks(solver, max_steps=1)
    stage = schedule_blocks(solver, max_steps=137, case_limit=61000)
    assert stage.stopped == "step_limit" and not stage.boundaries
    assert solver.events == [("advance", 137)]
    solver = AxisBlocks(60000, 62000)
    stage = schedule_blocks(solver, max_steps=2000, case_limit=62000, max_seconds=1e-12)
    assert stage.stopped == "wall_time_limit" and stage.steps == 61000
    assert solver.events[-2:] == ["getter", "getter"]


@pytest.mark.parametrize("value", [True, 59999, grid.MAX_AXIS_STEPS + 1, 60000., "60000", None])
def test_limit_type_and_range(value):
    with pytest.raises(ValueError):
        grid.axis_limit(dict(axisymmetricStepLimit=value))


def test_fast_extends_normal_and_fixed_load_patch_limits():
    first_fixed_load = patch.FIRST_TANGENTIAL_CASE * patch.TESTS_PER_CASE
    fast = {"structuralRecovery": True}
    assert patch.patch_step_limit(fast, 0) == 180_000
    assert patch.patch_step_limit(fast, first_fixed_load - 1) == 180_000
    assert patch.patch_step_limit(fast, first_fixed_load) == 300_000
    assert patch.patch_step_limit({}, 0) == patch.patch_step_limit({}, first_fixed_load) == 60_000


def test_extending_normal_patch_admits_the_previous_fast_writer():
    prior = {name: hashes[0] for name, hashes in patch._PRE_LONGER_NORMAL_PATCH.items()}
    inventory = {patch._INVENTORY_SOURCE: "current-inventory"}
    source = dict(structuralRecovery=True, structuralResultSha256="verified-structure")
    expected = dict(source, sources={**dict.fromkeys(prior, "current-writer"), **inventory})
    retained = dict(source, sources={**prior, **inventory})
    assert patch._matches_grid(retained, expected)
    assert not patch._matches_grid(dict(retained, structuralResultSha256="different-structure"), expected)


def checkpoint(tmp_path, steps, initialized, limit=300000, recovery=False, factor=None, override=None):
    base = {"time_scale_s": 1e-6}
    identity = dict(gridBackendSha256=grid.sha(grid.__file__), axisymmetricStepLimit=limit)
    entries = [dict(steps=n, autoTest=i, test_index=i % 5, pointIndex=i // 5,
                    completion={"complete": True})
               for i, n in enumerate(steps[:-1] if initialized else steps)]
    controls = dict(settingsSha256=grid.settings_digest(base),
                    calibration=dict(timeScaleSeconds=1e-6, trials=[0]*13),
                    gridTests=entries, displayCounter=0, initialized=initialized,
                    structuralSteps=sum(steps), currentTestSteps=steps[-1],
                    adaptiveHistory=dict(counter=sum(steps), stagnant_samples=0),
                    axisymmetricStepLimit=limit)
    if recovery:
        identity["structuralRecovery"] = controls["structuralRecovery"] = True
    if factor is not None:
        entries[-1]["structuralTimeScaleFactor"] = factor
    if override is not None:
        identity["structuralTimeScaleOverrides"] = [override]
    (tmp_path / "control.json").write_text(json.dumps(controls))
    (tmp_path / "state.json.gz").write_bytes(b"fixture")
    files = {f: grid.sha(tmp_path / f) for f in ("control.json", "state.json.gz")}
    (tmp_path / "manifest.json").write_text(json.dumps(dict(identity=identity, files=files)))
    return dict(identity=identity, base={}, total_cases=10)


@pytest.mark.parametrize("initialized", [False, True])
def test_completed_and_active_cases_have_different_limits(tmp_path, initialized):
    valid = checkpoint(tmp_path, [1000, 129000], initialized)
    assert grid._read_resume(tmp_path, **valid)[0]["currentTestSteps"] == 129000
    (tmp_path / "control.json").write_text("{}")
    with pytest.raises(ValueError, match="hash differs"):
        grid._read_resume(tmp_path, **valid)
    for steps in ([1000, 1000, 1000, 60100], [1000, 1000, 1000, 100, 60100], [301000]):
        with pytest.raises(ValueError, match="integration counters"):
            grid._read_resume(tmp_path, **checkpoint(tmp_path, steps, initialized))


def test_recovery_checkpoint_requires_the_recorded_retry_stage(tmp_path):
    steps = [1_000, 977_000, 1_000, 66_200]
    valid = checkpoint(tmp_path, steps, False, 1_200_000, recovery=True, factor=0.5)
    assert grid._read_resume(tmp_path, **valid)[0]["currentTestSteps"] == 66_200
    for factor in (None, 0.25, 1.):
        invalid = checkpoint(tmp_path, steps, False, 1_200_000, recovery=True, factor=factor)
        with pytest.raises(ValueError, match="integration counters"):
            grid._read_resume(tmp_path, **invalid)
    mid_retry = checkpoint(tmp_path, [1_000, 1_000, 1_000, 127_137], True, recovery=True)
    assert grid._read_resume(tmp_path, **mid_retry)[0]["currentTestSteps"] == 127_137
    extended = [1_000, 1_000, 1_000, 188_900]
    same_stage = checkpoint(tmp_path, extended, False, recovery=True, factor=0.25)
    assert grid._read_resume(tmp_path, **same_stage)[0]["currentTestSteps"] == 188_900
    smaller_step = checkpoint(tmp_path, extended, False, recovery=True, factor=0.125)
    with pytest.raises(ValueError, match="integration counters"):
        grid._read_resume(tmp_path, **smaller_step)


def test_nominal_resume_override_is_bound_to_the_active_fy_test(tmp_path):
    override = dict(autoTest=3, fromStep=262_200, factor=1.0)
    prior = [1_000, 100_000, 1_000]
    active = checkpoint(tmp_path, [*prior, 262_300], True, recovery=True, override=override)
    assert grid._read_resume(tmp_path, **active)[0]["currentTestSteps"] == 262_300

    terminal = checkpoint(tmp_path, [*prior, 284_900], False, recovery=True, override=override)
    assert grid._read_resume(tmp_path, **terminal)[0]["currentTestSteps"] == 284_900
    without_override = dict(terminal, identity={k: v for k, v in terminal["identity"].items()
                                                if k != "structuralTimeScaleOverrides"})
    with pytest.raises(ValueError, match="source or solver differs"):
        grid._read_resume(tmp_path, **without_override)

    next_my = [*prior, 284_900, 188_900]
    ordinary = checkpoint(tmp_path, next_my, False, recovery=True, factor=0.25, override=override)
    assert grid._read_resume(tmp_path, **ordinary)[0]["gridTests"][-1]["structuralTimeScaleFactor"] == 0.25
    leaked = checkpoint(tmp_path, next_my, False, recovery=True, override=override)
    with pytest.raises(ValueError, match="integration counters"):
        grid._read_resume(tmp_path, **leaked)


def test_extended_full_mesh_limit_belongs_to_one_override(tmp_path):
    override = dict(autoTest=4, fromStep=288_600, factor=1.0, stepLimit=340_000)
    prior = [1_000, 100_000, 1_000, 50_000]
    active = checkpoint(tmp_path, [*prior, 309_900], True, recovery=True, override=override)
    assert grid._read_resume(tmp_path, **active)[0]["currentTestSteps"] == 309_900
    terminal = checkpoint(tmp_path, [*prior, 340_000], False, recovery=True, override=override)
    assert grid._read_resume(tmp_path, **terminal)[0]["currentTestSteps"] == 340_000

    somewhere_else = [*prior, 340_000, 1_000, 1_000, 1_000, 300_100]
    leaked = checkpoint(tmp_path, somewhere_else, False, recovery=True, factor=0.25, override=override)
    with pytest.raises(ValueError, match="integration counters"):
        grid._read_resume(tmp_path, **leaked)
    exceeded = checkpoint(tmp_path, [*prior, 340_100], True, recovery=True, override=override)
    with pytest.raises(ValueError, match="integration counters"):
        grid._read_resume(tmp_path, **exceeded)


@pytest.mark.parametrize("recovery", [False, True])
def test_only_fast_can_extend_the_bound_axis_limit(tmp_path, recovery):
    stored = checkpoint(tmp_path, [1000, 1_200_000], True, 1_200_000, recovery=recovery)
    raised = dict(stored, identity=dict(stored["identity"], axisymmetricStepLimit=2_400_000))
    with pytest.raises(ValueError, match="source or solver differs"):
        grid._read_resume(tmp_path, **raised)
    if recovery:
        controls, _ = grid._read_resume(tmp_path, **raised, extend_axis_limit=True)
        assert controls["currentTestSteps"] == controls["axisymmetricStepLimit"] == 1_200_000
    else:
        with pytest.raises(ValueError, match="source or solver differs"):
            grid._read_resume(tmp_path, **raised, extend_axis_limit=True)
    raised["identity"]["axisymmetricStepLimit"] = 600_000
    with pytest.raises(ValueError, match="source or solver differs"):
        grid._read_resume(tmp_path, **raised, extend_axis_limit=True)
