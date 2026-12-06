"""Reuse immutable fresh-source structural preparation within a temperature band."""

from collections import OrderedDict
from dataclasses import replace
import math

from .qsa_automated import prepare_structural_test
from .qsa_step import GasSettings


_REBOUND = frozenset(("gas", "angular_speed_rad_s", "selected_force", "selected_torque", "ramp", "damping"))


def _immutable(value):
    if isinstance(value, dict):
        return tuple(sorted((key, _immutable(item)) for key, item in value.items()))
    if isinstance(value, (tuple, list)):
        return tuple(map(_immutable, value))
    return value


class StructuralPreparationCache:
    """Pass as StructuralPipeline's prepare callback to share source statics.

    Only the fixed-control structural cases use this path. Each returned
    test has its own controls/input dictionary and the original unloaded,
    zero-force dynamic state. Resident solvers own their mutable rotations.
    """

    def __init__(self, max_templates=2, *, prepare_template=None):
        if type(max_templates) is not int or max_templates < 1:
            raise ValueError("Positive structural preparation cache size required")
        self.max_templates = max_templates
        self._prepare_template = prepare_template
        self._templates = OrderedDict()
        self._model = None
        self.hits = self.misses = 0

    @staticmethod
    def _supported(settings):
        gas = settings["gas"]
        force, torque = settings["selected_force"], settings["selected_torque"]
        return (gas.get("fixed_pressure") is True
                and len(force) == len(torque) == 3 and settings["reference_geometry"] is False
                and settings["anchor_stiffness"] == "source_ring_and_rim"
                and settings["plane_stiffness"] == "source_tread"
                and settings["target_x"] == settings["target_z"] == 0.
                and settings["plane_offset"] == -2. and settings["width_parameter"] == -1.
                and tuple(settings["patch_force"]) == (0., 0.) and settings["step_counter"] == 0xffffffff
                and all(math.isfinite(x) for x in (*force, *torque, settings["angular_speed_rad_s"],
                    settings["ramp"], settings["damping"], gas["pressure_pa"], gas["temperature_k"],
                    gas["moles"], gas["rim_volume"])))

    def __call__(self, model, settings, *, axisymmetric):
        if not self._supported(settings):
            return prepare_structural_test(model, settings, axisymmetric=axisymmetric)
        if model is not self._model:
            self._templates.clear()
            self._model = model
        static = _immutable({name: value for name, value in settings.items() if name not in _REBOUND})
        key = (axisymmetric, static)
        template = self._templates.get(key)
        if template is None:
            self.misses += 1
            prepare = self._prepare_template or prepare_structural_test
            template = prepare(model, settings, axisymmetric=axisymmetric)
            self._templates[key] = template
            if len(self._templates) > self.max_templates:
                self._templates.popitem(last=False)
        else:
            self.hits += 1
            self._templates.move_to_end(key)
        inputs = {**template.assembly_inputs, "angular_speed": settings["angular_speed_rad_s"],
                  "selected_force": tuple(settings["selected_force"]),
                  "selected_torque": tuple(settings["selected_torque"])}
        inputs["link_coefficients"] = [tuple(None if link is None else dict(link) for link in row)
                                       for row in inputs["link_coefficients"]]
        state = replace(template.state, ramp=settings["ramp"], damping=settings["damping"])
        return replace(template, state=state, assembly_inputs=inputs, gas=GasSettings(**settings["gas"]))
