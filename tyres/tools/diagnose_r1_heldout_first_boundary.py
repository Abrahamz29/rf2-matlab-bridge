"""Locate the first source/native divergence for the R1 heldout run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct

import runtime_r1_engine as engine
from analyze_r1_linked_wear_motion import load
from compare_r1_linked_ring_coupling import body
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


def differing(source: bytes, native: bytes, *, limit=20):
    indices = [i for i in range(min(len(source), len(native)))
               if source[i] != native[i]]
    return dict(count=len(indices), first=[hex(i) for i in indices[:limit]])


def diagnose(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    runtime, thread = manifest['runtime'], manifest['thread']
    scene, state = engine.from_capture_setup(folder,
        scenario=R1OperatingPoint(deflection_m=.04, slip_ratio=0.))
    captured = {}
    original_collision = engine._collision
    original_sector = engine._sector
    original_force = engine.force_advance

    def collision(*args, **kwargs):
        result = original_collision(*args, **kwargs)
        captured['collision'] = result
        return result

    def sector(*args, **kwargs):
        result = original_sector(*args, **kwargs)
        captured['sector'] = result
        return result

    def force(*args, **kwargs):
        captured['force_input'] = kwargs
        result = original_force(*args, **kwargs)
        captured['force_output'] = result
        return result

    rows = []
    try:
        engine._collision = collision
        engine._sector = sector
        engine.force_advance = force
        for step in (1, 2):
            captured.clear()
            hub = body(load(folder, step, 'coupling_enter', runtime,
                            thread)[1]['coupled_body'])
            state, _ = engine.advance(scene, state, hub, scene.force.dt)
            phases = {name: load(folder, step, name, runtime, thread)[1]
                      for name in ('collision_leave', 'force_enter',
                                   'force_leave', 'runtime_leave')}
            source_pool, source_active, _ = captured['collision']
            _, source_sides, _, _ = captured['sector']
            force_in = captured['force_input']
            force_out = captured['force_output']
            native_force_header = phases['force_enter']['runtime_header']
            native_header_trial = original_force(
                scene.force, **{**force_in, 'header': native_force_header})
            groups = ((0, 0x3f0), (0x3f0, 0x700), (0x700, 0xb00),
                      (0xb00, 0xd00), (0xd00, 0xe10), (0xe10, 0x1020),
                      (0x1020, 0x1100), (0x1100, 0x1300),
                      (0x1300, 0x1408))
            header_trials = []
            for lo, hi in groups:
                patched = bytearray(force_in['header'])
                patched[lo:hi] = native_force_header[lo:hi]
                trial = original_force(scene.force, **{**force_in,
                    'header': bytes(patched)})
                header_trials.append(dict(range=[hex(lo), hex(hi)],
                    force=trial['force'],
                    matches_native_force=trial['force'] ==
                        struct.unpack_from('<3d',
                            phases['force_leave']['runtime_header'], 0xe20)))
            lane_trials = []
            for lo in range(0x1100, 0x1300, 8):
                if force_in['header'][lo:lo + 8] == native_force_header[lo:lo + 8]:
                    continue
                patched = bytearray(force_in['header'])
                patched[lo:lo + 8] = native_force_header[lo:lo + 8]
                trial = original_force(scene.force, **{**force_in,
                    'header': bytes(patched)})
                lane_trials.append(dict(offset=hex(lo),
                    source_bytes=force_in['header'][lo:lo + 8].hex(),
                    native_bytes=native_force_header[lo:lo + 8].hex(),
                    matches_native_force=trial['force'] ==
                        struct.unpack_from('<3d',
                            phases['force_leave']['runtime_header'], 0xe20)))
            rows.append(dict(step=step,
                collision_pool=differing(source_pool,
                                         phases['collision_leave']['pool']),
                collision_active_count=len(source_active),
                force_entry_pool=differing(force_in['pool'],
                                           phases['force_enter']['pool']),
                force_entry_header=differing(force_in['header'],
                                              native_force_header),
                force_entry_active_count=len(force_in['active']),
                force_leave_pool=differing(force_out['pool'],
                                           phases['force_leave']['pool']),
                source_force=force_out['force'],
                native_header_trial_force=native_header_trial['force'],
                header_trials=header_trials,
                lane_trials=lane_trials,
                native_force=struct.unpack_from('<3d',
                    phases['force_leave']['runtime_header'], 0xe20),
                source_sector_left_vs_native_gas=source_sides['left'] ==
                    load(folder, step, 'gas_enter', runtime, thread)[1]['left'],
                source_sector_right_vs_native_gas=source_sides['right'] ==
                    load(folder, step, 'gas_enter', runtime, thread)[1]['right']))
    finally:
        engine._collision = original_collision
        engine._sector = original_sector
        engine.force_advance = original_force
    return dict(capture=str(folder), rows=rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = diagnose(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result['rows'], indent=2))
