"""Versioned TGM setup for fixed-force PatchV1 cases 7..10.

This keeps the hash-bound Case0..6 setup unchanged.  Inherited controller
values and the structural grid are explicit inputs; this module does not
manufacture a converged prior contact state or adaptive history.
"""
from __future__ import annotations

from dataclasses import replace
from collections.abc import Sequence

from .qsa_geometry import geometry_from_tgm
from .qsa_patch_force_defaults_v2 import patch_test_forces_v2
from .qsa_patch_source_setup import _section_count_from_tgm, patch_source_settings
from .qsa_source_state import prepare_source_state


def prepare_fixed_force_patch_source_test(
    model, base: dict, *,
    structural_records: Sequence[Sequence[float]],
    case: int, test: int, normal: tuple[float, float, float],
    axes: tuple[Sequence[float], Sequence[float], Sequence[float]] | None = None,
):
    """Prepare fresh full-3D state using native 2500 N absent-key defaults.

    Caller must supply the preceding test's ramp, damping, gas controls and
    global adaptive history.  The latter accompanies the solver checkpoint,
    rather than living in the fresh mesh state returned here.
    """
    if type(case) is not int or case not in range(7, 11):
        raise ValueError("Fixed-force setup requires Patch case 7..10")
    geometry = geometry_from_tgm(model)
    model_axes = tuple(model.axes[key] for key in
                       ("GaugePressure", "CarcassTemperature", "RotationSquared"))
    if axes is not None and tuple(tuple(axis) for axis in axes) != model_axes:
        raise ValueError("Patch structural axes must equal admitted TGM axes")
    settings, sweep = patch_source_settings(
        {**base, "patch_case_target_offsets": patch_test_forces_v2(model)},
        axes=model_axes, structural_records=structural_records,
        nodes=len(geometry), sections=_section_count_from_tgm(model),
        case=case, test=test, normal=normal,
    )
    prepared = prepare_source_state(model, settings, axisymmetric=False)
    zeros = ((0.0, 0.0, 0.0),) * len(prepared.state.positions)
    state = replace(
        prepared.state, forces=zeros, velocities=zeros,
        step_counter=0xffffffff, patch_force=tuple(settings["patch_force"]),
        width_parameter=-1.0,
    )
    return replace(prepared, state=state,
                   plane_magnitudes=(0.0,) * len(zeros)), settings, sweep
