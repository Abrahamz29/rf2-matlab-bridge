"""Replay each linked R1 force phase, including positive wear and carryover.

Dynamic force entries are captured per step. Material descriptors are proven
equal to their first pre-force read; subsequent descriptor immutability is a
bounded scenario assumption, not a separately observed post-step producer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[2]),
                str(Path(__file__).resolve().parent)]
from analyze_r1_linked_wear_motion import load, thickness_changes
from compare_r1_collision_to_force_source import compare as collision_source
from compare_r1_linked_force_cache_source import compare as first_force_source
from capture_runtime_force_phase import decode_epoch
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_force_phase import compare_force_phase
from tyres.reconstruction.tgm_input import load_tgm

SSE = Path(__file__).resolve().parents[1] / 'output/reconstruction/native/rf2_rsqrtss.dll'
MAP = {'runtime_header': 'runtime', 'pool': 'whole contact pool',
       'active': 'active list', 'cache_indices': 'cache permutation',
       'cache_records': 'bounded cache allocation'}


def compare(folder: Path, sse: Path = SSE, *, return_replays: bool = False):
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    model = load_tgm(Path(before['target_tgm']))
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned R1 TGM changed')
    thread, runtime = manifest['thread'], manifest['runtime']
    collision, source_pool = collision_source(folder, return_pool=True)
    if collision['status'] != 'exact':
        raise ValueError('First source collision pool differs')
    first_force, first_replay, first_source_enter = first_force_source(
        folder, source_collision=(collision, source_pool), return_replay=True)
    if (any(first_force['force_errors']) or any(first_force['torque_errors']) or
            first_force['max_abs_contact_field_error'] != 0.0):
        raise ValueError('Collision-fed first force differs')
    first_meta = json.loads((folder / 'force' /
                             '989870_leave-ranges.json').read_text())
    first_raw = (folder / 'force' / '989870_leave.bin').read_bytes()
    if first_meta['sha256'] != hashlib.sha256(first_raw).hexdigest():
        raise ValueError('First force static packet hash')
    _, pre = load(folder, 1, 'force_enter', runtime, thread)
    static = []
    seen = set()
    for row in first_meta['ranges']:
        if row['label'] not in ('nine materials',
                                'named terrain descriptor extent', 'vertex RGBA'):
            continue
        key = (row['address'], row['size'])
        if key in seen:
            continue
        seen.add(key)
        value = first_raw[row['offset']:row['offset'] + row['size']]
        if row['label'] == 'named terrain descriptor extent':
            if value not in (pre['terrain_material_0'][:92],
                             pre['terrain_material_1'][:92]):
                raise ValueError('Force-leave descriptor differs from pre-force material')
        if row['label'] == 'vertex RGBA' and value != pre['default_rgba']:
            raise ValueError('Force-leave RGBA differs from pre-force value')
        static.append((row['label'], row['address'], value))
    if not any(x[0] == 'nine materials' for x in static) or not any(
            x[0] == 'named terrain descriptor extent' for x in static):
        raise ValueError('Static material/terrain packet incomplete')

    def decode(step: int, edge: str, prior=()):
        phase = 'force_' + edge
        meta, ranges = load(folder, step, phase, runtime, thread)
        entries = []
        for row in meta['ranges']:
            if row['label'] in MAP:
                entries.append((MAP[row['label']], row['address'],
                                ranges[row['label']]))
        if {x[0] for x in entries} != set(MAP.values()):
            raise ValueError('Complete force dynamic packet required')
        entries.extend(static)
        raw = bytearray()
        named = []
        for label, address, value in entries:
            named.append(dict(label=label, address=address,
                              offset=len(raw), size=len(value)))
            raw.extend(value)
        synthetic = dict(phase='989870_' + edge, invocation=step,
                         runtime=runtime, total_bytes=len(raw), ranges=named)
        return decode_epoch(synthetic, bytes(raw), extra_pool_indices=prior)

    dt = before['realtime_controller']['single_step_dt']
    reports = []
    replays = {1: dict(replay=first_replay,
                       source_enter=first_source_enter,
                       force=first_replay['replay']['force_before_tail'],
                       torque=first_replay['torque_comparison']['tail'][
                           'torque_after_tail'])}
    source_thermal = {}
    native_force_pools = {}
    # First force has an empty lazy cache and is covered by the dedicated
    # source-cache replay. Later steps may reuse it or expose a new miss.
    for step in range(2, manifest['motion']['runtime_steps'] + 1):
        enter = decode(step, 'enter')
        leave = decode(step, 'leave', enter['active_pool_indices'])
        native = {x['pool_index']: x for x in leave['all_pool_records']}
        leave['runtime_contacts']['contacts'] = [native[i] for i in
            enter['active_pool_indices']]
        replay = compare_force_phase(model, enter['runtime_contacts'], enter, leave,
                                     dt=dt, rsqrtss=load_rsqrtss(sse))
        replays[step] = dict(replay=replay, source_enter=enter,
                             force=replay['replay']['force_before_tail'],
                             torque=replay['torque_comparison']['tail'][
                                 'torque_after_tail'])
        errors = [abs(e) for row in replay['contacts'] for key in (
            'anchor_errors', 'history_velocity_errors',
            'micro_history_errors', 'temperature_errors',
            'coupling_errors') for e in row[key]]
        errors += [abs(row[key]) for row in replay['contacts'] for key in (
            'thickness_error', 'reciprocal_error', 'remaining_time_error',
            'wear_grip_error')]
        _, before_raw = load(folder, step, 'force_enter', runtime, thread)
        _, after_raw = load(folder, step, 'force_leave', runtime, thread)
        positives = [x for x in thickness_changes(before_raw['pool'],
                                                 after_raw['pool'])
                     if x['removal_m'] > 0]
        predicted = {row['pool_index']: row['result']['thermal_state'].thickness_30
                     for row in replay['replay']['contacts']}
        for row in positives:
            if row['pool_index'] not in predicted:
                raise ValueError('Native positive wear outside source replay')
            source_thermal[(step, row['pool_index'])] = predicted[row['pool_index']]
        native_force_pools[step] = after_raw['pool']
        reports.append(dict(step=step,
            active_contacts=len(enter['active_pool_indices']),
            force_errors=replay['force_errors'],
            torque_errors=replay['torque_comparison']['errors'],
            max_abs_contact_field_error=max(errors, default=0.0),
            packed_states_exact=sum(x['packed_states_equal']
                                    for x in replay['contacts']),
            active_indices_exact=sum(x['active_index_equal']
                                     for x in replay['contacts']),
            positive_wear_cells=len(positives),
            source_positive_thickness_exact=sum(
                struct.pack('<d', predicted[x['pool_index']]) ==
                struct.pack('<d', x['after_m']) for x in positives)))
    carry = []
    for (step, pool), thickness in source_thermal.items():
        if step >= manifest['motion']['runtime_steps']:
            continue
        _, next_enter = load(folder, step + 1, 'force_enter', runtime, thread)
        next_value = struct.unpack_from('<d', next_enter['pool'],
                                        pool * 0x108 + 0x30)[0]
        carry.append(dict(from_step=step, to_step=step + 1, pool_index=pool,
                          exact=struct.pack('<d', thickness) ==
                                struct.pack('<d', next_value),
                          source_thickness_m=thickness,
                          next_force_entry_thickness_m=next_value))
    report = dict(capture=str(folder), source_sha256=model.sha256,
                first_source_collision_pool_exact_bytes=
                    collision['collision_pool_exact_bytes'],
                first_source_collision_admissions=collision['source_admitted_count'],
                first_source_force_contacts=first_force['contacts'],
                first_source_force_errors=first_force['force_errors'],
                first_source_torque_errors=first_force['torque_errors'],
                pre_force_descriptor_equal_to_first_force_leave=True,
                static_materials_from_first_force_packet=True,
                dynamic_input_provenance='Each step native force entry; source previous '
                                         'ring/collision/sector trajectory not substituted',
                reports=reports, source_wear_to_next_force_entry=carry,
                exact_wear_carryover=sum(x['exact'] for x in carry),
                total_wear_carryover=len(carry))
    return (report, replays) if return_replays else report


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
        'reports', 'exact_wear_carryover', 'total_wear_carryover')}, indent=2))
