"""Compare a linked native active sector with the explicit source thermal step."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from capture_r1_contact_thermal_trajectory import validate_directory
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp
from tyres.reconstruction.runtime_heat_wear import DepthState
from tyres.reconstruction.runtime_source_thermal import source_thermal_materials
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor
from tyres.reconstruction.runtime_sector_thermal import (MATERIAL_KEYS,
                                                         update_sector_thermal)
from tyres.reconstruction.tgm_input import load_tgm

R1 = Path(__file__).resolve().parents[2] / 'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'


def compare(folder: Path, *, input_regions: dict[str, bytes] | None = None) -> dict:
    """Replay with native dynamic inputs or explicit caller-supplied regions.

    Native packets remain the comparison target. Overrides are accepted only
    for the complete pool/left/right thermal allocations; other motion and
    sector-control inputs retain their captured provenance.
    """
    folder = Path(folder)
    before = json.loads((folder / 'before.json').read_text(encoding='utf-8'))
    manifest = validate_directory(folder, before, before['target_tgm_sha256'])
    if (manifest['runtime_steps'], manifest['first_active_sector_step'],
            manifest['sector_calls_per_step']) != (2, 2, [0, 1]):
        raise ValueError('Comparator requires observed two-step R1 sector fixture')

    def packet(index: int):
        meta = json.loads((folder / f'{index:03d}.json').read_text(encoding='utf-8'))
        raw = (folder / f'{index:03d}.bin').read_bytes()
        return meta, raw, {row['label']: row for row in meta['ranges']}

    initial, entry, native = packet(25), packet(28), packet(29)
    meta, raw, ranges = entry
    supplied_regions = []
    if input_regions is not None:
        if set(input_regions) != {'pool', 'left', 'right'}:
            raise ValueError('Complete pool/left/right thermal inputs required')
        replacement = bytearray(raw)
        for label, payload in input_regions.items():
            target = ranges[label]
            if not isinstance(payload, bytes) or len(payload) != target['size']:
                raise ValueError(f'Thermal region size/type mismatch: {label}')
            replacement[target['offset']:target['offset'] + target['size']] = payload
        raw = bytes(replacement)
        entry = meta, raw, ranges
        supplied_regions = sorted(input_regions)
    runtime = int(meta['runtime'], 16)
    sector = (int(meta['args'][1], 16) - runtime - 0x400) // 0x60
    if not 0 <= sector < 8:
        raise ValueError('Sector argument does not point to one of eight records')
    sector_offset = 0x400 + sector * 0x60
    angular_cells = struct.unpack_from('<10H', raw, sector_offset)
    if len(set(angular_cells)) != 10 or any(c >= 72 for c in angular_cells):
        raise ValueError('Ten unique selected thermal cells required')
    double = lambda offset: struct.unpack_from('<d', raw, offset)[0]
    material_start = ranges['materials']['offset']
    materials = [{key: struct.unpack_from('<d', raw,
                  material_start + m * 0x1cf8 + int(key, 16))[0]
                  for key in MATERIAL_KEYS} for m in range(9)]
    model = load_tgm(R1).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source/capture TGM mismatch')
    source_materials = source_thermal_materials(model)['materials']
    source_material_fields_exact = 0
    native_only_keys = set()
    for material, source_row in zip(materials, source_materials):
        for key in MATERIAL_KEYS:
            prefixed = '0x' + key
            if prefixed in source_row['fields']:
                value = source_row['fields'][prefixed]
            elif prefixed in source_row['prepared_inputs']:
                value = source_row['prepared_inputs'][prefixed]
            else:
                native_only_keys.add(prefixed)
                continue
            if struct.pack('<d', value) != struct.pack('<d', material[key]):
                raise ValueError('TGM-derived prepared thermal material differs from native')
            material[key] = value
            source_material_fields_exact += 1
    cp_axis = ranges['cp_axis']
    cp_values = ranges['cp_values']
    source_cp = source_gas_cp_records(model)
    if (raw[cp_axis['offset']:cp_axis['offset'] + cp_axis['size']] !=
            b''.join(struct.pack('<2d', *row) for row in source_cp['axis']) or
            raw[cp_values['offset']:cp_values['offset'] + cp_values['size']] !=
            struct.pack('<' + str(len(source_cp['values'])) + 'd',
                        *source_cp['values'])):
        raise ValueError('TGM Cp differs from same-sector captured vectors')
    source_factor = source_gas_factor(model)['factor_1268']
    if struct.pack('<d', source_factor) != raw[0x1268:0x1270]:
        raise ValueError('TGM gas factor differs from same-sector native field')
    cp = PreparedGasCp(source_cp['axis'], source_cp['values'],
                       struct.unpack_from('<4f', raw, 0x1288))
    specific_heat = cp.evaluate(double(0x12c0))
    gas_factor = source_factor / (specific_heat * double(0x12b8))

    def state(packet_data, cell: int, material: int):
        _, payload, layout = packet_data
        if material == 0:
            r, offset = layout['left'], cell * 0x60
        elif material == 8:
            r, offset = layout['right'], cell * 0x60
        else:
            r, offset = layout['pool'], (cell * 7 + material - 1) * 0x108
        start = r['offset'] + offset
        values = struct.unpack_from('<12d', payload, start)
        history = (struct.unpack_from('<d', payload, start + 0xf0)[0]
                   if 1 <= material <= 7 else None)
        return DepthState(values[:5], values[6], values[7], values[8:12]), values[5], history

    states = []
    timers = []
    histories = []
    for cell in angular_cells:
        row = [state(entry, cell, material) for material in range(9)]
        states.append(tuple(x[0] for x in row))
        timers.append(tuple(row[m][1] for m in range(1, 8)))
        histories.append(tuple(row[m][2] for m in range(1, 8)))
    old_sector_heat = double(sector_offset + 0x58)
    angular_velocities = {
        'runtime_entry': struct.unpack_from('<3d', initial[1], 0xef0),
        'sector_entry': struct.unpack_from('<3d', raw, 0xef0),
    }
    candidates = []
    for name, velocity in angular_velocities.items():
        speed = math.sqrt((velocity[0] * velocity[0] + velocity[1] * velocity[1]) +
                          velocity[2] * velocity[2])
        result = update_sector_thermal(
            tuple(states), materials, remaining_times_28=tuple(timers),
            histories_f0=tuple(histories), thermal_enabled=bool(raw[0x13d0]),
            wear_enabled=bool(raw[0x13d1]), sector_heat_58=old_sector_heat,
            gas_temperature=double(0x12c0), gas_factor=gas_factor,
            angular_speed=speed, radius_718=double(0x718),
            emissivity_1250=double(0x1250),
            history_origin_b58=double(0xb58), history_rate_b60=double(0xb60))
        exact_temperatures = 0
        max_abs_temperature_error = 0.0
        first_mismatch = None
        exact_timers = exact_histories = exact_thickness = exact_coefficients = 0
        for i, cell in enumerate(angular_cells):
            for material in range(9):
                actual, timer, history = state(native, cell, material)
                predicted = result.states[i][material]
                for depth, (a, b) in enumerate(zip(predicted.temperatures,
                                                    actual.temperatures)):
                    same = struct.pack('<d', a) == struct.pack('<d', b)
                    exact_temperatures += same
                    max_abs_temperature_error = max(max_abs_temperature_error,
                                                    abs(a - b))
                    if not same and first_mismatch is None:
                        first_mismatch = {'cell': cell, 'material': material,
                                          'depth': depth, 'predicted': a,
                                          'native': b}
                exact_thickness += (struct.pack('<2d', predicted.thickness_30,
                                     predicted.reciprocal_38) ==
                                    struct.pack('<2d', actual.thickness_30,
                                     actual.reciprocal_38))
                exact_coefficients += (struct.pack('<4d', *predicted.coefficients_40_58)
                                       == struct.pack('<4d', *actual.coefficients_40_58))
                if 1 <= material <= 7:
                    exact_timers += (struct.pack('<d', result.remaining_times_28[i][material-1])
                                     == struct.pack('<d', timer))
                    exact_histories += (struct.pack('<d', result.histories_f0[i][material-1])
                                        == struct.pack('<d', history))
        native_raw = native[1]
        candidates.append({'angular_speed_source': name, 'angular_speed': speed,
                           'exact_temperatures': exact_temperatures,
                           'temperature_total': 450,
                           'max_abs_temperature_error': max_abs_temperature_error,
                           'first_mismatch': first_mismatch,
                           'exact_timer_fields': exact_timers,
                           'exact_history_fields': exact_histories,
                           'exact_thickness_reciprocal_pairs': exact_thickness,
                           'exact_coupling_quads': exact_coefficients,
                           'predicted_gas_temperature_k': result.gas_temperature_12c0,
                           'native_gas_temperature_k': struct.unpack_from('<d', native_raw, 0x12c0)[0],
                           'gas_temperature_bitwise': (struct.pack('<d', result.gas_temperature_12c0) ==
                                                       native_raw[0x12c0:0x12c8]),
                           'sector_weighted_temperature_bitwise': (
                               struct.pack('<d', result.weighted_temperature_50) ==
                               native_raw[sector_offset+0x50:sector_offset+0x58]),
                           'sector_heat_reset_bitwise': (
                               struct.pack('<d', result.sector_heat_58) ==
                               native_raw[sector_offset+0x58:sector_offset+0x60])})
    return {'capture': str(folder), 'source_sha256': manifest['source_sha256'],
            'target_tgm_sha256': manifest['target_tgm_sha256'],
            'sector_index': sector, 'angular_cells': angular_cells,
            'active_contacts': meta['active_contacts'],
            'source_material_fields_exact': source_material_fields_exact,
            'material_keys_remaining_native': sorted(native_only_keys),
            'source_cp_scalars_exact': len(source_cp['axis']) * 3,
            'source_factor_exact': True,
            'caller_supplied_thermal_regions': supplied_regions,
            'gas_specific_heat': specific_heat, 'gas_factor': gas_factor,
            'candidates': candidates,
            'scope': 'one native sector with TGM-derived matching material fields except 0x98, Cp vectors and gas factor; dynamic state, Cp boundary policy and preceding contact/collision remain native inputs'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    report = compare(args.capture)
    if args.out:
        if args.out.exists():
            parser.error('Fresh output path required')
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n',
                            encoding='utf-8')
    print(json.dumps(report['candidates'], indent=2))
