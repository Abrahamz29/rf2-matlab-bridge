"""TGM and solved-grid initialization for one native-order PatchV1 test.

The structural grid, inherited controller scalars and gas bookkeeping are
explicit caller inputs. No captured contact state is copied into the solver.
"""
from __future__ import annotations

from dataclasses import replace
import math
from collections.abc import Sequence

from .qsa_patch_structural_grid import (
    case_grid_coordinate, prepare_patch_from_grid, prepare_patch_from_profiles,
)
from .qsa_source_state import prepare_source_state
from .tgm_input import strict_numbers


def patch_test_forces_from_tgm(model) -> tuple[float, float]:
    """Native QSA defaults 5000 N; optional TGM keys override each axis."""
    sections = tuple(section for section in model.sections
                     if section.name == "QuasiStaticAnalysis")
    if len(sections) != 1:
        raise ValueError("Exactly one QuasiStaticAnalysis section required")
    values = []
    for key in ("LateralTestForce", "LongitudinalTestForce"):
        matches = [field for field in sections[0].assignments if field.key == key]
        if len(matches) > 1:
            raise ValueError(f"Duplicate {key}")
        value = strict_numbers(matches[0].raw_value)[0] if matches else 5000.0
        if value < 0:
            raise ValueError(f"Nonnegative {key} required")
        values.append(value)
    return tuple(values)


def _section_count_from_tgm(model) -> int:
    sections = tuple(section for section in model.sections
                     if section.name == "QuasiStaticAnalysis")
    if len(sections) != 1:
        raise ValueError("Exactly one QuasiStaticAnalysis section required")
    values = [strict_numbers(field.raw_value) for field in sections[0].assignments
              if field.key == "NumSections"]
    if len(values) != 1 or len(values[0]) != 1 or values[0][0] != int(values[0][0]):
        raise ValueError("One integral NumSections required")
    count = int(values[0][0])
    if count < 13:
        raise ValueError("Patch sweep requires at least thirteen sections")
    return count


def _axis_value(axis: Sequence[float], coordinate: float) -> float:
    values = tuple(axis)
    if not values or not all(type(v) in (float, int) and math.isfinite(v)
                             for v in values):
        raise ValueError("Finite nonempty structural axis required")
    low = int(coordinate)
    high = min(low + 1, len(values) - 1)
    return (values[high] - values[low]) * (coordinate - low) + values[low]


def patch_source_settings(base: dict, *, axes: tuple[Sequence[float],
                           Sequence[float], Sequence[float]],
                          structural_records: Sequence[Sequence[float]],
                          nodes: int, sections: int, case: int, test: int,
                          normal: tuple[float, float, float]) -> tuple[dict, dict]:
    """Set native Patch controls and return the prepared sweep for one test."""
    if type(test) is not int or test not in range(10) or len(axes) != 3:
        raise ValueError("Patch test 0..9 and three structural axes required")
    counts = tuple(len(axis) for axis in axes)
    coordinate = case_grid_coordinate(case, counts)
    gauge_pressure = _axis_value(axes[0], coordinate[0])
    temperature = _axis_value(axes[1], coordinate[1])
    rotation_squared = _axis_value(axes[2], coordinate[2])
    if rotation_squared < 0:
        raise ValueError("Nonnegative squared angular speed required")
    widths = {len(record) for record in structural_records}
    if widths == {24 + 4 * nodes}:
        producer = prepare_patch_from_grid
    elif widths == {4 * nodes}:
        producer = prepare_patch_from_profiles
    else:
        raise ValueError("Structural grid needs uniform full records or 4*N profiles")
    sweep = producer(structural_records, axis_counts=counts, nodes=nodes,
                     case=case, sections=sections, normal=normal)
    patch_force_x = patch_force_z = 0.0
    if case >= 7:
        offsets = base.get("patch_case_target_offsets")
        if (not isinstance(offsets, (tuple, list)) or len(offsets) != 2 or
                not all(type(value) in (float, int) and math.isfinite(value)
                        and value >= 0.0 for value in offsets)):
            raise ValueError("Patch cases 7..10 require explicit source target offsets")
        if case in (7, 8):
            patch_force_x = (-1.0 if case == 7 else 1.0) * offsets[0]
        else:
            patch_force_z = (-1.0 if case == 9 else 1.0) * offsets[1]
    gas = {**base["gas"], "fixed_pressure": True,
           "pressure_pa": gauge_pressure + 101325.0}
    settings = {**base,
                "carcass_temperature_k": temperature,
                "angular_speed_rad_s": math.sqrt(rotation_squared),
                "outer_pressure_pa": 101325.0,
                "plane_normal": list(normal),
                "plane_offset": sweep["plane_heights_m"][test],
                "gas": gas,
                "anchor_stiffness": "source_ring_and_rim",
                "plane_stiffness": "source_tread",
                "target_x": 0.0, "target_z": 0.0,
                "rotational_blend": base["rotational_blend"],
                "selected_force": [0.0, 0.0, 0.0],
                "selected_torque": [0.0, 0.0, 0.0],
                "reference_geometry": False,
                "patch_force": [patch_force_x, patch_force_z],
                "width_parameter": -1.0,
                "step_counter": 0xffffffff,
                "auto_damping": True,
                "goal_load_n": -1.0}
    return settings, sweep


def prepare_patch_source_test(model, base: dict, *,
                              axes: tuple[Sequence[float], Sequence[float], Sequence[float]] | None = None,
                              structural_records: Sequence[Sequence[float]],
                              case: int, test: int,
                              normal: tuple[float, float, float]):
    """Build fresh full-3D TGM state with zero initial forces and velocities.

    The caller must pass inherited ramp/damping and global adaptive history
    from the preceding native-order test. The history is not part of this
    initial state and must accompany the contact solver checkpoint.
    """
    from .qsa_geometry import geometry_from_tgm
    geometry = geometry_from_tgm(model)
    if case >= 7:
        raise NotImplementedError(
            "Cases 7..10 require native validation of pre-step automatic width after fixed patch-force setup")
    nodes = len(geometry)
    model_axes = tuple(model.axes[key] for key in
                       ("GaugePressure", "CarcassTemperature", "RotationSquared"))
    if axes is not None and tuple(tuple(axis) for axis in axes) != model_axes:
        raise ValueError("Patch structural axes must equal admitted TGM axes")
    axes = model_axes
    base = {**base, "patch_case_target_offsets": patch_test_forces_from_tgm(model)}
    settings, sweep = patch_source_settings(
        base, axes=axes, structural_records=structural_records,
        nodes=nodes, sections=_section_count_from_tgm(model), case=case, test=test,
        normal=normal)
    prepared = prepare_source_state(model, settings, axisymmetric=False)
    zeros = ((0.0, 0.0, 0.0),) * len(prepared.state.positions)
    state = replace(prepared.state, forces=zeros, velocities=zeros,
                    step_counter=0xffffffff,
                    patch_force=tuple(settings["patch_force"]),
                    width_parameter=-1.0)
    return replace(prepared, state=state, plane_magnitudes=(0.0,) * len(zeros)), settings, sweep
