"""Private normal-prediction workspaces retained within one admitted Ultra session."""

import ctypes as ct
from array import array
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path
import struct

from tyres.reconstruction.qsa_patch_resident import Config, DP, Initial, NATIVE_SOURCES, ResidentPatch, View
from tyres.tools.tyre_build_native_sidecar import load_sidecar
from tyres.tools.tyre_build_patch_fast_binding import _current_library


_PROFILE = ("inner_geometry", "outer_geometry", "anchor_stiffness", "plane_stiffness", "plane_normal")
_MAX_SLOTS = 6
_BUDGET = 320 * 1024**2
_OPTIONAL_ERRORS = (ValueError, TypeError, OSError, AttributeError, KeyError, OverflowError, MemoryError)


def _slot_bytes(node_count, cell_count):
    return node_count * (24 * 8 + 512) + cell_count * ((360 + 375) * 8 + 32 + 256) + 1024**2


def normal_group_fits(node_count, cell_count, target_count):
    """Whether all these independently bound predictions could fit the pool."""
    return (0 < target_count <= _MAX_SLOTS and node_count > 0 and cell_count > 0
            and target_count * _slot_bytes(node_count, cell_count) <= _BUDGET)


def pool_library(workspace):
    """Return a verified optional sidecar, or None for the ordinary per-test path."""
    if not hasattr(workspace, "_normal_pool_library"):
        lib = None
        try:
            lib = load_sidecar(workspace.path, "rf2_qsa_patch_static_pool",
                               ("rf2_qsa_patch_static_pool.c", "rf2_qsa_patch_static.c", *NATIVE_SOURCES))
            if lib is not None:
                handle = ct.c_void_p
                for name, result, args in (
                    ("create", ct.c_int, (ct.POINTER(Config), ct.POINTER(Initial), *([DP]*5), ct.POINTER(handle))),
                    ("set_worker_count", ct.c_int, (handle, ct.c_uint)),
                    ("get_view", ct.c_int, (handle, ct.POINTER(View))),
                    ("destroy", None, (handle,)),
                    ("static_force", ct.c_int, (handle, ct.c_int, DP, DP)),
                    ("static_set_normal_plane", ct.c_int, (handle, ct.c_double, ct.c_double)),
                ):
                    fn = getattr(lib.dll, "rf2_patch_" + name)
                    fn.argtypes, fn.restype = args, result
        except _OPTIONAL_ERRORS:
            lib = None
        workspace._normal_pool_library = lib
    return workspace._normal_pool_library


def _signature(mesh, target):
    state, prepared = target.state, target.prepared
    inputs = prepared.assembly_inputs
    owners = (mesh, state.masses, state.positions, state.velocities, state.forces,
              *(inputs[k] for k in _PROFILE))
    if (state is not prepared.state or state.bulk_groups is not mesh.groups
            or any(type(a) is not tuple for a in owners[1:])
            or not prepared.gas.fixed_pressure or any(state.patch_force)
            or inputs["target_x"] or inputs["target_z"] or target.steps or target.resumed_manifest_sha256
            or not math.isfinite(state.plane_offset)
            or struct.pack("=d", state.plane_offset) != struct.pack("=d", target.settings["plane_offset"])):
        return None
    controls = {k: v for k, v in target.settings.items() if k != "plane_offset"}
    facade = {k: v for k, v in inputs.items() if k not in _PROFILE}
    # Profiles and masses are immutable source tuples. Include their exact numeric
    # contents as well as receiver identity. Fresh link facades are checked by value.
    h = hashlib.sha256(json.dumps((controls, facade, asdict(prepared.gas), state.patch_force,
                                   state.width_parameter, state.step_counter, *(inputs[k] for k in _PROFILE)),
                                  sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
    h.update(array("d", state.masses))
    # The canonical source arrays are ctypes buffers, so verify their actual
    # current bytes on every hit, including insert order, maps and material.
    cells = len(mesh.cells)
    for k, length, scalar in (("indices", 8*cells, ct.c_uint32), ("ends", 8, ct.c_uint32),
                              ("scales", cells, ct.c_double), ("reference", 24*cells, ct.c_double),
                              ("maps", 120*cells, ct.c_double), ("records", 230*cells, ct.c_double)):
        buf = getattr(mesh, k)
        if type(buf) is not scalar * length:
            return None
        h.update(buf)
    return (tuple(map(id, owners)), h.digest()), owners


@dataclass
class _Slot:
    owners: tuple
    residual: object


class NormalPredictionPool:
    """A per-session pool. A single worker team runs, and each borrow starts with a fresh force."""

    def __init__(self, library):
        self.library = library
        self.slots = {}
        self.active = None
        self.charged = 0

    def close(self):
        for slot in self.slots.values():
            slot.residual.static.close()
        self.slots.clear()
        self.active = None
        self.charged = 0

    def park(self):
        if self.active is not None:
            try:
                self.active.residual.static.set_worker_count(1)
                self.active = None
            except _OPTIONAL_ERRORS:
                self.close()

    def _source_mesh(self, session, groups):
        for mesh in session.source.preparation.meshes.values():
            if mesh.groups is groups:
                return mesh
        # A temperature entry can leave the preparation's LRU while a template
        # still uses those exact immutable source groups. An existing pool slot
        # retains the authenticated mesh owner and all its original arrays.
        return next((slot.owners[0] for slot in self.slots.values()
                     if slot.owners[0].groups is groups), None)

    def bind(self, session, target, np, diagnostics, deadline, force_class):
        """Return None on unsupported input; the caller then binds the original workspace."""
        try:
            mesh = self._source_mesh(session, target.state.bulk_groups)
            if mesh is None:
                return None
            signature = _signature(mesh, target)
            if signature is None:
                return None
            key, owners = signature
            slot = self.slots.get(key)
            if self.active is not None and self.active is not slot:
                self.park()
                slot = self.slots.get(key)
            if slot is not None:
                f = slot.residual
                if (not all(a is b for a, b in zip(slot.owners, owners, strict=True))
                        or not _current_library(Path(f.fast.library._name), f.fast.build_report)):
                    return None
                f.static.set_worker_count(session.workers)
                c = f.config
                code = self.library.dll.rf2_patch_static_set_normal_plane(
                    f.static.handle, c.plane_offset, target.state.plane_offset)
                if code:
                    self.close()
                    return None
                c.plane_offset = target.state.plane_offset
                f.deadline, f.diagnostics = deadline, diagnostics
            else:
                # Charge native arenas, potentially pinned source material and Python
                # geometry, backend buffers and fixed overhead. Oversized/unretained
                # conditions keep using the ordinary short-lived binding.
                count, cells = mesh.count, len(mesh.cells)
                cost = _slot_bytes(count, cells)
                if len(self.slots) >= _MAX_SLOTS or self.charged + cost > _BUDGET:
                    return None
                bulk, arguments = session.native_arguments(target)
                if bulk is mesh or bulk.records is mesh.records or bulk.groups is not mesh.groups:
                    return None
                # The ordinary constructor may have repacked these groups after
                # their source-mesh LRU eviction. Prove matching native bytes once
                # before a slot can bind the source signature on subsequent planes.
                for field in ("indices", "ends", "reference", "scales", "maps", "records"):
                    initial, actual = getattr(mesh, field), getattr(bulk, field)
                    if initial is not actual and not np.array_equal(
                            np.ctypeslib.as_array(initial).view(np.uint8),
                            np.ctypeslib.as_array(actual).view(np.uint8)):
                        return None
                trial = ResidentPatch(self.library, **arguments)
                try:
                    trial.set_worker_count(session.workers)
                    f = force_class(np, trial.config, arguments["fast"], target.state.positions,
                                    diagnostics, deadline, session.source.workspace, prepared=trial)
                    # The sidecar has copied every record. Its static evaluator uses
                    # the owned view and refreshes all ten tetrahedra on every call.
                    bulk.records = None
                    slot = _Slot(owners, f)
                    self.slots[key] = slot
                    self.charged += cost
                except BaseException:
                    trial.close()
                    raise
            self.active = slot
            return f
        except _OPTIONAL_ERRORS:
            self.close()
            return None
