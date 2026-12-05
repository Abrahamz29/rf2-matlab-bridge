"""Replay four same-run R1 lookup profiles and moving segments from ring state."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from capture_initial_segment_bvh import ANALYSIS_SHA, R1_SHA
from compare_r1_initial_segments import _source_query
from verify_runtime_angle_table import TWO_PI_VA, INV_72_VA, pe_double
from tyres.reconstruction.runtime_initial_segments import initial_angle_pairs
from tyres.reconstruction.runtime_segment_producer import produce_segments


def region(meta: dict, raw: bytes, label: str) -> bytes:
    row, = [x for x in meta['ranges'] if x['label'] == label]
    return raw[row['offset']:row['offset'] + row['size']]


def compare(folder: Path, analysis: Path = ROOT /
            'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe',
            *, return_segments: bool = False):
    folder, analysis = Path(folder), Path(analysis)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    tgm = Path(before['target_tgm'])
    if (hashlib.sha256(tgm.read_bytes()).hexdigest() != R1_SHA or
            manifest['target_tgm_sha256'] != R1_SHA or
            hashlib.sha256(analysis.read_bytes()).hexdigest() != ANALYSIS_SHA):
        raise ValueError('Pinned R1 and unpacked analysis PE required')
    tree_meta = json.loads((folder / 'terrain' /
                            'segment_bvh-ranges.json').read_text())
    tree_raw = (folder / 'terrain' / 'segment_bvh.bin').read_bytes()
    if (tree_meta['sha256'] != hashlib.sha256(tree_raw).hexdigest() or
            tree_meta['runtime'] != manifest['runtime'] or
            tree_meta['thread'] != manifest['thread']):
        raise ValueError('Same-run segment mapping packet')
    source_to_slot = struct.unpack('<504H', region(tree_meta, tree_raw,
                                                  'source to slot map'))
    if set(source_to_slot) != set(range(504)):
        raise ValueError('Complete source-to-slot permutation')
    pe = analysis.read_bytes()
    angles = initial_angle_pairs(pe_double(pe, TWO_PI_VA),
                                 pe_double(pe, INV_72_VA))
    rows = []
    source_segments = {}
    prev_leave = None
    for step in range(1, manifest['motion']['runtime_steps'] + 1):
        enter = load(folder, step, 'runtime_enter', manifest['runtime'],
                     manifest['thread'])[1]['runtime_header']
        collision = load(folder, step, 'collision_enter', manifest['runtime'],
                         manifest['thread'])[1]['runtime_header']
        segments = load(folder, step, 'collision_leave', manifest['runtime'],
                        manifest['thread'])[1]['segments']
        leave = load(folder, step, 'runtime_leave', manifest['runtime'],
                     manifest['thread'])[1]['runtime_header']
        if prev_leave is not None and prev_leave != enter:
            raise ValueError('Ring/runtime header does not carry to next step')
        omega = struct.unpack_from('<3d', enter, 0xef0)
        r2 = (omega[0] * omega[0] + omega[1] * omega[1]) + omega[2] * omega[2]
        angular_speed = math.sqrt(r2)
        temperatures = [struct.unpack_from('<d', enter, 0x450 + i * 0x60)[0]
                        for i in range(8)]
        carcass_temperature = sum(temperatures) * struct.unpack_from(
            '<d', enter, 0x3f0)[0]
        pressure = struct.unpack_from('<d', enter, 0x12c8)[0] - 101325.0
        query = (pressure, carcass_temperature, r2)
        lookup, _ = _source_query(tgm, query)
        profiles = lookup['node7']
        profile_raw = b''.join(struct.pack('<4f', *x) for x in profiles)
        native_profile = collision[0x1080:0x1080 + 112]
        position = struct.unpack_from('<3d', collision, 0xe50)
        orientation = struct.unpack_from('<9d', collision, 0xea0)
        depth = struct.unpack_from('<d', collision, 0x710)[0]
        predicted = produce_segments(profiles, position, orientation, angles,
                                     depth, angular_speed, source_to_slot)
        source_segments[step] = predicted
        raw = b''.join(struct.pack('<6d', *(a + b)) for a, b in predicted)
        profile_exact = sum(profile_raw[i:i + 4] == native_profile[i:i + 4]
                            for i in range(0, 112, 4))
        segment_exact = sum(raw[i:i + 8] == segments[i:i + 8]
                            for i in range(0, len(raw), 8))
        collision_omega = struct.unpack_from('<3d', collision, 0xef0)
        late_r2 = ((collision_omega[0] * collision_omega[0] +
                    collision_omega[1] * collision_omega[1]) +
                   collision_omega[2] * collision_omega[2])
        rows.append(dict(step=step,
                         ring_leave_to_runtime_enter_header_exact=
                            prev_leave is None or prev_leave == enter,
                         query=dict(gauge_pressure_pa=pressure,
                                    carcass_temperature_k=carcass_temperature,
                                    rotation_squared=r2),
                         runtime_entry_angular_speed=angular_speed,
                         collision_entry_angular_speed=math.sqrt(late_r2),
                         source_profile_float32_exact=profile_exact,
                         profile_float32_fields=28,
                         source_segment_double_exact=segment_exact,
                         segment_double_fields=3024,
                         source_segment_sha256=hashlib.sha256(raw).hexdigest(),
                         native_segment_sha256=hashlib.sha256(segments).hexdigest()))
        prev_leave = leave
    report = dict(capture=str(folder), rows=rows,
                carried_headers_exact=manifest['motion']['runtime_steps'] - 1,
                source_profile_exact=sum(x['source_profile_float32_exact']
                                         for x in rows),
                profile_fields=28 * len(rows),
                source_segment_exact=sum(x['source_segment_double_exact']
                                         for x in rows),
                segment_fields=3024 * len(rows),
                input_boundaries=(
                    'Source TGM LookupV2, source static angle table, native first '
                    'source-to-slot map and same-call collision-entry ring frame; '
                    'runtime-entry omega/pressure/sectors are carried from the '
                    'previous native or source frame. Collision-entry frame '
                    'preparation is not independently produced here.'),
                next_boundary='Source caller pre-collision ring/lookup preparation, '
                              'BVH refit and persistent contact prune/admission '
                              'for steps 2 onward')
    return (report, source_segments) if return_segments else report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False))
    print(json.dumps({key: result[key] for key in (
        'carried_headers_exact', 'source_profile_exact', 'profile_fields',
        'source_segment_exact', 'segment_fields')}, indent=2))
