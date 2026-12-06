"""C patch-load queries with once-per-decoded-table float32 preparation."""

from collections import OrderedDict
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
from pathlib import Path

from runtime_c_primitives_adapter import CRuntimePrimitives
from tyres.reconstruction import runtime_first_bristle

D = ct.c_double
F = ct.c_float
I = ct.c_int


class Controls(ct.Structure):
    _fields_ = [(name, D) for name in ("angle_min", "angle_max", "depth_inverse", "angle_inverse")]


class Trace(ct.Structure):
    _fields_ = [(name, I) for name in ("lookup", "lateral_index", "depth_index")] + [
        ("corner_offsets", I * 4),
        *((name, D) for name in ("s", "q", "fraction", "depth_fraction")),
        ("corner_contributions", (D * 5) * 4), ("corners", D * 4),
        *((name, D) for name in ("low", "high", "half_load")),
    ]


class CPatchLoad:
    source_files = ("rf2_runtime_patch_load.c", "rf2_runtime_patch_load.h")

    def __init__(self, library):
        self.evaluate = library.rf2_rt_patch_half_load
        self.evaluate.argtypes = [D, I, ct.POINTER(D), ct.POINTER(D), ct.POINTER(Controls),
                                  ct.POINTER(F), ct.POINTER(I), ct.POINTER(F), ct.POINTER(Trace)]
        self.evaluate.restype = I
        self.validate = library.rf2_rt_patch_load_validate
        self.validate.argtypes = [ct.POINTER(F)]
        self.validate.restype = I
        self.tables = OrderedDict()
        self.calls = 0
        self.packed_tables = 0

    def _pack_table(self, table):
        if not isinstance(table, tuple) or len(table) != 1716:
            raise ValueError("An immutable, 1716-float material table is required.")
        key = id(table)
        if key in self.tables:
            self.tables.move_to_end(key)
            return self.tables[key][1]
        packed = (F * 1716)(*table)
        if self.validate(packed) != 0:
            raise ValueError("Nonfinite prepared material table.")
        self.tables[key] = (table, packed)
        self.packed_tables += 1
        if len(self.tables) > 7:
            self.tables.popitem(last=False)
        return packed

    def query(self, *, depth, state_code, tangent1, angular_direction, runtime, table, weights):
        result = Trace()
        if depth <= 0.0 and state_code == 0:
            status = self.evaluate(depth, state_code, None, None, None, None, None, None, ct.byref(result))
        else:
            if len(tangent1) != 3 or len(angular_direction) != 3 or len(weights) != 5:
                raise ValueError("Three-component geometry and five prepared weights required.")
            controls = Controls(*(runtime[key] for key in ("11b8", "11c0", "11c8", "11d0")))
            packed = self._pack_table(table)
            lanes = (I * 5)(*(row["index"] for row in weights))
            gains = (F * 5)(*(row["weight"] for row in weights))
            status = self.evaluate(depth, state_code, (D * 3)(*tangent1), (D * 3)(*angular_direction),
                                   ct.byref(controls), packed, lanes, gains, ct.byref(result))
        if status != 0:
            raise ValueError(f"C patch load rejected the prepared query: {status}")
        self.calls += 1
        if not result.lookup:
            return {"branch": "new_nonpenetrating", "half_load": result.half_load}
        return dict(branch="patch_lookup", s=result.s, q=result.q, lateral_index=result.lateral_index,
                    depth_index=result.depth_index, fraction=result.fraction, depth_fraction=result.depth_fraction,
                    corner_offsets=tuple(result.corner_offsets), corners=list(result.corners),
                    corner_contributions=[list(corner) for corner in result.corner_contributions],
                    low=result.low, high=result.high, half_load=result.half_load)

    @contextmanager
    def installed(self, query=None):
        """Scoped R1 replay hook. Each MATLAB run owns a separate process."""
        previous = runtime_first_bristle.patch_half_load
        runtime_first_bristle.patch_half_load = self.query if query is None else query
        try:
            yield
        finally:
            runtime_first_bristle.patch_half_load = previous


class CRuntimePatchPrimitives(CRuntimePrimitives):
    def __init__(self, dll):
        super().__init__(dll)
        manifest = json.loads(self.path.with_name("manifest.json").read_text())
        native = Path(__file__).parent / "native"
        for name in CPatchLoad.source_files:
            if manifest["sources"].get(name) != hashlib.sha256((native / name).read_bytes()).hexdigest():
                raise ValueError(f"Native patch-load build is stale: {name}")
        self.patch_load = CPatchLoad(self.lib)
        self.kernel_calls.update(patch_half_load=0, patch_material_uploads=0)

    @contextmanager
    def installed(self):
        try:
            with super().installed(), self.patch_load.installed():
                yield self
        finally:
            self.kernel_calls["patch_half_load"] = self.patch_load.calls
            self.kernel_calls["patch_material_uploads"] = self.patch_load.packed_tables
