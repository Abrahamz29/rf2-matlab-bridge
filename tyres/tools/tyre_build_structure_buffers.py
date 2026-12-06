"""Fresh-source workspace templates and ordered ring observation for Ultra-Fast."""

import ctypes as ct
from collections import OrderedDict
from copy import copy
from dataclasses import asdict
import math

import numpy as np

from tyres.reconstruction import native_axisymmetric as axis
from tyres.reconstruction.qsa_compliance import RingObservation
from tyres.reconstruction.qsa_preparation import _field


def _ordered_sum(values):
    # The observer adds each value to an initial positive zero in node order.
    ordered = np.empty(values.size + 1)
    ordered[0], ordered[1:] = 0., values
    return np.add.accumulate(ordered)[-1]


def _angles(y, x):
    return np.fromiter(map(math.atan2, y.tolist(), x.tolist()), dtype=float, count=y.size)


class _RingTemplate:
    def __init__(self, masses, factors, inner, outer, sections, layers):
        nodes = len(factors)
        m, f, a, b = (np.asarray(v, dtype=float) for v in (masses, factors, inner, outer))
        if (min(sections, layers, nodes) <= 0 or m.shape != (sections * layers * nodes,)
                or a.shape != (nodes, 2) or b.shape != a.shape or f.shape != (nodes,)
                or not all(np.isfinite(v).all() for v in (a, b, m, f)) or np.any(m < 0.)):
            raise ValueError("Invalid source geometry or masses for the structural ring")
        inverse_sections = 1. / sections
        phi = [(i * 6.283185307179586) * inverse_sections for i in range(sections)]
        fraction = np.array([i / (layers - 1) if layers > 1 else 0. for i in range(layers)])
        profile = (b - a) * fraction[:, None, None] + a
        reference = np.empty((sections, layers, nodes, 3))
        reference[:, :, :, 0] = profile[:, :, 0]
        for component, trig in ((1, math.cos), (2, math.sin)):
            reference[:, :, :, component] = profile[:, :, 1] * np.array([trig(v) for v in phi])[:, None, None]
        ref = reference.reshape(-1, 3)
        self.weights = m * np.tile(f, sections * layers)
        total = _ordered_sum(self.weights)
        if total == 0.:
            raise ValueError("Zero ring weight")
        self.inverse_weight = 1. / total
        self.axes = []
        for first, second, p, q in ((2, 1, 2, 1), (0, 2, 2, 0), (1, 0, 1, 0)):
            self.axes.append((first, second, p, q, _angles(ref[:, first], ref[:, second]),
                              np.sqrt(ref[:, p] * ref[:, p] + ref[:, q] * ref[:, q])))

    def observe(self, positions):
        xyz = np.asarray(positions, dtype=float)
        if xyz.shape != (self.weights.size, 3) or not np.isfinite(xyz).all():
            raise ValueError("Invalid structural ring positions")
        center = np.array([self.inverse_weight * _ordered_sum(self.weights * xyz[:, i]) for i in range(3)])
        cur = xyz - center
        rotation = []
        for first, second, p, q, reference_angle, reference_radius in self.axes:
            delta = _angles(cur[:, first], cur[:, second]) - reference_angle
            delta = np.where(delta >= math.pi, delta - 2. * math.pi,
                             np.where(delta < -math.pi, delta + 2. * math.pi, delta))
            radius = (np.sqrt(cur[:, p] * cur[:, p] + cur[:, q] * cur[:, q]) + reference_radius) * .5
            weight = radius * radius * self.weights
            denominator = _ordered_sum(weight)
            if denominator == 0.:
                raise ValueError("Zero projected rotation weight")
            rotation.append(float(_ordered_sum(weight * delta) / denominator))
        return RingObservation(tuple(center.tolist()), tuple(rotation))


class StructureBuffers:
    """Bound cache lifetime to one grid invocation and retain the original sources."""

    def __init__(self):
        self.axes = OrderedDict()
        self.full = OrderedDict()
        self.rings = OrderedDict()

    @staticmethod
    def _remember(cache, key, value):
        cache[key] = value
        if len(cache) > 4:
            cache.popitem(last=False)

    def observe(self, pipeline, case):
        # Case zero also produces inertia, volume and the lookup profile.
        if case == 0 or pipeline.atan2_fn is not None or pipeline.sin_cos_fn is not None:
            return pipeline.observe(case)
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                return self._observe_ring(pipeline, case)
        except (ArithmeticError, ValueError, TypeError, MemoryError):
            return pipeline.observe(case)

    def _observe_ring(self, pipeline, case):
        inputs = pipeline.prepared.assembly_inputs
        sources = (pipeline.model, pipeline.state.masses, inputs["inner_geometry"], inputs["outer_geometry"])
        dimensions = (inputs["sections"], inputs["layers"])
        key = (*map(id, sources), *dimensions)
        if key not in self.rings:
            factors = tuple(_field(node, "RingAndRim")[0] for node in pipeline.model.nodes)
            ring = _RingTemplate(sources[1], factors, *sources[2:], *dimensions)
            self._remember(self.rings, key, (sources, ring))
        self.rings.move_to_end(key)
        ring = self.rings[key][1].observe(pipeline.state.positions)
        return dict(test_index=case, ring=asdict(ring), completion=asdict(pipeline.last_completion),
                    observation_state="integration buffer before controller display expansion")

    def axis(self, library, prepared, state, contact):
        inputs = prepared.assembly_inputs
        sources = (state.positions, state.velocities, state.forces, state.masses, state.bulk_groups, contact)
        key = (library, *map(id, sources))
        boundary = tuple(inputs[name] for name in ("layers", "sections", "inner_geometry", "outer_geometry",
                                                    "anchor_stiffness", "plane_stiffness", "link_coefficients"))
        item = self.axes.get(key)
        if item is None or item[2] != boundary:
            trial = axis.NativeAxisymmetric(library, prepared, state, contact)
            lengths = (3 * trial.count, 3 * trial.count, 3 * trial.count, trial.count,
                       230 * len(trial._locations), 3 * trial.active)
            blocks = []
            for length, (name, _) in zip(lengths, axis.State._fields_):
                array = ct.c_double * length
                blocks.append(ct.string_at(getattr(trial._state, name), ct.sizeof(array)))
            template = copy(trial)
            template._state = None
            self._remember(self.axes, key, (template, blocks, boundary, sources))
            return trial
        # Only immutable, hash-verified fresh source templates reach this method.
        # The six C arrays are private, including rotations and previous forces.
        self.axes.move_to_end(key)
        template, blocks, _, _ = item
        if (not prepared.gas.fixed_pressure or inputs["reference_geometry"]
                or inputs["target_x"] != 0. or inputs["target_z"] != 0.
                or type(state.step_counter) is not int or not 0 <= state.step_counter <= 0xFFFFFFFF
                or not 0. <= state.ramp <= 1. or not all(map(math.isfinite, (state.damping, state.plane_offset)))
                or state.patch_force != (0., 0.) or state.width_parameter != -1.):
            return axis.NativeAxisymmetric(library, prepared, state, contact)
        trial = copy(template)
        trial._template = state
        arrays = [(ct.c_double * (len(block) // ct.sizeof(ct.c_double))).from_buffer_copy(block) for block in blocks]
        trial._state = axis.State(*arrays, state.step_counter, state.ramp, state.damping, state.plane_offset)
        trial._settings = axis.Settings(inputs["angular_speed"], prepared.gas.pressure_pa, inputs["outer_pressure"],
                                        axis.TRIPLE(*inputs["plane_normal"]), axis.TRIPLE(*inputs["selected_force"]),
                                        axis.TRIPLE(*inputs["selected_torque"]), 0., 0., 1)
        return trial

    def bind(self, source, pipeline, fallback_bulk):
        state = pipeline.state
        inputs = pipeline.prepared.assembly_inputs
        sources = (state.bulk_groups, state.positions, state.masses, state.velocities)
        key = tuple(map(id, sources))
        rebound = {"angular_speed", "selected_force", "selected_torque", "bulk_batch_kernel", "bulk_force_kernel"}
        boundary = {k: v for k, v in inputs.items() if k not in rebound}
        item = self.full.get(key)
        if item is None or item[2] != boundary:
            bound, fast = source.bind(pipeline, fallback_bulk)
            if hasattr(fast.packed, "private_copy"):
                template = copy(fast)
                template.packed = fast.packed.private_copy()
                self._remember(self.full, key, (template, sources, boundary))
            return bound, fast
        self.full.move_to_end(key)
        template = item[0]
        fast = copy(template)
        fast.packed = template.packed.private_copy()
        inputs.pop("bulk_force_kernel", None)
        inputs["bulk_batch_kernel"] = fast.packed
        fast.inputs = dict(inputs)
        return inputs, fast
