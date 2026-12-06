"""Verify the resident C collision frame on source poses and retained R1 epochs."""

import argparse
import ctypes as ct
from dataclasses import replace
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import median
import struct
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from analyze_r1_linked_wear_motion import load as capture_load
from compare_r1_linked_precontact import replay_step as prepared_capture
from runtime_c_collision_frame import (
    CCollisionFrame, CollisionResult, COUNT, D, F, HEADER_SIZE, POOL_SIZE, U16,
)
from runtime_c_segments import CCollisionPool
from runtime_r1_engine import _collision, from_capture_setup
from runtime_r1_engine_v4 import from_tgm
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


R1 = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm"
CAPTURE = ROOT / "tyres/output/reconstruction/r1-linked-runtime16-20261205-run2"
ACTIVE_AND_QUERY_LANES = (slice(0xd68, 0xd6c), slice(0xda0, 0xdb8))


def build(compiler, dll):
    compiler, dll = compiler.resolve(strict=True), dll.resolve()
    if dll.exists():
        raise FileExistsError("Fresh collision-frame verification DLL required")
    dll.parent.mkdir(parents=True, exist_ok=True)
    directory = ROOT / "tyres/tools/native"
    command = [str(compiler), "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
               "-fno-fast-math", "-ffp-contract=off", "-fno-tree-vectorize", "-msse2", "-mno-avx", "-shared",
               *(str(directory / name) for name in CCollisionFrame.source_files if name.endswith(".c")),
               "-o", str(dll)]
    env = dict(os.environ)
    env["PATH"] = str(compiler.parent) + os.pathsep + env["PATH"]
    subprocess.run(command, env=env, check=True)
    return dll


def pose(ring, lateral, height, longitudinal, camber):
    angle = math.radians(camber)
    cosine, sine = math.cos(angle), math.sin(angle)
    matrix = ring.orientation
    change = tuple(cosine * matrix[i] - sine * matrix[3 + i] for i in range(3)) + tuple(
        sine * matrix[i] + cosine * matrix[3 + i] for i in range(3)) + matrix[6:]
    return SimpleNamespace(position=(ring.position[0] + lateral, ring.position[1] + height,
                                     ring.position[2] + longitudinal), orientation=change)


def check_frame(scene, old, frame, header, pool, active, prepared, profiles, rotation):
    native_header = bytearray(header)
    legacy_header = bytearray(header)
    expected = _collision(scene, legacy_header, pool, active, prepared, profiles, rotation, old)
    result = frame.advance(native_header, pool, active, profiles=profiles, position=prepared.position,
                            orientation=prepared.orientation, rotation_squared=rotation)
    assert result == expected and native_header == legacy_header
    return native_header, result


def verify_source(dll, repetitions):
    scenario = R1OperatingPoint(deflection_m=.045, longitudinal_velocity_m_s=20., slip_ratio=.25)
    original, state = from_tgm(R1, scenario=scenario)
    # Force the first capacity growth, then exercise reuse of the stored
    # capacity when later frames have fewer candidates or no contact.
    scene = replace(original, candidate_vector_capacity=original.candidate_vector_begin)
    initial = bytearray(state.header)
    struct.pack_into("<Q", initial, 0xdc8, 0)
    old = CCollisionPool(dll, scene)
    args = [
        (0., 0., 0., 0., 150000., 298.15, 3100.),
        (.02, -.007, -.03, 2., 153000., 321.2, 4100.),
        (-.01, .01, .015, -2., 149300., 297.15, 0.),
        (.01, .25, 0., 0., 152500., 320., 3100.),
        (.01, .25, 0., 0., 152500., 320., 3100.),
        (-.025, -.035, .01, 4., 172000., 352.2, 7300.),
    ]
    results = []
    header, pool, active = initial, state.pool, state.active
    with CCollisionFrame(dll, scene) as frame:
        for x, y, z, camber, pressure, temp, rotation in args:
            prepared = pose(state.ring, x, y, z, camber)
            profiles = scene.lookup((pressure, temp, rotation))["node7"]
            header, (pool, active, counts) = check_frame(
                scene, old, frame, header, pool, active, prepared, profiles, rotation)
            capacity = struct.unpack_from("<Q", header, 0xdc8)[0] - scene.candidate_vector_begin
            results.append(dict(candidate_counts=counts["candidate_counts"], active=len(active), capacity=capacity))
        assert results[0]["capacity"] > 0 and results[0]["active"] > 0
        assert results[3]["candidate_counts"] == [0, 0] and results[4]["active"] == 0
        assert results[5]["active"] > 0
        assert len({tuple(row["candidate_counts"]) for row in results}) >= 3

        # Invalid depth after a valid active record forces pruning to fail
        # after it has already mutated its scratch pool.
        hold_header = (ct.c_uint8 * HEADER_SIZE).from_buffer_copy(initial)
        bad_pool = bytearray(state.pool)
        struct.pack_into("<d", bad_pool, 0xc0, 0.03)
        struct.pack_into("<d", bad_pool, 0x108 + 0xc0, float("nan"))
        raw_pool = (ct.c_uint8 * POOL_SIZE).from_buffer_copy(bad_pool)
        raw_active = (U16 * COUNT)(0, 1)
        active_count = ct.c_size_t(2)
        outcome = CollisionResult((ct.c_size_t * 2)(444, 888), 999)
        output_seed = bytes(outcome)
        status = frame._advance(frame.handle, (F * 28)(*(v for row in profiles for v in row)),
            (D * 3)(*prepared.position), (D * 9)(*prepared.orientation), rotation,
            hold_header, HEADER_SIZE, raw_pool, POOL_SIZE, raw_active, ct.byref(active_count), ct.byref(outcome))
        assert status == -5
        assert bytes(raw_pool) == bad_pool and bytes(hold_header) == initial
        assert active_count.value == 2 and list(raw_active[:2]) == [0, 1] and bytes(outcome) == output_seed

        timing = {"previous_wrapper": [], "resident_frame": []}
        if repetitions:
            for trial in range(3):
                choices = ("previous_wrapper", "resident_frame")
                for label in reversed(choices) if trial % 2 else choices:
                    started = perf_counter()
                    for _ in range(repetitions):
                        trial_header = bytearray(initial)
                        if label == "previous_wrapper":
                            _collision(scene, trial_header, state.pool, state.active, prepared, profiles, rotation, old)
                        else:
                            frame.advance(trial_header, state.pool, state.active, profiles=profiles,
                                          position=prepared.position, orientation=prepared.orientation,
                                          rotation_squared=rotation)
                    timing[label].append((perf_counter() - started) * 1e6 / repetitions)
    return dict(frames=results, pool_and_full_header_exact=True, errors_leave_state_unchanged=True,
                median_microseconds={name: median(samples) for name,samples in timing.items() if samples},
                repetitions_per_trial=repetitions)


def active_from_epoch(epoch):
    base = struct.unpack_from("<Q", epoch["runtime_header"], 0x708)[0]
    return tuple((pointer - base) // 0x108 for pointer, in struct.iter_unpack("<Q", epoch.get("active", b"")))


def verify_capture(dll, capture):
    scene, _ = from_capture_setup(capture)
    manifest = json.loads((capture / "manifest.json").read_text())
    old = CCollisionPool(dll, scene)
    rows = []
    with CCollisionFrame(dll, scene) as frame:
        for step in range(1, manifest["motion"]["runtime_steps"] + 1):
            _, entry = capture_load(capture, step, "collision_enter", manifest["runtime"], manifest["thread"])
            _, leave = capture_load(capture, step, "collision_leave", manifest["runtime"], manifest["thread"])
            prepared, lookup, source = prepared_capture(capture, step)
            header, (pool, active, report) = check_frame(
                scene, old, frame, entry["runtime_header"], entry["pool"], active_from_epoch(entry),
                prepared.state, lookup["node7"], source["query"][2])
            assert pool == leave["pool"] and active == active_from_epoch(leave)
            for lane in ACTIVE_AND_QUERY_LANES:
                assert header[lane] == leave["runtime_header"][lane]
            begin, end, capacity = struct.unpack_from("<QQQ", header, 0xdb8)
            native_begin, native_end, native_capacity = struct.unpack_from("<QQQ", leave["runtime_header"], 0xdb8)
            assert end - begin == native_end - native_begin == 0x40 * report["candidate_counts"][-1]
            assert begin <= end <= capacity and native_begin <= native_end <= native_capacity
            rows.append(dict(step=step, candidate_counts=report["candidate_counts"], native_active=len(active),
                             exact_pool_bytes=len(pool), native_active_and_query_lanes_exact=True,
                             native_candidate_length_exact=True,
                             native_candidate_vector_lanes_exact=header[0xdb8:0xdd0] == leave["runtime_header"][0xdb8:0xdd0],
                             native_candidate_storage_relocated=bool(step > 1 and native_begin !=
                                 struct.unpack_from("<Q", entry["runtime_header"], 0xdb8)[0])))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--compiler", type=Path)
    parser.add_argument("--capture", type=Path, default=CAPTURE)
    parser.add_argument("--repetitions", type=int, default=400)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.repetitions < 0:
        parser.error("Repetitions must be nonnegative")
    dll_path = build(args.compiler, args.dll) if args.compiler else args.dll.resolve(strict=True)
    dll = ct.CDLL(str(dll_path))
    report = dict(library_sha256=hashlib.sha256(dll_path.read_bytes()).hexdigest(),
                  source=verify_source(dll, args.repetitions),
                  retained_capture=verify_capture(dll, args.capture))
    if args.out:
        with args.out.open("x", encoding="utf-8") as file:
            json.dump(report, file, indent=2)
            file.write("\n")
    print(json.dumps(report, indent=2))
