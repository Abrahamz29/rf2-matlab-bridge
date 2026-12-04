"""Summarize logical R1 thermal-cell and gas deltas in a validated raw run."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from capture_r1_contact_thermal_trajectory import validate_directory
from tyres.reconstruction.runtime_initial_thermal_grid import initial_thermal_grid
from tyres.reconstruction.runtime_source_thermal import source_thermal_materials
from tyres.reconstruction.tgm_input import load_tgm

R1 = Path(__file__).resolve().parents[2] / 'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'

FIELDS = ('T0', 'T1', 'T2', 'T3', 'T4', 'timer_28', 'thickness_30',
          'reciprocal_38', 'coupling_40', 'coupling_48', 'coupling_50',
          'coupling_58')
PAIRS = ((0, 16, 'constructor'), (16, 17, 'constructor_to_runtime'),
         (17, 24, 'runtime_step1'), (20, 21, 'contacts_step1'),
         (25, 34, 'runtime_step2'), (26, 27, 'collision_step2'),
         (28, 29, 'active_sector'), (30, 31, 'contacts_step2'),
         (32, 33, 'gas_step2'))


def analyze(folder: Path) -> dict:
    folder = Path(folder)
    before = json.loads((folder / 'before.json').read_text(encoding='utf-8'))
    manifest = validate_directory(folder, before, before['target_tgm_sha256'])
    cache = {}

    def packet(index: int):
        if index not in cache:
            meta = json.loads((folder / f'{index:03d}.json').read_text(encoding='utf-8'))
            raw = (folder / f'{index:03d}.bin').read_bytes()
            ranges = {row['label']: row for row in meta['ranges']}
            cache[index] = (meta, raw, ranges)
        return cache[index]

    def cells(index: int) -> tuple[tuple[int, ...], ...]:
        _, raw, ranges = packet(index)
        out = []
        for cell in range(72):
            for material in range(9):
                if material == 0:
                    row, offset = ranges['left'], cell * 0x60
                elif material == 8:
                    row, offset = ranges['right'], cell * 0x60
                else:
                    row, offset = ranges['pool'], (cell * 7 + material - 1) * 0x108
                out.append(struct.unpack_from('<12Q', raw,
                                               row['offset'] + offset))
        return tuple(out)

    def gas(index: int) -> dict:
        _, raw, _ = packet(index)
        return dict(zip(('volume_m3', 'amount_mol', 'temperature_k',
                         'absolute_pressure_pa', 'carcass_temperature_k',
                         'normal_load_n'),
                        (struct.unpack_from('<d', raw, offset)[0]
                         for offset in (0x12b0, 0x12b8, 0x12c0, 0x12c8,
                                        0x12d0, 0x12d8))))

    deltas = []
    for left, right, name in PAIRS:
        a, b = cells(left), cells(right)
        _, left_raw, left_ranges = packet(left)
        _, right_raw, right_ranges = packet(right)
        pool_a = left_raw[left_ranges['pool']['offset']:
                          left_ranges['pool']['offset'] + left_ranges['pool']['size']]
        pool_b = right_raw[right_ranges['pool']['offset']:
                           right_ranges['pool']['offset'] + right_ranges['pool']['size']]
        wear_changes = {label: sum(
            pool_a[i * 0x108 + offset:i * 0x108 + offset + 8] !=
            pool_b[i * 0x108 + offset:i * 0x108 + offset + 8]
            for i in range(504))
            for label, offset in (('thickness_30', 0x30),
                                  ('history_f0', 0xf0),
                                  ('wear_grip_f8', 0xf8))}
        changed = [sum(x[field] != y[field] for x, y in zip(a, b))
                   for field in range(12)]
        changed_cells = [(cell, material) for cell in range(72)
                         for material in range(9)
                         if a[cell * 9 + material] != b[cell * 9 + material]]
        max_abs = []
        for field in range(12):
            max_abs.append(max(abs(struct.unpack('<d', struct.pack('<Q', x[field]))[0] -
                                   struct.unpack('<d', struct.pack('<Q', y[field]))[0])
                               for x, y in zip(a, b)))
        deltas.append({'name': name, 'from_sequence': left,
                       'to_sequence': right, 'changed_cells': len(changed_cells),
                       'changed_field_counts': dict(zip(FIELDS, changed)),
                       'pool_wear_field_changes': wear_changes,
                       'max_abs_field_delta': dict(zip(FIELDS, max_abs)),
                       'first_changed_cells': changed_cells[:24],
                       'gas_before': gas(left), 'gas_after': gas(right)})

    sector_meta, sector_raw, _ = packet(28)
    runtime = int(sector_meta['runtime'], 16)
    sector_index = (int(sector_meta['args'][1], 16) - runtime - 0x400) // 0x60
    if not 0 <= sector_index < 8:
        raise ValueError('Selected sector argument')
    sector_offset = 0x400 + sector_index * 0x60
    sector_cells = struct.unpack_from('<10H', sector_raw, sector_offset)
    model = load_tgm(R1).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source/capture R1 TGM mismatch')
    virgin = initial_thermal_grid(source_thermal_materials(model), 298.15)
    first = cells(0)
    source_initial_exact = 0
    for row, native in zip(virgin, first):
        expected = (*row['temperatures'], row['remaining_time_28'],
                    row['thickness_30'], row['reciprocal_38'],
                    *row['coefficients_40_58'])
        source_initial_exact += sum(struct.pack('<d', value) ==
                                    struct.pack('<Q', word)
                                    for value, word in zip(expected, native))
    return {'capture': str(folder), 'source_sha256': manifest['source_sha256'],
            'target_tgm_sha256': manifest['target_tgm_sha256'],
            'runtime_steps': manifest['runtime_steps'],
            'first_active_step': manifest['first_active_step'],
            'first_active_sector_step': manifest['first_active_sector_step'],
            'selected_sector_index': sector_index,
            'selected_sector_cells': sector_cells,
            'source_initial_exact_fields': source_initial_exact,
            'source_initial_total_fields': 648 * 12,
            'allocation_transition': manifest['allocation_transition'],
            'volume_table_sha256': manifest['volume_table_sha256'],
            'deltas': deltas,
            'scope': 'logical first-12-double grid comparison and gas fields; pool contact/history fields outside these 12 require separate analysis'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    result = analyze(args.capture)
    if args.out:
        if args.out.exists():
            parser.error('Fresh output path required')
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n',
                            encoding='utf-8')
    print(json.dumps({'selected_sector_index': result['selected_sector_index'],
                      'selected_sector_cells': result['selected_sector_cells'],
                      'deltas': [{k: row[k] for k in ('name', 'changed_cells',
                                                     'changed_field_counts')}
                                 for row in result['deltas']]}, indent=2))
