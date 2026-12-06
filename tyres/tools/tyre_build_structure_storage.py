"""Use the native source tetrahedra and terminal rotations directly in Ultra-Fast."""

from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
import gzip
import hashlib
import json

import numpy as np

from tyres.tools import tyre_build_structure_mesh as mesh
from tyres.tools.tyre_build_native_sidecar import load_sidecar


class _SourceTetrahedra:
    """Materialize an individual cell's ten immutable records on first access."""

    def __init__(self, records, maps):
        self.records, self.maps = records, maps
        self.tetrahedra = None

    def __len__(self):
        return len(self.records)

    def _values(self):
        if self.tetrahedra is None:
            self.tetrahedra = tuple(
                mesh.TetraRecord(tuple(r[:9]), mesh._triplets(r[9:21]), r[21], r[22], mesh._triplets(m))
                for r, m in zip(self.records.tolist(), self.maps.tolist(), strict=True)
            )
        return self.tetrahedra

    def __iter__(self):
        return iter(self._values())

    def __getitem__(self, i):
        return self._values()[i]


class _SourceMesh(mesh.PackedMesh):
    def __init__(self, library, model, positions, *, temperature, sections, layers):
        super().__init__(library, model, positions, temperature=temperature, sections=sections,
                         layers=layers, materialize=False)
        records = np.ctypeslib.as_array(self.records).reshape(-1, 10, 23)
        maps = np.ctypeslib.as_array(self.maps).reshape(-1, 10, 12)
        self.cells = tuple(
            mesh.PreparedBulkCell(cell.nodes, tuple(positions[j] for j in cell.nodes), self.scales[i],
                                  _SourceTetrahedra(records[i], maps[i]))
            for i, cell in enumerate(self.cells)
        )
        self.groups = tuple(self.cells[start:end] for start, end in zip((0, *self.ends), self.ends))


class StructureSource(mesh.SourcePreparation):
    """Keep structural source templates separate from an eventual Patch consumer."""

    def prepare(self, model, settings, *, axisymmetric):
        if mesh.supports_native_layout(model) and mesh.supports_source(settings):
            try:
                return mesh.fixed_source_template(model, settings, axisymmetric=axisymmetric, bulk=self._bulk)
            except mesh.UnsupportedMeshMaterial:
                pass
        return mesh.prepare_structural_test(model, settings, axisymmetric=axisymmetric)

    def _bulk(self, model, positions, *, temperature, sections, layers):
        xyz = np.ascontiguousarray(positions, dtype=np.float64)
        key = (model.sha256, temperature, sections, layers, hashlib.sha256(xyz).digest())
        if key not in self.meshes:
            self.meshes[key] = _SourceMesh(self.library, model, positions, temperature=temperature,
                                           sections=sections, layers=layers)
            if len(self.meshes) > self.capacity:
                self.meshes.popitem(last=False)
        self.meshes.move_to_end(key)
        entry = self.meshes[key]
        return entry.groups, entry.pairs


class StructureCheckpointWriter:
    @classmethod
    def open(cls, library):
        names = ("rf2_qsa_patch_observer.c", "rf2_qsa_patch_reductions.c", "rf2_qsa_patch_json.cpp")
        try:
            sidecar = load_sidecar(library, "rf2_qsa_fast_io", names)
            return cls(sidecar) if sidecar is not None else None
        except (OSError, ValueError, AttributeError):
            return None

    def __init__(self, sidecar):
        self.identity = dict(binarySha256=sidecar.binary_sha256, manifestSha256=sidecar.manifest_sha256)
        self.encode_array = sidecar.dll.rf2_qsa_json_array
        self.encode_array.argtypes = (ct.c_void_p, ct.c_size_t, ct.POINTER(ct.c_size_t),
                                      ct.c_size_t, ct.c_void_p, ct.c_size_t)
        self.encode_array.restype = ct.c_ssize_t

    def _member(self, array):
        data = np.ascontiguousarray(array, dtype=np.float64)
        dims = (ct.c_size_t * data.ndim)(*data.shape)
        out = ct.create_string_buffer(32 * data.size + 2)
        used = self.encode_array(data.ctypes.data, data.size, dims, data.ndim, out, len(out))
        if used < 0:
            raise ValueError("Nonfinite or incomplete structural checkpoint array")
        return gzip.compress(memoryview(out).cast("B")[:used], compresslevel=2, mtime=0)

    def write(self, path, state, rotations, group_sizes, *, iteration, source_sha256, settings_sha256, observation_mode):
        count = len(state.masses)
        if (rotations.shape != (sum(group_sizes), 10, 9) or
                any(len(rows) != count for rows in (state.positions, state.velocities, state.forces))):
            raise ValueError("Incomplete native structural state")
        header = dict(schema_version=1, kind="dynamic_qsa_checkpoint", iteration=iteration,
                      source_sha256=source_sha256, settings_sha256=settings_sha256, observation_mode=observation_mode)
        controls = {key: getattr(state, key) for key in ("ramp", "step_counter", "damping", "plane_offset",
                                                          "patch_force", "width_parameter")}
        description = "Reconstruct once from source/settings with matching hashes; checkpoint is not a standalone tyre model"

        def compact(value):
            return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("utf-8")

        temporary = path.with_suffix(path.suffix + ".tmp")
        # Contiguous gzip members expand to the ordinary canonical checkpoint.
        with ThreadPoolExecutor(max_workers=4) as pool, temporary.open("wb") as stream:
            parts = [compact(header)[:-1]]
            for name in ("positions", "velocities", "forces", "masses"):
                parts.extend((b',"' + name.encode("ascii") + b'":', pool.submit(self._member, getattr(state, name))))
            parts.extend((b",", compact(controls)[1:-1], b',"bulk_rotations":['))
            offset = 0
            for i, size in enumerate(group_sizes):
                if i:
                    parts.append(b",")
                parts.append(pool.submit(self._member, rotations[offset:offset + size]) if size else b"[]")
                offset += size
            parts.extend((b'],"static_coefficients":', compact(description), b"}"))
            for part in parts:
                stream.write(gzip.compress(part, compresslevel=2, mtime=0) if isinstance(part, bytes) else part.result())
        temporary.replace(path)
