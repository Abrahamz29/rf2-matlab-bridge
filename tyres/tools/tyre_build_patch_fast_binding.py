"""Rebind verified, immutable source statics within one Ultra Patch session."""

from collections import OrderedDict
from copy import copy, deepcopy
import ctypes as ct
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from weakref import ref

from tyres.reconstruction import qsa_fast_backend
from tyres.reconstruction.qsa_native_inventory import matches_native_sources


_BUFFERS = ("mass_array", "geometry_array", "links", "targets", "anchor_array",
            "plane_array", "normal_array")
_PROFILE = ("inner_geometry", "outer_geometry", "anchor_stiffness", "plane_stiffness", "plane_normal")
_SOURCES = ("rf2_qsa_fast.c", "rf2_bulk_batch.c", "rf2_bulk.c", "rf2_qsa_stages.c")
_SOURCE_DIR = Path(qsa_fast_backend.__file__).resolve().parents[1] / "tools/native"
_MAX_ENTRIES = 3
_BUDGET = 32 * 1024**2


def _private_copy(backend, path):
    """Keep writable ctypes buffers, function objects and diagnostics independent."""
    local = copy(backend)
    for name in _BUFFERS:
        buf = getattr(backend, name)
        setattr(local, name, type(buf).from_buffer_copy(buf))
    local.library = ct.CDLL(str(path))
    for name, symbol in (("force_fn", "rf2_qsa_fast_force"), ("relax_fn", "rf2_qsa_fast_relax")):
        prototype = getattr(backend, name)
        fn = getattr(local.library, symbol)
        fn.argtypes, fn.restype = tuple(prototype.argtypes), prototype.restype
        setattr(local, name, fn)
    local.build_report = deepcopy(backend.build_report)
    local.inputs = local.packed = None
    return local


def _current_library(path, report):
    return (json.loads(path.with_suffix(".build.json").read_bytes()) == report
            and hashlib.sha256(path.read_bytes()).hexdigest() == report["output_sha256"]
            and matches_native_sources(report["sources"], _SOURCE_DIR, _SOURCES))


@dataclass
class _Template:
    mesh: ref
    owners: tuple
    backend: object
    size: int


class PatchFastBinding:
    """Cache only the source fast constructor. Every integration owns fresh state."""

    def __init__(self):
        self._entries = OrderedDict()
        self._size = 0

    def clear(self):
        self._entries.clear()
        self._size = 0

    def bind(self, path, mesh, state, inputs):
        construct = qsa_fast_backend.FastQsaBackend
        source = inputs["bulk_batch_kernel"]
        owners = (state.masses, *(inputs[k] for k in _PROFILE))
        if (state.bulk_groups is not mesh.groups or source is mesh or source.groups is not mesh.groups
                or source.records is mesh.records or inputs.get("reference_geometry", False)
                or any(type(owner) is not tuple for owner in owners)
                or type(inputs["layers"]) is not int or type(inputs["sections"]) is not int):
            return construct(path, state=state, assembly_inputs=inputs)
        try:
            import numpy as np

            # The preparation cache gives each test its own writable link dictionaries.
            # Joining their exact values into the key also distinguishes signed zeros.
            links = json.dumps(inputs["link_coefficients"], sort_keys=True, separators=(",", ":"),
                               allow_nan=False).encode("ascii")
            path = Path(path).resolve()
            key = (path, id(mesh), *map(id, owners), inputs["layers"], inputs["sections"],
                   hashlib.sha256(links).digest())
        except (ImportError, ValueError, TypeError, OSError):
            return construct(path, state=state, assembly_inputs=inputs)

        entry = self._entries.get(key)
        if entry is not None and entry.mesh() is mesh and all(a is b for a, b in zip(owners, entry.owners)):
            try:
                # The ordinary constructor checks and discards these two position-like
                # arrays. Perform the same dimension and finite checks on today's state.
                for v in (state.positions, state.velocities):
                    a = np.asarray(v, dtype=np.float64)
                    if a.shape != (entry.backend.count, 3) or not np.isfinite(a).all():
                        return construct(path, state=state, assembly_inputs=inputs)
                if _current_library(path, entry.backend.build_report):
                    local = _private_copy(entry.backend, path)
                    source._pack(state.bulk_groups, local.count)
                    local.inputs, local.packed = dict(inputs), source
                    self._entries.move_to_end(key)
                    return local
            except (OSError, ValueError, TypeError, OverflowError, MemoryError):
                return construct(path, state=state, assembly_inputs=inputs)

        backend = construct(path, state=state, assembly_inputs=inputs)
        # Identity keys may be reused only for private immutable source data. The
        # public backend still gets an independent mesh and independent writable arrays.
        if (any(type(x) not in (int, float) for x in state.masses)
                or any(type(row) is not tuple or len(row) > 4 or
                       any(type(x) not in (int, float) for x in row) for profile in owners[1:3] for row in profile)
                or any(type(x) not in (int, float) for profile in owners[3:] for x in profile)):
            return backend
        # Charge actual ctypes storage plus room for pinned Python scalar/tuple
        # references. The large prepared-cell groups are owned by the source mesh,
        # held by weakref only. No positions, velocities, forces or rotations are retained.
        size = (sum(ct.sizeof(getattr(backend, k)) for k in _BUFFERS)
                + backend.count * 96 + backend.N * 2048 + 65536)
        if size <= _BUDGET:
            try:
                template = _Template(ref(mesh), owners, _private_copy(backend, path), size)
            except (TypeError, OSError, MemoryError):
                return backend
            old = self._entries.pop(key, None)
            if old is not None:
                self._size -= old.size
            while self._entries and (len(self._entries) >= _MAX_ENTRIES or self._size + size > _BUDGET):
                self._size -= self._entries.popitem(last=False)[1].size
            self._entries[key] = template
            self._size += size
        return backend
