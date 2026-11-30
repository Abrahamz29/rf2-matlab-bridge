"""Compare R1 source-built moving segments and BVH refit with a native tree.

Initial topology and later moving segments come from TGM lookup/profile rules
and a captured bracketing rigid-ring frame. This is not a contact replay.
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
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_initial_segment_bvh import R1_SHA, ANALYSIS_SHA, validate as validate_initial
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from compare_r1_initial_segments import _field, _source_query
from verify_runtime_angle_table import TWO_PI_VA, INV_72_VA, pe_double
from tyres.reconstruction.runtime_initial_bvh import build_initial_bvh
from tyres.reconstruction.runtime_initial_segments import initial_angle_pairs, initial_segments
from tyres.reconstruction.runtime_segment_bvh_refit import refit_segment_bvh, node_bytes
from tyres.reconstruction.runtime_segment_producer import produce_segments


def _read_json(folder: Path, name: str) -> dict:
    return json.loads((folder / name).read_text(encoding='utf-8'))


def _range(meta: dict, raw: bytes, label: str) -> bytes:
    found = [row for row in meta['ranges'] if row['label'] == label]
    if len(found) != 1:
        raise ValueError(f'Missing or duplicate {label} range')
    row = found[0]
    if row['offset'] < 0 or row['size'] < 0 or row['offset'] + row['size'] > len(raw):
        raise ValueError('Packet range outside raw bytes')
    return raw[row['offset']:row['offset'] + row['size']]


def compare(initial_folder: Path, tree_folder: Path, tgm: Path,
            analysis: Path) -> dict:
    initial_folder, tree_folder = Path(initial_folder), Path(tree_folder)
    tgm, analysis = Path(tgm), Path(analysis)
    if (hashlib.sha256(tgm.read_bytes()).hexdigest() != R1_SHA or
            hashlib.sha256(analysis.read_bytes()).hexdigest() != ANALYSIS_SHA):
        raise ValueError('Exact R1 TGM and ModMode analysis PE required')
    initial_manifest = _read_json(initial_folder, 'manifest.json')
    initial_before = _read_json(initial_folder, 'before.json')
    tree_manifest = _read_json(tree_folder, 'manifest.json')
    tree_before = _read_json(tree_folder, 'before.json')
    for data in (initial_manifest, initial_before, tree_manifest, tree_before):
        if (data.get('source_sha256') != EXPECTED_SOURCE or
                data.get('tgm_sha256') != R1_SHA):
            raise ValueError('Capture executable/TGM identity mismatch')
    if initial_manifest.get('analysis_sha256') != ANALYSIS_SHA:
        raise ValueError('Initial capture analysis identity mismatch')
    conf = initial_manifest['configuration']
    initial_observation = validate_initial(initial_folder, conf['runtime'],
                                           conf['container'], conf['base'])
    if initial_observation['raw_sha256'] != initial_manifest['raw_sha256']:
        raise ValueError('Initial packet digest mismatch')
    settings = initial_before['settings_f64']
    query = (settings['0x48'] - settings['0x38'], settings['0x60'],
             settings['0x68'])
    lookup, model = _source_query(tgm, query)
    depth = _field(model, 'Realtime', 'BristleLength', 1)[0]
    pe = analysis.read_bytes()
    angles = initial_angle_pairs(pe_double(pe, TWO_PI_VA),
                                 pe_double(pe, INV_72_VA))
    source_segments = initial_segments(lookup['node7'], depth, angles)
    source_raw = b''.join(struct.pack('<6d', *row) for row in source_segments)
    entry_meta = _read_json(initial_folder, 'entry-ranges.json')
    entry_raw = (initial_folder / 'entry.bin').read_bytes()
    if (hashlib.sha256(entry_raw).hexdigest() != entry_meta['sha256'] or
            _range(entry_meta, entry_raw, 'initial_segments') != source_raw):
        raise ValueError('Source initial segments differ from native builder input')
    source_tree = build_initial_bvh(source_raw)

    meta = _read_json(tree_folder, 'full_tree_input-ranges.json')
    raw = (tree_folder / 'full_tree_input.bin').read_bytes()
    if (hashlib.sha256(raw).hexdigest() != meta['sha256'] or
            len(raw) != meta['total_bytes'] or
            meta['runtime'] != tree_before['runtime_contacts']['runtime'] or
            tree_manifest.get('observation') !=
            _read_json(tree_folder, 'observation.json')):
        raise ValueError('Later tree packet provenance mismatch')
    native_node_raw = _range(meta, raw, 'BVH nodes')
    native_segment_raw = _range(meta, raw, 'prepared segments')
    pool_raw = _range(meta, raw, 'segment pool IDs')
    count = meta['node_count']
    if (not 1 <= count <= 1007 or len(native_node_raw) != 32 * count or
            len(native_segment_raw) != 504 * 48 or len(pool_raw) != 504 * 2):
        raise ValueError('Unexpected bounded R1 tree dimensions')
    native = tuple(struct.unpack_from('<6fII', native_node_raw, i * 32)
                   for i in range(count))
    contacts = tree_before['runtime_contacts']
    springs = contacts['spring_inputs']
    omega = springs['angular_velocity']
    omega_squared = sum(value * value for value in omega)
    update_query = (springs['absolute_pressure'] - 101325.,
                    springs['stored_carcass_temperature'], omega_squared)
    updated_lookup, _ = _source_query(tgm, update_query)
    axes = tuple(tuple(contacts[name]) for name in ('axis_a', 'axis_b', 'axis_c'))
    orientation = tuple(axes[column][row] for row in range(3)
                        for column in range(3))
    position = tuple(contacts['ring_center'])
    source_segments = produce_segments(updated_lookup['node7'], position,
                                       orientation, angles, depth,
                                       math.sqrt(omega_squared),
                                       source_tree['source_to_slot'])
    source_segment_raw = b''.join(struct.pack('<6d', *(a + b))
                                  for a, b in source_segments)
    rebuilt = refit_segment_bvh(source_tree['nodes'], source_segments)
    predicted_raw = node_bytes(rebuilt)
    source_pool_raw = struct.pack('<504H', *source_tree['slot_to_source'])
    topology_exact = sum((node.leaf_count, node.tail_word) == row[6:8]
                         for node, row in zip(source_tree['nodes'], native))
    bounds_exact = sum(predicted_raw[base + offset:base + offset + 4] ==
                       native_node_raw[base + offset:base + offset + 4]
                       for base in range(0, len(native_node_raw), 32)
                       for offset in range(0, 24, 4))
    segment_exact = sum(source_segment_raw[i:i + 8] ==
                        native_segment_raw[i:i + 8]
                        for i in range(0, len(native_segment_raw), 8))
    return dict(status='exact' if (len(rebuilt) == count and
                                   predicted_raw == native_node_raw and
                                   source_segment_raw == native_segment_raw and
                                   source_pool_raw == pool_raw) else 'different',
                source_initial_segment_sha256=hashlib.sha256(source_raw).hexdigest(),
                native_tree_packet_sha256=meta['sha256'],
                source_refit_tree_sha256=hashlib.sha256(predicted_raw).hexdigest(),
                native_tree_sha256=hashlib.sha256(native_node_raw).hexdigest(),
                source_moving_segments_sha256=hashlib.sha256(source_segment_raw).hexdigest(),
                native_moving_segments_sha256=hashlib.sha256(native_segment_raw).hexdigest(),
                node_count=count, source_topology_exact=topology_exact,
                source_pool_ids_exact=sum(a == b for a, b in zip(
                    source_tree['slot_to_source'], struct.unpack('<504H', pool_raw))),
                bound_words_exact=bounds_exact, bound_words=6 * count,
                segment_words_exact=segment_exact, segment_words=3024,
                node_bytes_exact=predicted_raw == native_node_raw,
                initial_query=dict(zip(('GaugePressure', 'CarcassTemperature',
                                        'RotationSquared'), query)),
                moving_query=dict(zip(('GaugePressure', 'CarcassTemperature',
                                       'RotationSquared'), update_query)),
                scope='TGM-built initial topology/maps and moving segments from bracketing captured rigid frame; later native segment and node arrays compared',
                limitations=['The moving ring frame and pressure/temperature/angular-velocity state come from the bracketing native before snapshot',
                             'Initial topology and later tree were captured in different processes with exact TGM/EXE identity',
                             'No same-call terrain broadphase or contact list is compared'])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('initial_capture', type=Path)
    parser.add_argument('tree_capture', type=Path)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--analysis', type=Path, default=ROOT /
                        'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    result = compare(args.initial_capture, args.tree_capture, args.tgm,
                     args.analysis)
    if args.out:
        if args.out.exists():
            parser.error('Fresh output path required')
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n',
                            encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('status', 'node_count',
                                                   'source_topology_exact',
                                                   'source_pool_ids_exact',
                                                   'segment_words_exact',
                                                   'bound_words_exact',
                                                   'node_bytes_exact')}))


if __name__ == '__main__':
    main()
