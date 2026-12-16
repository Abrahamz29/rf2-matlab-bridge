"""Publish confirmed native Patch states through the existing V6 JSON schema."""
from __future__ import annotations

from array import array
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from dataclasses import dataclass
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import struct
from types import SimpleNamespace

from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_convergence import CompletionMetric
from tyres.reconstruction.qsa_observers import ring_rotation
from tyres.reconstruction.qsa_patch_contact_solver import PatchContactProgress
from tyres.reconstruction.qsa_patch_test_record import PatchTestSummary
from tyres.reconstruction.qsa_volume import sum_contact_normal_force
from tyres.tools import patch_contact_checkpoint_v6 as v6
from tyres.tools.tyre_build_native_sidecar import load_sidecar


_COMPACT = dict(allow_nan=False, separators=(",", ":"))
_STATIC = "Reconstruct once from source/settings with matching hashes; checkpoint is not a standalone tyre model"
_XYZ = struct.Struct("=3d")
_SOURCES = ("rf2_qsa_patch_observer.c", "rf2_qsa_patch_json.cpp")


@dataclass(frozen=True)
class ConfirmedState:
    # Successor and observation consumers use the ordinary tuples. The V6
    # writer consumes the owned C-array copies, including the final rotations.
    positions: tuple
    forces: tuple
    masses: tuple
    ramp: float
    step_counter: int
    damping: float
    plane_offset: float
    patch_force: tuple
    width_parameter: float
    position_bytes: bytes
    velocity_bytes: bytes
    force_bytes: bytes
    rotation_bytes: bytes
    group_cells: tuple


def confirmed_progress(trial, *, short_metric=None):
    """Capture a successful pilot before its native view is released."""
    if getattr(trial.library, "fast_io", None) is None:
        return None
    if short_metric is not None and trial.steps in (20, 40):
        return converged_progress(trial, short_metric=short_metric)
    if trial.steps != 100:
        raise ValueError("A confirmed native 100-step Patch is required")
    return converged_progress(trial)


def converged_progress(trial, *, short_metric=None):
    """Capture a completed native Patch boundary before it is materialized or reset."""
    io = getattr(trial.library, "fast_io", None)
    if io is None:
        return None
    short = short_metric is not None
    if short and (trial.steps not in (20, 40) or not short_metric.complete or trial.recent_completion is not None):
        raise ValueError("Invalid shortened Patch confirmation")
    if not short and (trial.steps <= 0 or trial.steps % 100 or trial.recent_completion is None
                      or not trial.recent_completion.complete):
        raise ValueError("A complete native Patch convergence boundary is required")
    trial._read_view()
    view = trial.view
    steps, complete, valid, _, counter, _ = view.status
    group_cells = tuple(map(len, trial.state.bulk_groups))
    count = view.count
    if (steps != trial.steps or (bool(valid), bool(complete)) != (not short, not short) or counter != steps - 1
            or count != len(trial.state.masses) or len(group_cells) != 8
            or sum(group_cells) != view.cell_count or not view.cell_count):
        raise ValueError("Confirmed native Patch dimensions or counters differ")
    tetra_count = view.cell_count * 10
    rotations = ct.create_string_buffer(9 * tetra_count * 8)
    if io.dll.rf2_qsa_copy_patch_rotations(view.records, tetra_count, rotations, 9 * tetra_count):
        raise ValueError("Cannot copy confirmed Patch rotations")
    positions, velocities, forces = (ct.string_at(ptr, _XYZ.size * count)
                                    for ptr in (view.positions, view.velocities, view.forces))
    state = ConfirmedState(tuple(_XYZ.iter_unpack(positions)), tuple(_XYZ.iter_unpack(forces)), trial.state.masses,
        view.control[0], counter, view.control[1], trial.state.plane_offset, trial.feedback.patch_force,
        trial.feedback.width_parameter, positions, velocities, forces, rotations.raw, group_cells)
    current, previous, prior, reference, stagnant = view.history
    history = AdaptiveHistory(int(current), previous, prior, reference, int(stagnant))
    return PatchContactProgress(state, tuple(view.contact[:count]), history, steps, short_metric if short else trial.recent_completion,
                                "converged_block", trial.getter_calls)


class FastPatchIO:
    @classmethod
    def open(cls, library, angles):
        # Both published source inventories are checked in full, including
        # binary, manifest and runtime dependency digests. The old DLL has
        # the same ring/writer ABI and uses the Python volume and force metric.
        try:
            sidecar = load_sidecar(library, "rf2_qsa_fast_io", (*_SOURCES, "rf2_qsa_patch_reductions.c"))
            reductions = True
        except ValueError:
            sidecar = load_sidecar(library, "rf2_qsa_fast_io", _SOURCES)
            reductions = False
        return cls(sidecar, angles, reductions) if sidecar is not None else None

    def __init__(self, sidecar, angles, reductions):
        self.dll = sidecar.dll
        self.has_reductions = reductions
        self.identity = dict(binarySha256=sidecar.binary_sha256, manifestSha256=sidecar.manifest_sha256)
        self.high = array("d", angles.high)
        self.low = array("d", angles.low)
        if len(self.high) != 241 or len(self.low) != 241:
            raise ValueError("Expected the complete verified CRT angle tables")
        pointer, size = ct.c_void_p, ct.c_size_t
        functions = [
            ("rf2_qsa_patch_ring", ct.c_int, (size,) * 4 + (pointer,) * 9),
            ("rf2_qsa_copy_patch_rotations", ct.c_int, (pointer, size, pointer, size)),
            ("rf2_qsa_json_array", ct.c_ssize_t, (pointer, size, ct.POINTER(size), size, pointer, size)),
        ]
        if reductions:
            functions.extend((
                ("rf2_qsa_patch_air_volume", ct.c_int, (pointer, size, size, size, size, pointer, ct.c_double, pointer)),
                ("rf2_qsa_patch_force_norms", ct.c_int, (pointer, size, pointer)),
            ))
        for name, result, arguments in functions:
            function = getattr(self.dll, name)
            function.restype = result
            function.argtypes = arguments

    def ring_rotation(self, positions, masses, factors, inner, outer, *, section_count,
                      layer_count, atan2_fn, sin_cos_fn, _points=None):
        # Bound table, positions, mesh dimensions and traversal order match
        # ring_rotation. Its complete Python path handles rare IEEE corners.
        n = len(factors)
        count = len(positions)
        if (section_count <= 0 or layer_count <= 0 or n <= 0 or count != section_count * layer_count * n
                or len(masses) != count or len(inner) != n or len(outer) != n
                or any(len(row) != 3 for row in positions) or any(len(row) != 2 for row in inner)
                or any(len(row) != 2 for row in outer)):
            raise ValueError("Patch ring dimensions differ")
        points = array("d", itertools.chain.from_iterable(positions)) if _points is None else _points
        inside = array("d", itertools.chain.from_iterable(inner))
        outside = array("d", itertools.chain.from_iterable(outer))
        if len(points) != 3 * count or len(inside) != 2 * n or len(outside) != 2 * n:
            raise ValueError("Patch ring coordinate dimensions differ")
        inverse = 1. / section_count
        trig = array("d", itertools.chain.from_iterable(
            sin_cos_fn((s * 6.283185307179586) * inverse) for s in range(section_count)))
        result = array("d", [0., 0., 0.])
        buffers = (points, array("d", masses), array("d", factors), inside, outside,
                   trig, self.high, self.low, result)
        if self.dll.rf2_qsa_patch_ring(count, section_count, layer_count, n,
                                      *(buf.buffer_info()[0] for buf in buffers)) == 0:
            return SimpleNamespace(rotation=tuple(result))
        return ring_rotation(positions, masses, factors, inner, outer, section_count=section_count,
                             layer_count=layer_count, atan2_fn=atan2_fn, sin_cos_fn=sin_cos_fn)

    def summary(self, *, positions, masses, contact_loads, profile_factors, inner_geometry, outer_geometry,
                section_count, layer_count, pressure_pa, outer_pressure_pa, carcass_temperature_k,
                angular_speed_rad_s, rim_volume_m3, completed, atan2_fn, sin_cos_fn):
        if completed is not True or section_count < 13 or len(contact_loads) != len(positions):
            raise ValueError("A complete Y-up Patch and its contact loads are required")
        points = array("d", itertools.chain.from_iterable(positions))
        rotation = self.ring_rotation(positions, masses, profile_factors, inner_geometry, outer_geometry,
            section_count=section_count, layer_count=layer_count, atan2_fn=atan2_fn, sin_cos_fn=sin_cos_fn,
            _points=points).rotation
        normal_angle = atan2_fn(0., 1.)
        header = (rotation[0], 6.283185307179586 / section_count, pressure_pa - outer_pressure_pa,
                  carcass_temperature_k, angular_speed_rad_s * angular_speed_rad_s, normal_angle,
                  rotation[2] + normal_angle) + (0.,) * 9
        if self.has_reductions:
            inner_x = array("d", (point[0] for point in inner_geometry))
            result = ct.c_double()
            status = self.dll.rf2_qsa_patch_air_volume(points.buffer_info()[0], len(positions), len(inner_x),
                layer_count, section_count, inner_x.buffer_info()[0], rim_volume_m3, ct.byref(result))
            if status:
                raise ValueError("Invalid Patch geometry or air volume")
            volume = result.value
        else:
            volume = air_volume(positions, tuple(point[0] for point in inner_geometry), section_count=section_count,
                                layer_count=layer_count, rim_volume=rim_volume_m3).volume
        load = sum_contact_normal_force(contact_loads)
        if not all(map(math.isfinite, (*header, volume, load))):
            raise ValueError("Nonfinite Patch observation")
        return PatchTestSummary(header, (load, volume), rotation)

    def completion(self, force_bytes, total_mass, count):
        """Independently recompute the full-state residual from the V6 force buffer."""
        if count <= 0 or len(force_bytes) != count * _XYZ.size or not math.isfinite(total_mass) or total_mass < 0:
            raise ValueError("Invalid terminal force array or mass")
        norms = (ct.c_double * 2)()
        if self.dll.rf2_qsa_patch_force_norms(ct.c_char_p(force_bytes), count, norms):
            raise ValueError("Nonfinite terminal force norm")
        summed, maximum = norms
        mean = summed / count
        error = maximum + mean
        threshold = (total_mass + 8.0) * .001
        complete = error <= threshold
        progress = 100.0 if complete else math.sqrt(threshold / error) * 100.0
        return CompletionMetric(summed, summed, maximum, mean, error, threshold, progress, complete, count, False)

    def _array_member(self, data, offset, shape):
        count = math.prod(shape)
        if count <= 0 or offset < 0 or 8 * (offset + count) > len(data):
            raise ValueError("Incomplete packed Patch state")
        # data stays alive for the C call. No Python numeric list is created.
        address = ct.cast(ct.c_char_p(data), ct.c_void_p).value + 8 * offset
        capacity = 32 * count + 2
        output = ct.create_string_buffer(capacity)
        dims = (ct.c_size_t * len(shape))(*shape)
        used = self.dll.rf2_qsa_json_array(address, count, dims, len(shape), output, capacity)
        if used < 0:
            raise ValueError("Nonfinite or incomplete confirmed Patch checkpoint")
        return gzip.compress(memoryview(output).cast("B")[:used], compresslevel=3, mtime=0)

    def _write_state(self, path, state, steps, provenance):
        count = len(state.masses)
        if (any(len(buf) != _XYZ.size * count for buf in
                (state.position_bytes, state.velocity_bytes, state.force_bytes)) or
                len(state.rotation_bytes) != sum(state.group_cells) * 10 * 9 * 8):
            raise ValueError("Packed Patch state lengths differ")
        header = dict(schema_version=1, kind="dynamic_qsa_checkpoint", iteration=steps,
                      source_sha256=provenance["tgm_sha256"], settings_sha256=v6._settings_sha(provenance),
                      observation_mode="patch_contact")
        controls = dict(ramp=state.ramp, step_counter=state.step_counter, damping=state.damping,
                        plane_offset=state.plane_offset, patch_force=state.patch_force,
                        width_parameter=state.width_parameter)
        encode = lambda obj: json.dumps(obj, **_COMPACT).encode("utf-8")
        # Gzip members concatenate to one byte-for-byte ordinary V6 JSON
        # document. The existing V6 reader and complete SHA verification apply.
        with ThreadPoolExecutor(max_workers=6) as pool, path.open("xb") as stream:
            parts = [encode(header)[:-1]]
            for name, data, shape in (("positions", state.position_bytes, (count, 3)),
                                      ("velocities", state.velocity_bytes, (count, 3)),
                                      ("forces", state.force_bytes, (count, 3)),
                                      ("masses", array("d", state.masses).tobytes(), (count,))):
                parts.extend((b',"' + name.encode("ascii") + b'":', pool.submit(self._array_member, data, 0, shape)))
            parts.append(b',' + encode(controls)[1:-1] + b',"bulk_rotations":[')
            offset = 0
            for index, cells in enumerate(state.group_cells):
                if index:
                    parts.append(b",")
                if cells:
                    parts.append(pool.submit(self._array_member, state.rotation_bytes, offset, (cells, 10, 9)))
                    offset += cells * 90
                else:
                    parts.append(b"[]")
            parts.append(b'],"static_coefficients":' + encode(_STATIC) + b'}')
            for part in parts:
                stream.write(gzip.compress(part, compresslevel=3, mtime=0) if isinstance(part, bytes)
                             else part.result())

    def save(self, folder, progress, provenance):
        """Write inside the publisher's private folder using the V6 manifest contract."""
        state = progress.state
        if state.step_counter != progress.steps - 1:
            raise ValueError("Confirmed Patch counter differs")
        ctrl = v6._control(progress.contact, progress.history, progress.steps, len(state.positions),
                           step_limit=provenance.get("patchStepLimit", 60000))
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=False)
        state_path = folder / "state.json.gz"
        self._write_state(state_path, state, progress.steps, provenance)
        control_bytes = json.dumps(ctrl, sort_keys=True, **_COMPACT).encode("utf-8")
        (folder / "control.json").write_bytes(control_bytes)
        with state_path.open("rb") as stream:
            state_sha = hashlib.file_digest(stream, "sha256").hexdigest()
        manifest = dict(schema=1, provenance=provenance, state_sha256=state_sha,
                        control_sha256=hashlib.sha256(control_bytes).hexdigest())
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
