"""Compare source force, sector heat and gas inside one linked R1 native run."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[2]),
                str(Path(__file__).resolve().parent)]
from capture_r1_linked_runtime import sha
from capture_late_triangle import decode_epoch as decode_late
from capture_runtime_force_phase import decode_epoch
from compare_native_full_triangle_bvh import compare_records
from compare_r1_contact_sector_source import compare as compare_sector
from compare_r1_contact_gas_source import compare as compare_gas
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_force_phase import compare_force_phase
from tyres.reconstruction.runtime_triangle_bvh import decode_nodes
from tyres.reconstruction.tgm_input import load_tgm

SSE = Path(__file__).resolve().parents[1] / 'output/reconstruction/native/rf2_rsqrtss.dll'


def compare(folder: Path, sse: Path = SSE) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    before = json.loads((folder / 'before.json').read_text(encoding='utf-8'))
    if (manifest['status'] != 'captured' or manifest['target_tgm_sha256'] !=
            before['target_tgm_sha256']):
        raise ValueError('Linked capture provenance')
    model = load_tgm(Path(before['target_tgm']))
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('R1 TGM changed')
    tree_meta = json.loads((folder / 'terrain' / 'segment_bvh-ranges.json').read_text())
    tree_raw = (folder / 'terrain' / 'segment_bvh.bin').read_bytes()
    if tree_meta['sha256'] != sha(tree_raw):
        raise ValueError('Linked updated BVH hash')
    n = tree_meta['node_count']
    nodes = decode_nodes(tree_raw[40:40 + 32 * n], n)
    pool_ids = struct.unpack_from('<504H', tree_raw, 40 + 32 * n + 1008)
    triangle_results = []
    for ordinal in range(manifest['late']['triangle_count']):
        sub = folder / 'late' / f'{ordinal:03d}'
        decoded = []
        for phase in ('triangle_input', 'triangle_output'):
            meta = json.loads((sub / f'{phase}-ranges.json').read_text())
            raw = (sub / f'{phase}.bin').read_bytes()
            decoded.append((decode_late(meta, raw), meta, raw))
        segment_row = next(x for x in decoded[0][1]['ranges']
                           if x['label'] == 'all updated segments')
        data = decoded[0][2][segment_row['offset']:
                             segment_row['offset'] + segment_row['size']]
        segments = []
        for i in range(504):
            values = struct.unpack_from('<6d', data, i * 48)
            segments.append((values[:3], values[3:]))
        candidate = compare_records(dict(result='nonempty_triangle',
            input=dict(vertices=decoded[0][0]['vertices'], nodes=nodes,
                       segments=segments, pool_ids=pool_ids),
            output=dict(candidates=decoded[1][0]['candidates'])))
        triangle_results.append(dict(ordinal=ordinal,
                                     primitive=decoded[0][1]['primitive'],
                                     **candidate))
    epochs = []
    for phase in ('989870_enter', '989870_leave'):
        meta = json.loads((folder / 'force' / f'{phase}-ranges.json').read_text())
        raw = (folder / 'force' / f'{phase}.bin').read_bytes()
        if (meta['sha256'] != sha(raw) or meta['runtime'] != manifest['runtime'] or
                meta['thread'] != manifest['thread']):
            raise ValueError('Force boundary hash/runtime/thread')
        epochs.append(decode_epoch(meta, raw,
                                   extra_pool_indices=epochs[0]['active_pool_indices']
                                   if epochs else ()))
    after = {x['pool_index']: x for x in epochs[1]['all_pool_records']}
    epochs[1]['runtime_contacts']['contacts'] = [after[p] for p in
                                                    epochs[0]['active_pool_indices']]
    def thermal_packet(phase: str, edge: str, step: int):
        matches = []
        for path in sorted((folder / 'thermal').glob('[0-9][0-9][0-9].json')):
            meta = json.loads(path.read_text(encoding='utf-8'))
            if (meta['phase'], meta['edge'], meta['step']) == (phase, edge, step):
                raw = path.with_suffix('.bin').read_bytes()
                if meta['sha256'] != sha(raw):
                    raise ValueError('Thermal continuity packet hash')
                matches.append((meta, raw))
        if len(matches) != 1:
            raise ValueError('Unique linked thermal phase boundary required')
        return matches[0]
    first_contact, first_contact_raw = thermal_packet('runtime_contacts', 'leave', 1)
    second_sector, second_sector_raw = thermal_packet('runtime_sector', 'enter', 2)
    def block(meta: dict, raw: bytes, label: str) -> bytes:
        row, = [x for x in meta['ranges'] if x['label'] == label]
        return raw[row['offset']:row['offset'] + row['size']]
    force_leave_meta = json.loads((folder / 'force' /
        '989870_leave-ranges.json').read_text(encoding='utf-8'))
    force_leave_raw = (folder / 'force' / '989870_leave.bin').read_bytes()
    same_boundary_pool = (block(first_contact, first_contact_raw, 'pool') ==
                          block(force_leave_meta, force_leave_raw, 'whole contact pool'))
    first_pool = block(first_contact, first_contact_raw, 'pool')
    second_pool = block(second_sector, second_sector_raw, 'pool')
    carried = epochs[0]['active_pool_indices']
    persistent_thermal = []
    for pool in carried:
        a = first_pool[pool * 0x108:(pool + 1) * 0x108]
        b = second_pool[pool * 0x108:(pool + 1) * 0x108]
        persistent_thermal.append(a[:0x60] == b[:0x60] and
                                  a[0xf0:0x100] == b[0xf0:0x100])
    runtime_entry = []
    for path in sorted((folder / 'thermal').glob('[0-9][0-9][0-9].json')):
        meta = json.loads(path.read_text(encoding='utf-8'))
        if (meta['phase'], meta['edge'], meta['step']) == ('runtime', 'enter', 1):
            runtime_entry.append(meta)
    if len(runtime_entry) != 1:
        raise ValueError('First runtime step boundary')
    dt = struct.unpack('<d', bytes.fromhex(runtime_entry[0]['xmm1']))[0]
    unresolved = [a['pool_index'] for a in epochs[0]['runtime_contacts']
                  ['friction_cache']['contact_associations']
                  if a['resolved_cache_index'] is None]
    if unresolved:
        force_summary = dict(status='requires_lazy_cache_producer',
                             unresolved_pool_indices=unresolved,
                             entered_contacts=len(epochs[0]['active_pool_indices']),
                             native_force_enter=epochs[0]['force'],
                             native_force_leave=epochs[1]['force'],
                             native_torque_leave=epochs[1]['torque'])
    else:
        force = compare_force_phase(model, epochs[0]['runtime_contacts'],
                                    *epochs, dt=dt, rsqrtss=load_rsqrtss(sse))
        errors = force['force_errors'], force['torque_comparison']['errors']
        contact_errors = [x for c in force['contacts'] for key in
                          ('anchor_errors', 'history_velocity_errors',
                           'micro_history_errors', 'temperature_errors',
                           'coupling_errors') for x in c[key]]
        contact_errors += [c[key] for c in force['contacts'] for key in
                           ('thickness_error', 'reciprocal_error',
                            'remaining_time_error', 'wear_grip_error')]
        force_summary = dict(status='replayed',
                             entered_contacts=len(force['contacts']),
                             active_list_equal=force['active_list_equal'],
                             force_errors=errors[0], torque_errors=errors[1],
                             max_abs_contact_field_error=max(map(abs, contact_errors), default=0),
                             packed_states_equal=all(c['packed_states_equal']
                                                     for c in force['contacts']),
                             active_indices_equal=all(c['active_index_equal']
                                                      for c in force['contacts']))
    sector = compare_sector(folder / 'thermal')
    gas = compare_gas(folder / 'thermal')
    return dict(capture=str(folder), source_sha256=model.sha256, dt=dt,
                first_collision_active=manifest['first_collision_active'],
                late_triangle_count=manifest['late']['triangle_count'],
                late_candidate_count=manifest['late']['candidates'],
                late_admission_coverage=manifest['late_admission_coverage'],
                late_triangle_replay=triangle_results,
                thermal_feedback_link=dict(
                    first_contact_force_same_boundary_pool=same_boundary_pool,
                    carried_contacts=len(carried),
                    thermal_fields_preserved_to_next_sector=sum(persistent_thermal),
                    changed_pool_indices=[p for p, exact in zip(carried, persistent_thermal)
                                          if not exact],
                    boundary='After first contact heat and before second sector; '
                             'intervening collision may update geometry but should retain heat/wear state'),
                force=force_summary,
                sector=dict(active_contacts=sector['active_contacts'],
                            candidates=sector['candidates']),
                gas=dict(exact_fields=gas['exact_fields'], fields=gas['fields']),
                boundary='Terrain and late candidates are captured native inputs; '
                         'force, sector and gas are source replays from exact phase entries')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--sse', type=Path, default=SSE)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh report path')
    result = compare(args.capture, args.sse)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('force', 'gas')}, indent=2))
