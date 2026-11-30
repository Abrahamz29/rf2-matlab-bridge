"""Replace captured V3 profile, angle and e00 inputs with R1 source producers.

The predicted ring frame remains a same-invocation native input. No terrain,
contact list, or force is inferred by this comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools'), str(ROOT / 'tyres/reconstruction')]

from capture_initial_segment_bvh import R1_SHA, ANALYSIS_SHA, validate as validate_initial
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from compare_r1_initial_segments import _field, _source_query
from rf2_segment_producer_schema import decode_pair
from tyres.reconstruction.runtime_initial_bvh import build_initial_bvh
from tyres.reconstruction.runtime_initial_segments import initial_angle_pairs, initial_segments
from tyres.reconstruction.runtime_segment_producer import produce_segments
from verify_runtime_angle_table import TWO_PI_VA, INV_72_VA, pe_double


def _read_json(folder, name):
    return json.loads((folder / name).read_text(encoding='utf-8'))


def _same_bits(a, b, fmt):
    return struct.pack(fmt, a) == struct.pack(fmt, b)


def compare(initial_capture: Path, updated_capture: Path, tgm: Path, analysis: Path) -> dict:
    initial_capture, updated_capture = Path(initial_capture), Path(updated_capture)
    tgm, analysis = Path(tgm), Path(analysis)
    if hashlib.sha256(tgm.read_bytes()).hexdigest() != R1_SHA or hashlib.sha256(analysis.read_bytes()).hexdigest() != ANALYSIS_SHA:
        raise ValueError('Exact R1 TGM and ModMode analysis PE required')
    init_manifest = _read_json(initial_capture, 'manifest.json')
    init_before = _read_json(initial_capture, 'before.json')
    update_manifest = _read_json(updated_capture, 'manifest.json')
    update_before = _read_json(updated_capture, 'before.json')
    if any(item['source_sha256'] != EXPECTED_SOURCE or item['tgm_sha256'] != R1_SHA
           for item in (init_manifest, init_before, update_manifest, update_before)):
        raise ValueError('Capture executable/TGM identity mismatch')
    if init_manifest['analysis_sha256'] != ANALYSIS_SHA or update_manifest['static_gate']['analysis_sha256'] != ANALYSIS_SHA:
        raise ValueError('Capture analysis identity mismatch')
    ic = init_manifest['configuration']
    io = validate_initial(initial_capture, ic['runtime'], ic['container'], ic['base'])
    if io['raw_sha256'] != init_manifest['raw_sha256']:
        raise ValueError('Initial capture raw hash mismatch')
    settings = init_before['settings_f64']
    initial_query = (settings['0x48'] - settings['0x38'], settings['0x60'], settings['0x68'])
    initial_lookup, model = _source_query(tgm, initial_query)
    depth = _field(model, 'Realtime', 'BristleLength', 1)[0]
    pe = analysis.read_bytes()
    angles = initial_angle_pairs(pe_double(pe, TWO_PI_VA), pe_double(pe, INV_72_VA))
    source_initial = initial_segments(initial_lookup['node7'], depth, angles)
    source_initial_raw = b''.join(struct.pack('<6d', *row) for row in source_initial)
    builder = build_initial_bvh(source_initial_raw)
    source_map = builder['source_to_slot']
    raw_initial = (initial_capture / 'entry.bin').read_bytes()
    initial_meta = _read_json(initial_capture, 'entry-ranges.json')
    initial_range = next(row for row in initial_meta['ranges'] if row['label'] == 'initial_segments')
    native_initial = raw_initial[initial_range['offset']:initial_range['offset'] + initial_range['size']]
    if native_initial != source_initial_raw:
        raise ValueError('Source initial segment input diverges from native build')

    uc = update_manifest['configuration']
    if update_before['runtime_contacts']['runtime'] != uc['runtime'] or update_before['loaded_image_base'] != uc['base']:
        raise ValueError('Updated segment runtime/image identity mismatch')
    mi = _read_json(updated_capture, 'producer_input-ranges.json')
    mo = _read_json(updated_capture, 'producer_output-ranges.json')
    bi = (updated_capture / 'producer_input.bin').read_bytes()
    bo = (updated_capture / 'producer_output.bin').read_bytes()
    decoded = decode_pair(mi, bi, mo, bo, runtime=uc['runtime'], base=uc['base'])
    if update_manifest['raw_sha256'] != {'producer_input': mi['sha256'], 'producer_output': mo['sha256']}:
        raise ValueError('Updated segment packet hashes mismatch')
    springs = update_before['runtime_contacts']['spring_inputs']
    omega = springs['angular_velocity']
    omega_squared = (omega[0] * omega[0] + omega[1] * omega[1]) + omega[2] * omega[2]
    updated_query = (springs['absolute_pressure'] - 101325.,
                     springs['stored_carcass_temperature'], omega_squared)
    updated_lookup, _ = _source_query(tgm, updated_query)
    profiles = updated_lookup['node7']
    extension = math.sqrt(omega_squared)
    profile_exact = sum(_same_bits(a, b, '<f') for row, native in zip(profiles, decoded['profiles'])
                        for a, b in zip(row, native))
    angle_exact = sum(_same_bits(a, b, '<d') for row, native in zip(angles, decoded['angle_pairs'])
                      for a, b in zip(row, native))
    map_exact = sum(a == b for a, b in zip(source_map, decoded['mapping']))
    if not (_same_bits(depth, decoded['depth'], '<d') and _same_bits(extension, decoded['extension'], '<d')):
        raise ValueError('Source depth/angular-speed inputs differ')
    contacts = update_before['runtime_contacts']
    snapshot_position = tuple(contacts['ring_center'])
    axes = tuple(tuple(contacts[name]) for name in ('axis_a', 'axis_b', 'axis_c'))
    snapshot_orientation = tuple(axes[column][row] for row in range(3) for column in range(3))
    snapshot_frame_exact = sum(_same_bits(a, b, '<d')
                               for a, b in zip((*snapshot_position, *snapshot_orientation),
                                               (*decoded['position'], *decoded['orientation'])))
    predicted = produce_segments(profiles, snapshot_position, snapshot_orientation,
                                 angles, depth, extension, source_map)
    predicted_raw = b''.join(struct.pack('<6d', *(row[0] + row[1])) for row in predicted)
    native_raw = b''.join(struct.pack('<6d', *(row[0] + row[1])) for row in decoded['segments'])
    exact = sum(predicted_raw[i:i+8] == native_raw[i:i+8] for i in range(0, len(native_raw), 8))
    return dict(status='exact' if exact == 3024 else 'divergent',
                exact_endpoint_components=exact, endpoint_components=3024,
                source_profile_exact=profile_exact, profile_components=28,
                source_angle_exact=angle_exact, angle_components=144,
                source_e00_exact=map_exact, mapping_entries=504,
                bracketing_frame_exact=snapshot_frame_exact, frame_components=12,
                predicted_segment_sha256=hashlib.sha256(predicted_raw).hexdigest(),
                native_segment_sha256=hashlib.sha256(native_raw).hexdigest(),
                initial_query=dict(zip(('GaugePressure','CarcassTemperature','RotationSquared'),initial_query)),
                updated_query=dict(zip(('GaugePressure','CarcassTemperature','RotationSquared'),updated_query)),
                native_input_sha256=mi['sha256'], native_output_sha256=mo['sha256'],
                source_initial_sha256=hashlib.sha256(source_initial_raw).hexdigest(),
                source_sha256=R1_SHA, executable_sha256=EXPECTED_SOURCE,
                limitations=['Ring frame is supplied by the bracketing native idle snapshot; its 12 values happen to match the predicted frame at this invocation',
                             'Pre-copy ring state and both time arguments were not captured at the 98f150 entry, so the zero frame change is not a generic drift rule',
                             'Initial e00 is derived from a separate same-TGM load and independently compared to the updated invocation',
                             'Terrain triangles, collision admission, contact persistence and force remain outside this overlay'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('initial_capture', type=Path)
    parser.add_argument('updated_capture', type=Path)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--analysis', type=Path,
                        default=ROOT / 'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    result = compare(args.initial_capture, args.updated_capture, args.tgm, args.analysis)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('status', 'exact_endpoint_components', 'endpoint_components',
                                            'source_profile_exact', 'source_angle_exact', 'source_e00_exact')}))


if __name__ == '__main__':
    main()
