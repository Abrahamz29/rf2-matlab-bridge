"""Read a confirmed axisymmetric state before the controller expands its display."""

import numpy as np

from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_lookup_profile_direction import build_mesh, profile_direction
from tyres.reconstruction.qsa_preparation import _field
from tyres.tools.tyre_build_structure_buffers import _ordered_sum


class NativeAxisView:
    """Keep the live native owner until the next test or full checkpoint snapshot."""

    def __init__(self, solver):
        if solver._failed:
            raise RuntimeError("The native axisymmetric state is unavailable")
        self.solver = solver
        native = solver._state
        self.masses = solver._template.masses
        self.patch_force, self.width_parameter = solver._template.patch_force, solver._template.width_parameter
        self.ramp, self.damping = native.ramp, native.damping
        self.step_counter, self.plane_offset = native.counter, native.plane_offset
        for name in ("positions", "velocities", "forces"):
            values = np.ctypeslib.as_array(getattr(native, name), shape=(3 * solver.count,))
            view = values.reshape(-1, 3)
            view.flags.writeable = False
            setattr(self, name, view)

    def materialize(self):
        state, _ = self.solver.get_state()
        return state

    @property
    def bulk_groups(self):
        return self.materialize().bulk_groups


def _inertia(positions, center, weights):
    offset = positions - center
    square = offset * offset
    return tuple(float(_ordered_sum((square[:, a] + square[:, b]) * weights))
                 for a, b in ((1, 2), (0, 2), (0, 1)))


class StructuralObservation:
    def __init__(self, buffers):
        self.buffers = buffers
        self.profile_key = self.neighbors = None

    def observe(self, pipeline, case):
        if (case != 0 or not isinstance(pipeline.state, NativeAxisView)
                or pipeline.atan2_fn is not None or pipeline.sin_cos_fn is not None):
            return self.buffers.observe(pipeline, case)
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                return self._unloaded(pipeline)
        except (ArithmeticError, ValueError, TypeError, MemoryError):
            return pipeline.observe(case)

    def _unloaded(self, pipeline):
        state, inputs = pipeline.state, pipeline.prepared.assembly_inputs
        xyz = state.positions
        sections, layers = inputs["sections"], inputs["layers"]
        inner, outer = inputs["inner_geometry"], inputs["outer_geometry"]
        nodes = len(inner)
        if min(sections, layers, nodes) < 2:
            raise ValueError("Inner and outer surfaces and two neighboring sectors required")

        # The ring checks the entire position array, including the inactive sectors.
        row = self.buffers._observe_ring(pipeline, 0)
        center = np.asarray(row["ring"]["center"])
        mass = np.asarray(state.masses)
        inverse_mass = 1. / _ordered_sum(mass)
        mass_center = np.asarray([inverse_mass * _ordered_sum(mass * xyz[:, i]) for i in range(3)])
        factors = tuple(_field(node, "RingAndRim")[0] for node in pipeline.model.nodes)
        ring_weights = mass * np.tile(factors, sections * layers)
        # The original symmetric integral visits the first sector and its neighbor,
        # then applies the actual section count before subtracting the rim volume.
        sector = air_volume(xyz[:2 * layers * nodes].tolist(), tuple(p[0] for p in inner),
                            section_count=2, layer_count=layers, rim_volume=0., axisymmetric=True)
        six_volume = sector.sector_sums[0] * sections
        volume = six_volume * 0.16666666666666666 - pipeline.prepared.gas.rim_volume
        row["header0_11"] = (*_inertia(xyz, mass_center, mass), float(center[0]), row["ring"]["rotation"][0],
                             *_inertia(xyz, center, ring_weights), volume, 0., 0., 0.)

        start = (layers - 1) * nodes
        key = (tuple(inner), tuple(outer), sections, layers)
        if key != self.profile_key:
            mesh = build_mesh(inner, outer, section_count=sections, layer_count=layers)
            self.neighbors = tuple(mesh[start + i].neighbors for i in range(nodes))
            self.profile_key = key
        profile = []
        for i, neighbors in enumerate(self.neighbors):
            point = tuple(xyz[start + i].tolist())
            direction = profile_direction(point, tuple(tuple(xyz[j].tolist()) if j is not None else None
                                                       for j in neighbors))
            profile.extend((point[0], point[1], direction[0], direction[1]))
        row["lookup_profile_f64"] = tuple(profile)
        return row
