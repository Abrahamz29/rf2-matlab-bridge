"""Verify raw C force-cache admission and finalization on offline R1 buffers."""

import argparse
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import struct
import subprocess
import sys
from time import perf_counter_ns
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_runtime_force_phase import decode_epoch
from tyres.reconstruction import runtime_lazy_friction_cache as reference


CAPTURE = ROOT / "tyres/output/reconstruction/r1-linked-runtime-20261205-run3"
POOL_STRIDE = 0x108
CACHE_STRIDE = 0x60


class Primitive(ct.Structure):
    _fields_ = [("address", ct.c_uint64), ("flags", ct.c_uint32), ("material_id", ct.c_uint32)]


class Scene(ct.Structure):
    _fields_ = [("primitives", ct.POINTER(Primitive)), ("primitive_count", ct.c_size_t),
                ("material_base", ct.c_uint64), ("default_rgba", ct.c_uint64)]


BP = ct.POINTER(ct.c_uint8)
UP = ct.POINTER(ct.c_uint16)


class Cache(ct.Structure):
    _fields_ = [("allocation", BP), ("permutation", UP), ("capacity", ct.c_uint16),
                ("active_count", ct.c_uint16), ("generation", ct.c_uint8)]


class Contact(ct.Structure):
    _fields_ = [("cache_index", ct.c_uint16), ("entered", ct.c_uint8), ("new_entry", ct.c_uint8)]


def build(compiler, output):
    compiler, output = compiler.resolve(strict=True), output.resolve()
    if output.exists():
        raise FileExistsError("Fresh cache verification library required")
    output.parent.mkdir(parents=True, exist_ok=True)
    source = ROOT / "tyres/tools/native/rf2_runtime_force_cache.c"
    command = [str(compiler), "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
               "-fno-fast-math", "-ffp-contract=off", "-shared", str(source), "-o", str(output)]
    env = dict(os.environ)
    env["PATH"] = str(compiler.parent) + os.pathsep + env["PATH"]
    subprocess.run(command, env=env, check=True)
    return output


def setup(library):
    dll = ct.CDLL(str(library.resolve(strict=True)))
    for name, signature in (
        ("rf2_force_cache_begin", (ct.POINTER(Cache),)),
        ("rf2_force_cache_admit", (ct.POINTER(Scene), ct.POINTER(Cache), BP, ct.c_uint8, ct.POINTER(Contact))),
        ("rf2_force_cache_admit_active", (ct.POINTER(Scene), ct.POINTER(Cache), BP, ct.c_size_t,
         UP, BP, ct.c_size_t, ct.POINTER(Contact))),
        ("rf2_force_cache_finalize", (ct.POINTER(Cache),)),
    ):
        function = getattr(dll, name)
        function.argtypes = signature
        function.restype = ct.c_int
    return dll


class Buffers:
    def __init__(self, *, pool, records, permutation, primitives, active, depths,
                 count, material_base, rgba):
        primitive_array = (Primitive * len(primitives))(
            *(Primitive(address, row["flags"], row["material_id"]) for address, row in primitives.items()))
        self.scene = Scene(primitive_array, len(primitives), material_base, rgba)
        self.storage = (ct.c_uint8 * len(records)).from_buffer_copy(records)
        self.permutation = (ct.c_uint16 * len(permutation))(*permutation)
        self.pool = (ct.c_uint8 * len(pool)).from_buffer_copy(pool)
        self.active = (ct.c_uint16 * len(active))(*active)
        self.depths = (ct.c_uint8 * len(depths))(*depths)
        self.results = (Contact * len(active))()
        self.cache = Cache(self.storage, self.permutation, len(permutation), count, 0)

    def admit(self, dll):
        return dll.rf2_force_cache_admit_active(ct.byref(self.scene), ct.byref(self.cache),
            self.pool, len(self.pool) // POOL_STRIDE, self.active, self.depths, len(self.active), self.results)

    def snapshot(self):
        return (bytes(self.pool), bytes(self.storage), tuple(self.permutation),
                self.cache.active_count, self.cache.generation, bytes(self.results))


def assert_python(dll, values, replay):
    buffers = Buffers(**values)
    assert buffers.admit(dll) == 0
    expected_pool = bytearray(values["pool"])
    for index, slot in replay["contact_cache_indices"].items():
        struct.pack_into("<H", expected_pool, index * POOL_STRIDE + 0x62, slot)
    assert bytes(buffers.pool) == expected_pool
    assert bytes(buffers.storage) == replay["allocation"]
    assert tuple(buffers.permutation) == replay["permutation"]
    assert buffers.cache.active_count == replay["active_count"]
    assert buffers.cache.generation == replay["generation"]
    for row, expected in zip(buffers.results, replay["stages"], strict=True):
        assert (row.cache_index, bool(row.entered), bool(row.new_entry)) == (
            expected["cache_index"], expected["entered"], expected.get("new_entry", False))
    expected = reference.finalize_cache(replay)
    assert dll.rf2_force_cache_finalize(ct.byref(buffers.cache)) == 0
    assert bytes(buffers.pool) == expected_pool
    assert bytes(buffers.storage) == expected["allocation"]
    assert tuple(buffers.permutation) == expected["permutation"]
    assert buffers.cache.active_count == expected["active_count"]
    return buffers


def synthetic_fixture(contacts, keys, permutation, count, *, flags=None, material_ids=None):
    pool = bytearray(len(contacts) * POOL_STRIDE)
    active = tuple(range(len(contacts)))
    depths, decoded = [], []
    for position, (address, stored, packed, depth) in enumerate(contacts):
        base = position * POOL_STRIDE
        struct.pack_into("<hH", pool, base + 0x60, position, stored)
        pool[base + 0x67] = packed
        struct.pack_into("<d", pool, base + 0xc0, 100.)  # No shortcut for candidates.
        struct.pack_into("<Q", pool, base + 0xe8, address)
        depths.append(depth)
        decoded.append(dict(pool_index=position, primitive_pointer=hex(address), cache_index_62=stored,
            packed_states=packed, normal=(0., 1., 0.), plane_constant=0., geometry_cell=position,
            remaining_thickness_30=1., material_thickness_68=1., material_index=1))
    records = bytearray([0xA5] * (len(keys) * CACHE_STRIDE))
    for i, (address, generation) in enumerate(keys):
        struct.pack_into("<Q", records, i * CACHE_STRIDE, address)
        records[i * CACHE_STRIDE + 0x10] = generation
    primitives = {address: dict(flags=(flags or {}).get(address, 0),
        material_id=(material_ids or {}).get(address, i))
        for i, address in enumerate(sorted(set(row[0] for row in contacts)))}
    values = dict(pool=bytes(pool), records=bytes(records), permutation=permutation,
                  primitives=primitives, active=active, depths=depths, count=count,
                  material_base=0x100000, rgba=0x200000)
    runtime = dict(contacts=decoded, axis_a=(1., 0., 0.), axis_b=(0., 1., 0.),
                   axis_c=(0., 0., 1.), ring_center=(0., 0., 0.), runtime52=(0.,) * 52,
                   friction_cache=dict(capacity=len(keys), active_count=count))
    return values, runtime


def replay_synthetic(values, runtime):
    def geometry(*, geometry_cell, **_):
        return SimpleNamespace(positive_depth_count=values["depths"][geometry_cell])
    with patch.object(reference, "prepare_contact_geometry", geometry):
        return reference.replay_lazy_cache(runtime, values["primitives"], material_base=values["material_base"],
            default_rgba=values["rgba"], permutation=values["permutation"], initial_allocation=values["records"])


def verify_synthetic(dll):
    a, b, c, d = (0x22000 + i * 24 for i in range(4))
    values, runtime = synthetic_fixture(
        ((a, 4, 1, 0), (b, 0, 0, 0), (b, 0, 0, 3), (c, 0, 0, 1), (c, 3, 0x80, 0)),
        ((a, 0), (b, 255), (0, 7), (0, 4), (a, 7)), (1, 0, 3, 4, 2), 2)
    replay = replay_synthetic(values, runtime)
    assert replay["generation"] == 0
    assert list(replay["contact_cache_indices"].values()) == [4, 0, 1, 3, 3]
    assert replay["active_count"] == 3 and reference.finalize_cache(replay)["active_count"] == 2
    bulk = assert_python(dll, values, replay)
    records = Buffers(**values)
    assert dll.rf2_force_cache_begin(ct.byref(records.cache)) == 0
    for index, depth in enumerate(values["depths"]):
        pos = ct.byref(records.pool, index * POOL_STRIDE)
        assert dll.rf2_force_cache_admit(ct.byref(records.scene), ct.byref(records.cache),
            ct.cast(pos, BP), depth, ct.byref(records.results[index])) == 0
    assert dll.rf2_force_cache_finalize(ct.byref(records.cache)) == 0
    assert records.snapshot() == bulk.snapshot()

    # First contact modifies the candidate allocation before the next
    # contact rejects. The batch cannot leak either change.
    cases = (
        (-2, synthetic_fixture(((a, 0, 1, 0), (b, 0, 1, 0), (c, 0, 1, 0)), ((a, 1), (0, 2)), (0, 1), 1)),
        (-3, synthetic_fixture(((a, 0, 1, 0), (d, 0, 1, 0)), ((a, 1), (0, 2)), (0, 1), 1, flags={d: 0x10})),
        (-4, synthetic_fixture(((a, 0, 1, 0), (d, 0, 1, 0)), ((a, 1), (0, 2)), (0, 1), 1, material_ids={d: 256})),
        (-1, synthetic_fixture(((a, 0, 1, 0), (d, 2, 0, 0)), ((a, 1), (0, 2)), (0, 1), 1)),
    )
    for status, (values, runtime) in cases:
        buffers = Buffers(**values)
        before = buffers.snapshot()
        assert buffers.admit(dll) == status and buffers.snapshot() == before
        try:
            replay_synthetic(values, runtime)
        except (ValueError, NotImplementedError):
            pass
        else:
            raise AssertionError("Python accepted an invalid fixture")
    return dict(generation_wrap=True, unused_candidate_depth=True, stale_matching_stored_slot=True,
                ordered_active_search=True, physical_ordinal_sweep=True,
                single_contact_matches_batch=True, transactional_failure_cases=len(cases))


def load_epoch(capture, phase):
    path = capture / "force" / phase
    meta = json.loads(path.with_name(path.name + "-ranges.json").read_text())
    raw = path.with_suffix(".bin").read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
        raise ValueError(f"Retained R1 epoch changed at {path}")
    return meta, raw, decode_epoch(meta, raw)


def region(meta, raw, label):
    match, = (row for row in meta["ranges"] if row["label"] == label)
    return raw[match["offset"]:match["offset"] + match["size"]]


def verify_capture(dll, capture, repetitions):
    entry_meta, entry_raw, entry = load_epoch(capture, "989870_enter")
    leave_meta, leave_raw, leave = load_epoch(capture, "989870_leave")
    assert (entry["invocation"], entry["runtime"], entry_meta["thread"]) == (
        leave["invocation"], leave["runtime"], leave_meta["thread"])
    terrain = json.loads((capture / "terrain/terrain_input-ranges.json").read_text())
    terrain_raw = (capture / "terrain/terrain_input.bin").read_bytes()
    assert hashlib.sha256(terrain_raw).hexdigest() == terrain["sha256"]
    primitive_bytes = region(terrain, terrain_raw, "terrain primitives")
    primitive_base = int(terrain["primitiveBase"], 16)
    primitives = {primitive_base + offset: dict(flags=struct.unpack_from("<I", primitive_bytes, offset + 12)[0],
        material_id=primitive_bytes[offset + 19]) for offset in range(0, len(primitive_bytes), 24)}
    height = json.loads((capture / "terrain/terrain_height_inputs-ranges.json").read_text())
    height_raw = (capture / "terrain/terrain_height_inputs.bin").read_bytes()
    assert hashlib.sha256(height_raw).hexdigest() == height["sha256"]
    scene = json.loads((capture / "before.json").read_text())
    values = dict(pool=region(entry_meta, entry_raw, "whole contact pool"),
        records=region(entry_meta, entry_raw, "bounded cache allocation"),
        permutation=tuple(value for (value,) in struct.iter_unpack("<H", region(entry_meta, entry_raw, "cache permutation"))),
        primitives=primitives, active=entry["active_pool_indices"],
        count=entry["runtime_contacts"]["friction_cache"]["active_count"],
        material_base=int(height["material_base"], 16),
        rgba=int(scene["loaded_image_base"], 16) + 0x16468b0)
    prepared = {}
    replay = reference.replay_lazy_cache(entry["runtime_contacts"], primitives,
        material_base=values["material_base"], default_rgba=values["rgba"], permutation=values["permutation"],
        initial_allocation=values["records"], prepared_geometry_by_pool=prepared)
    values["depths"] = tuple(prepared[i].positive_depth_count for i in values["active"])
    result = assert_python(dll, values, replay)
    leave_pool = region(leave_meta, leave_raw, "whole contact pool")
    assert all(result.pool[i * POOL_STRIDE + 0x62:i * POOL_STRIDE + 0x64] ==
               list(leave_pool[i * POOL_STRIDE + 0x62:i * POOL_STRIDE + 0x64]) for i in values["active"])
    assert bytes(result.storage) == region(leave_meta, leave_raw, "bounded cache allocation")
    assert bytes(result.permutation) == region(leave_meta, leave_raw, "cache permutation")
    assert result.cache.active_count == leave["runtime_contacts"]["friction_cache"]["active_count"]

    elapsed = []
    for _ in range(repetitions):
        buffers = Buffers(**values)
        started = perf_counter_ns()
        assert buffers.admit(dll) == 0
        assert dll.rf2_force_cache_finalize(ct.byref(buffers.cache)) == 0
        elapsed.append(perf_counter_ns() - started)
    return dict(active=len(values["active"]), entered=sum(r.entered for r in result.results),
                created=sum(r.new_entry for r in result.results), allocation_bytes=len(result.storage),
                raw_pool_edits_exact=True, native_leave_allocation_count_permutation_exact=True,
                calls=repetitions, median_microseconds=median(elapsed) / 1000 if elapsed else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--compiler", type=Path, help="Build a standalone DLL at --dll")
    parser.add_argument("--capture", type=Path, default=CAPTURE)
    parser.add_argument("--repetitions", type=int, default=1000)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.repetitions < 0:
        parser.error("Repetitions must be nonnegative")
    if args.compiler:
        build(args.compiler, args.dll)
    dll = setup(args.dll)
    report = dict(synthetic=verify_synthetic(dll), retained_r1=verify_capture(dll, args.capture, args.repetitions))
    if args.out:
        with args.out.open("x", encoding="utf-8") as file:
            json.dump(report, file, indent=2)
            file.write("\n")
    print(json.dumps(report, indent=2))
