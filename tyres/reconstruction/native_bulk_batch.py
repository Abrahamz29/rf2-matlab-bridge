"""Optional ordered mesh accelerator; returns ordinary immutable QSA records.

No simulation state is hidden in the DLL. The packed cache is disposable and
the returned groups contain every refreshed rotation needed by checkpoints.
"""
import ctypes
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path

from .qsa_bulk import TetraRecord, _vectors


class NativeBulkBatch:
    def __init__(self, path):
        path = Path(path).resolve()
        report = json.loads(path.with_suffix('.build.json').read_text())
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        if digest(path) != report['output_sha256']:
            raise ValueError('Batch DLL hash mismatch')
        source = Path(__file__).resolve().parents[1] / 'tools/native'
        if set(report['sources']) != {'rf2_bulk_batch.c', 'rf2_bulk.c'}:
            raise ValueError('Batch build source inventory')
        for name, value in report['sources'].items():
            if digest(source / name) != value:
                raise ValueError(f'Batch build source mismatch: {name}')
        self.library = ctypes.CDLL(str(path))
        self.function = self.library.rf2_bulk_batch
        double_p = ctypes.POINTER(ctypes.c_double)
        uint_p = ctypes.POINTER(ctypes.c_uint32)
        self.function.argtypes = [ctypes.c_uint32, ctypes.c_uint32, uint_p,
                                  double_p, double_p, double_p, double_p,
                                  double_p, double_p, double_p, ctypes.c_int,
                                  uint_p, double_p]
        self.function.restype = ctypes.c_int
        self.build_report = report
        self.groups = None

    def _pack(self, groups, count):
        if (type(groups) is not tuple or len(groups) != 8 or
                any(type(group) is not tuple for group in groups)):
            raise ValueError('Eight immutable ordered groups required')
        cells = tuple(cell for group in groups for cell in group)
        indices, reference, scales, records, maps = [], [], [], [], []
        for cell in cells:
            if (len(cell.nodes) != 8 or
                    any(type(i) is not int or not 0 <= i < count for i in cell.nodes)):
                raise ValueError('Eight bounded integer cell indices required')
            indices.extend(cell.nodes)
            reference.extend(x for row in _vectors(cell.reference_positions, 8) for x in row)
            scales.append(cell.thermal_scale)
            if len(cell.tetra_records) != 10:
                raise ValueError('Ten tetra records per cell required')
            for record in cell.tetra_records:
                if (type(record) is not TetraRecord or len(record.rotation) != 9 or
                        len(record.gradients) != 4 or any(len(row) != 3 for row in record.gradients) or
                        len(record.geometry_map) != 4 or any(len(row) != 3 for row in record.geometry_map)):
                    raise ValueError('Complete tetra record required')
                records.extend((*record.rotation,
                                *(x for row in record.gradients for x in row),
                                record.lambda_scaled, record.mu_scaled))
                maps.extend(x for row in record.geometry_map for x in row)
        if not cells or not all(math.isfinite(x) for seq in (reference, scales, records, maps) for x in seq):
            raise ValueError('Nonempty finite batch required')
        array = lambda seq: (ctypes.c_double * len(seq))(*seq)
        self.indices = (ctypes.c_uint32 * len(indices))(*indices)
        self.reference, self.scales = array(reference), array(scales)
        self.records, self.maps = array(records), array(maps)
        ends, end = [], 0
        for group in groups:
            end += len(group)
            ends.append(end)
        self.ends = (ctypes.c_uint32 * 8)(*ends)
        self.cells, self.count = cells, count
        self.groups = groups

    def __call__(self, positions, initial_forces, groups, *, refresh_rotations, capture_stages=False):
        p = _vectors(positions, len(positions))
        f = _vectors(initial_forces, len(p))
        if self.groups is not groups or self.count != len(p):
            self._pack(groups, len(p))
        n = len(p) * 3
        a = (ctypes.c_double * n)(*(x for row in p for x in row))
        old = (ctypes.c_double * n)(*(x for row in f for x in row))
        out = (ctypes.c_double * n)()
        snapshots = (ctypes.c_double * (n * 8))() if capture_stages else None
        error = self.function(len(p), len(self.cells), self.indices, a, self.reference,
                              self.scales, self.records, self.maps, old, out,
                              int(bool(refresh_rotations)), self.ends, snapshots)
        if error:
            # An error can leave the packed rotations partially refreshed.
            self.groups = None
            raise ValueError(f'Ordered batch kernel failed: {error}')
        updated = groups
        if refresh_rotations:
            cursor = 0
            result = []
            for group in groups:
                next_group = []
                for cell in group:
                    records = []
                    for t, record in enumerate(cell.tetra_records):
                        offset = cursor * 230 + t * 23
                        records.append(replace(record, rotation=tuple(self.records[offset + j] for j in range(9))))
                    next_group.append(replace(cell, tetra_records=tuple(records)))
                    cursor += 1
                result.append(tuple(next_group))
            updated = tuple(result)
            self.groups = updated
        vectors = lambda values, offset=0: tuple(tuple(values[offset + 3*i + c] for c in range(3)) for i in range(len(p)))
        stages = ({f'bulk_color_{color}': vectors(snapshots, color*n) for color in range(8)}
                  if capture_stages else {})
        return vectors(out), updated, stages
