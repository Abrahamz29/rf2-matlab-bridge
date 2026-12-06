"""Reuse immutable source preparation within an admitted Patch grid.

A caller must supply its already admitted TGM and structural profiles. This
process-local cache has no persistence or checkpoint-loading API. Cold entries
use the original preparation (including its initial observation/validation).
Only compatible warm entries skip that discarded observation and source rebuild.
"""
from dataclasses import replace
import json
from types import MappingProxyType

from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import (
    _section_count_from_tgm, patch_source_settings, patch_test_forces_from_tgm,
    prepare_patch_source_test,
)
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_patch_force_defaults_v2 import patch_test_forces_v2
from tyres.reconstruction.qsa_step import GasSettings


# These settings do not construct mass, source positions, material records,
# links, plane stiffness or anchor stiffness. Rebind every affected output.
_DYNAMIC = frozenset(("ramp", "damping", "plane_offset", "patch_force", "gas",
                      "angular_speed_rad_s", "patch_case_target_offsets"))


def _seal_inputs(inputs):
    sealed = dict(inputs)
    sealed["link_coefficients"] = tuple(tuple(None if item is None else MappingProxyType(dict(item))
                                             for item in row) for row in inputs["link_coefficients"])
    return MappingProxyType(sealed)


def _copy_inputs(inputs, angular_speed):
    # Give callers a fresh mutable facade; all mesh-sized data are tuples of
    # frozen dataclasses. Link dictionaries are small and never shared writable.
    result = dict(inputs)
    result["link_coefficients"] = [tuple(None if item is None else dict(item) for item in row)
                                   for row in inputs["link_coefficients"]]
    result["angular_speed"] = angular_speed
    return result


class PatchPreparationCache:
    def __init__(self, model, structural_records, *, source_preparation=None):
        model.require_valid()
        self._model = model
        self._source_sha256 = model.sha256
        self._profiles = tuple(tuple(row) for row in structural_records)
        self._axes = tuple(tuple(model.axes[key]) for key in
                           ("GaugePressure", "CarcassTemperature", "RotationSquared"))
        self._nodes = len(geometry_from_tgm(model))
        self._sections = _section_count_from_tgm(model)
        self._force_defaults = (patch_test_forces_from_tgm(model), patch_test_forces_v2(model))
        self._source_preparation = source_preparation
        self._templates = {}
        self.hits = self.misses = 0

    def prepare(self, base, *, case, test, normal=(0., 1., 0.)):
        """Return the same (PreparedSourceState, settings, sweep) as source setup."""
        if self._model.sha256 != self._source_sha256:
            raise ValueError("The cache source identity changed")
        settings, sweep = patch_source_settings(
            {**base, "patch_case_target_offsets": self._force_defaults[case >= 7]},
            axes=self._axes, structural_records=self._profiles, nodes=self._nodes,
            sections=self._sections, case=case, test=test, normal=normal)
        # Conservative key: every setting not explicitly rebound participates,
        # including temperature, transition controls, normal and unknown keys.
        key = json.dumps({k: v for k, v in settings.items() if k not in _DYNAMIC},
                         sort_keys=True, separators=(",", ":"), allow_nan=False)
        template = self._templates.get(key)
        if template is None:
            prepared = None
            if self._source_preparation is not None:
                # The original Patch reset discards the initial force/width getter.
                # Only the mesh is shared; each return below restores its commanded
                # signed force, plane, gas, ramp and damping from this test.
                neutral = {**settings, "patch_force": (0., 0.)}
                candidate = self._source_preparation.prepare(self._model, neutral, axisymmetric=False)
                if any(mesh.groups is candidate.state.bulk_groups for mesh in self._source_preparation.meshes.values()):
                    prepared = candidate
            if prepared is None:
                fn = prepare_fixed_force_patch_source_test if case >= 7 else prepare_patch_source_test
                prepared, reference_settings, reference_sweep = fn(self._model, base,
                    structural_records=self._profiles, case=case, test=test, normal=normal)
                if settings != reference_settings or sweep != reference_sweep:
                    raise ValueError("Cached settings construction differs from source setup")
            template = replace(prepared, assembly_inputs=_seal_inputs(prepared.assembly_inputs))
            self._templates[key] = template
            self.misses += 1
        else:
            self.hits += 1
        state = replace(template.state, ramp=settings["ramp"], damping=settings["damping"],
                        plane_offset=settings["plane_offset"], patch_force=tuple(settings["patch_force"]))
        return replace(template, state=state, gas=GasSettings(**settings["gas"]),
                       assembly_inputs=_copy_inputs(template.assembly_inputs, settings["angular_speed_rad_s"])), settings, sweep
