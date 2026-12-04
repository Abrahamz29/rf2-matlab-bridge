"""Audit contact-list, bristle-state and rigid force changes in the linked R1 run.

This compares native phase boundaries only. The capture has no terrain/cache
allocation, so it cannot drive the prepared source force replay.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_r1_contact_thermal_trajectory import validate_directory
from tyres.reconstruction.runtime_collision_prune import (UNVISITED_DEPTH,
                                                          prune_collision_contacts)

PAIRS = ((17, 18, 'pre_collision_step1'), (18, 19, 'collision_body_step1'),
         (20, 21, 'contacts_step1'), (25, 26, 'pre_collision_step2'),
         (26, 27, 'collision_body_step2'), (28, 29, 'sector_step2'),
         (30, 31, 'contacts_step2'))


def analyze(folder: Path) -> dict:
    folder = Path(folder)
    before = json.loads((folder / 'before.json').read_text(encoding='utf-8'))
    validated = validate_directory(folder, before, before['target_tgm_sha256'])
    cache = {}

    def packet(index: int) -> dict:
        if index in cache:
            return cache[index]
        meta = json.loads((folder / f'{index:03d}.json').read_text(encoding='utf-8'))
        raw = (folder / f'{index:03d}.bin').read_bytes()
        ranges = {row['label']: row for row in meta['ranges']}
        def part(label):
            row = ranges[label]
            return raw[row['offset']:row['offset'] + row['size']]
        head, pool, active = part('runtime'), part('pool'), part('active')
        pool_address = int(ranges['pool']['address'], 16)
        active_indices = tuple((address - pool_address) // 0x108
                               for address in struct.unpack('<' + str(len(active) // 8) + 'Q', active))
        if (len(set(active_indices)) != len(active_indices) or
                any(not 0 <= i < 504 for i in active_indices)):
            raise ValueError(f'Invalid active pool list in packet {index}')
        records = []
        for i in range(504):
            row = pool[i * 0x108:(i + 1) * 0x108]
            active_index, cache_index, cell, material, packed = struct.unpack_from('<hHHBB', row, 0x60)
            records.append(dict(active_index=active_index, cache_index=cache_index,
                                cell=cell, material=material, packed=packed,
                                bristles=(packed & 3, (packed >> 2) & 3),
                                collision_depth=struct.unpack_from('<d', row, 0xc0)[0],
                                anchors=tuple(struct.unpack_from('<3d', row, 0x68 + j * 0x18)
                                              for j in range(2)),
                                micro=struct.unpack_from('<2f', row, 0xb8),
                                history=struct.unpack_from('<d', row, 0xf0)[0],
                                wear_grip=struct.unpack_from('<d', row, 0xf8)[0]))
        result = dict(meta=meta, raw=raw, head=head, pool=pool,
                      active=active_indices, records=records,
                      force=struct.unpack_from('<3d', head, 0xe20),
                      torque=struct.unpack_from('<3d', head, 0xf38))
        cache[index] = result
        return result

    rows = []
    for left, right, name in PAIRS:
        a, b = packet(left), packet(right)
        contact_rows = []
        for i, (old, new) in enumerate(zip(a['records'], b['records'])):
            old_raw = a['pool'][i * 0x108:(i + 1) * 0x108]
            new_raw = b['pool'][i * 0x108:(i + 1) * 0x108]
            if old_raw == new_raw:
                continue
            contact_rows.append(dict(pool_index=i, entered=i not in a['active'] and i in b['active'],
                                     left=i in a['active'] and i not in b['active'],
                                     index_before=old['active_index'], index_after=new['active_index'],
                                     cell_before=old['cell'], cell_after=new['cell'],
                                     material_before=old['material'], material_after=new['material'],
                                     states_before=old['bristles'], states_after=new['bristles'],
                                     packed_before=old['packed'], packed_after=new['packed'],
                                     changed_bytes=sum(x != y for x, y in zip(old_raw, new_raw)),
                                     changed_offsets=[hex(j) for j, (x, y) in enumerate(zip(old_raw, new_raw))
                                                      if x != y]))
        def established(p):
            return [i for i in p['active'] if p['records'][i]['bristles'] != (0, 0)]
        rows.append(dict(name=name, from_sequence=left, to_sequence=right,
                         active_before=len(a['active']), active_after=len(b['active']),
                         active_added=sorted(set(b['active']) - set(a['active'])),
                         active_removed=sorted(set(a['active']) - set(b['active'])),
                         established_before=established(a), established_after=established(b),
                         unvisited_after=[i for i in b['active']
                                          if b['records'][i]['collision_depth'] == UNVISITED_DEPTH],
                         force_before=a['force'], force_after=b['force'],
                         force_delta=tuple(y - x for x, y in zip(a['force'], b['force'])),
                         torque_before=a['torque'], torque_after=b['torque'],
                         torque_delta=tuple(y - x for x, y in zip(a['torque'], b['torque'])),
                         changed_pool_records=len(contact_rows),
                         changed_bristle_state_records=sum(c['packed_before'] != c['packed_after'] for c in contact_rows),
                         changed_contact_rows=contact_rows))
    collision_persistence = []
    for left, right, step in ((18, 19, 1), (26, 27, 2)):
        a, b = packet(left), packet(right)
        predicted = prune_collision_contacts(
            a['active'], {i: a['records'][i]['collision_depth'] for i in a['active']})
        retained = set(predicted['active_pool_indices'])
        after = set(b['active'])
        unvisited = [i for i in b['active']
                     if b['records'][i]['collision_depth'] == UNVISITED_DEPTH]
        collision_persistence.append(dict(step=step,
            entering=len(a['active']), after_prune=len(predicted['active_pool_indices']),
            leaving=len(b['active']), predicted_prune_removed=sorted(set(a['active']) - retained),
            retained_indices_in_same_order=tuple(i for i in b['active'] if i in retained)
                == predicted['active_pool_indices'],
            newly_admitted_in_leave_order=[i for i in b['active'] if i not in retained],
            retained_refreshed=sum(i in retained and
                b['records'][i]['collision_depth'] != UNVISITED_DEPTH for i in b['active']),
            unvisited_retained=[i for i in unvisited if i in retained],
            newly_admitted_positive_depth=all(b['records'][i]['collision_depth'] > 0
                                               for i in after - retained),
            source_prune_sentinel_bits=struct.pack('<d', UNVISITED_DEPTH).hex()))
    return dict(capture=str(folder), source_sha256=validated['source_sha256'],
                target_tgm_sha256=validated['target_tgm_sha256'],
                phase_pairs=rows,
                collision_persistence=collision_persistence,
                limitation='Native boundary linkage only; terrain/cache allocation was not captured for source force replay')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    report = analyze(args.capture)
    if args.out:
        if args.out.exists():
            parser.error('Fresh output path required')
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps([{key: row[key] for key in ('name', 'active_before', 'active_after',
                                                'force_delta', 'torque_delta',
                                                'changed_pool_records', 'changed_bristle_state_records')}
                      for row in report['phase_pairs']], indent=2))
