"""Replay linked R1 runtime sectors between collision and contact force.

The caller may supply the three carried thermal allocations and gas temperature.
Only the selected sector's thermal and removed-mass fields are advanced.
Native collision data supplies omitted nonthermal inputs for isolated checks;
all material weights and removed-mass constants come from the source TGM.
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
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

from analyze_r1_linked_wear_motion import load  # noqa: E402
from capture_initial_segment_bvh import ANALYSIS_SHA  # noqa: E402
from verify_runtime_angle_table import TWO_PI_VA, INV_72_VA, pe_double  # noqa: E402
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp  # noqa: E402
from tyres.reconstruction.runtime_heat_wear import DepthState  # noqa: E402
from tyres.reconstruction.runtime_initial_segments import initial_angle_pairs  # noqa: E402
from tyres.reconstruction.runtime_sector_mass import sector_removed_mass  # noqa: E402
from tyres.reconstruction.runtime_sector_thermal import (  # noqa: E402
    MATERIAL_KEYS, update_sector_thermal)
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records  # noqa: E402
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor  # noqa: E402
from tyres.reconstruction.runtime_source_thermal import source_thermal_materials  # noqa: E402
from tyres.reconstruction.runtime_source_sector_weight import (  # noqa: E402
    source_sector_bulk_weights, source_sector_removed_materials,
    source_sector_temperature_normalizer)
from tyres.reconstruction.runtime_thermal_schedule import thermal_sector_schedule  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402

R1 = ROOT / 'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
PE = ROOT / 'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe'
REGION_SIZES = {'pool': 504 * 0x108, 'left': 72 * 0x60, 'right': 72 * 0x60}
THERMAL_OFFSETS = tuple(range(0, 0x60, 8))
MASS_KEYS = ('68', 'a0', 'a8', 'b0')


def _double(blob: bytes | bytearray, offset: int) -> float:
    return struct.unpack_from('<d', blob, offset)[0]


def _regions_valid(regions: dict[str, bytes]) -> None:
    if set(regions) != set(REGION_SIZES) or any(
            type(regions[key]) is not bytes or len(regions[key]) != size
            for key, size in REGION_SIZES.items()):
        raise ValueError('Complete byte-exact pool/left/right thermal regions required')


def _cell_location(material: int, cell: int) -> tuple[str, int]:
    if material == 0:
        return 'left', cell * 0x60
    if material == 8:
        return 'right', cell * 0x60
    return 'pool', (cell * 7 + material - 1) * 0x108


def _thermal_cells_equal(a: bytes, b: bytes) -> bool:
    return all(a[i * 0x108 + offset:i * 0x108 + offset + 8] ==
               b[i * 0x108 + offset:i * 0x108 + offset + 8]
               for i in range(504) for offset in (*THERMAL_OFFSETS, 0xf0))


def _materials(folder: Path, model) -> tuple[list[dict[str, float]], dict]:
    path = folder / 'thermal/028.bin'
    meta = json.loads((folder / 'thermal/028.json').read_text())
    raw = path.read_bytes()
    if (meta['phase'], meta['step'], meta['edge']) != (
            'runtime_sector', 2, 'enter') or hashlib.sha256(raw).hexdigest() != meta['sha256']:
        raise ValueError('Linked first active native sector identity/hash')
    row = next(item for item in meta['ranges'] if item['label'] == 'materials')
    source = source_thermal_materials(model)
    weights = source_sector_bulk_weights(source)
    removed_materials = source_sector_removed_materials(model, source)
    normalizer = source_sector_temperature_normalizer(weights)
    if struct.pack('<d', normalizer) != raw[0x3f0:0x3f8]:
        raise ValueError('Source sector-temperature normalizer differs')
    materials = []
    source_exact = 0
    native_only = set()
    for index, source_row in enumerate(source['materials']):
        prepared = {}
        for key in (*MATERIAL_KEYS, *MASS_KEYS):
            actual = _double(raw, row['offset'] + index * 0x1cf8 + int(key, 16))
            name = '0x' + key
            expected = (weights[index] if key == '98' else
                        removed_materials[index][key] if key in MASS_KEYS else
                        source_row['fields'].get(name, source_row['prepared_inputs'].get(name)))
            if expected is None:
                native_only.add(name)
                prepared[key] = actual
            else:
                if struct.pack('<d', expected) != struct.pack('<d', actual):
                    raise ValueError(f'Source thermal material {index}/{name} differs')
                prepared[key] = expected
                source_exact += 1
        materials.append(prepared)
    if native_only:
        raise ValueError(f'Unexpected native-only thermal material fields: {native_only}')
    cp = source_gas_cp_records(model)
    axis = next(item for item in meta['ranges'] if item['label'] == 'cp_axis')
    values = next(item for item in meta['ranges'] if item['label'] == 'cp_values')
    if (raw[axis['offset']:axis['offset'] + axis['size']] !=
            b''.join(struct.pack('<2d', *pair) for pair in cp['axis']) or
            raw[values['offset']:values['offset'] + values['size']] !=
            struct.pack('<' + str(len(cp['values'])) + 'd', *cp['values'])):
        raise ValueError('Source gas Cp differs from linked native material capture')
    return materials, {'source_material_exact': source_exact,
                       'native_only_material_fields': sorted(native_only),
                       'source_temperature_normalizer': normalizer,
                       'source_cp': cp, 'source_thermal_sha256': source['source_sha256']}


def _comparison(predicted: bytes, native: bytes, *, material_count: int) -> dict:
    stride = 0x108 if material_count == 504 else 0x60
    count = exact = 0
    first = None
    for index in range(material_count):
        for offset in THERMAL_OFFSETS:
            at = index * stride + offset
            count += 1
            if predicted[at:at + 8] == native[at:at + 8]:
                exact += 1
            elif first is None:
                first = {'record': index, 'offset': hex(offset),
                         'source': _double(predicted, at), 'native': _double(native, at)}
        if material_count == 504:
            at = index * stride + 0xf0
            count += 1
            if predicted[at:at + 8] == native[at:at + 8]:
                exact += 1
            elif first is None:
                first = {'record': index, 'offset': '0xf0',
                         'source': _double(predicted, at), 'native': _double(native, at)}
    return {'exact': exact, 'total': count, 'first_mismatch': first}


def replay_step(folder: Path, step: int, *, incoming_regions: dict[str, bytes] | None = None,
                incoming_gas_temperature: float | None = None,
                incoming_collision_pool: bytes | None = None,
                incoming_runtime_header: bytes | None = None,
                incoming_collision_header: bytes | None = None) -> dict:
    """Produce one source thermal pre-force state, with explicit carry inputs.

    If no carry is supplied, prior native gas-leave allocations seed an
    *isolated* formula check. Supplying all three allocations allows a source
    composer to carry state without reloading native thermal values.
    """
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    if step not in (2, 4) or manifest['motion']['runtime_steps'] < step:
        raise ValueError('Linked four-step R1 sector step 2 or 4 required')
    runtime, thread = manifest['runtime'], manifest['thread']
    model = load_tgm(R1).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned R1 source/capture identity differs')
    materials, material_report = _materials(folder, model)
    packets = {phase: load(folder, step, phase, runtime, thread)[1]
               for phase in ('runtime_enter', 'collision_enter',
                             'collision_leave', 'force_enter', 'gas_enter')}
    if not _thermal_cells_equal(packets['collision_enter']['pool'],
                                packets['collision_leave']['pool']):
        raise ValueError('Collision changed thermal pool fields')
    if incoming_regions is None:
        previous = load(folder, step - 1, 'gas_leave', runtime, thread)[1]
        if not _thermal_cells_equal(previous['pool'],
                                    packets['collision_leave']['pool']):
            raise ValueError('Native prior gas/collision thermal continuity failed')
        incoming_regions = {key: previous[key] for key in REGION_SIZES}
        region_origin = 'native_previous_gas_leave'
    else:
        _regions_valid(incoming_regions)
        region_origin = 'caller_source_carry'
    _regions_valid(incoming_regions)
    # Collision contributes nonthermal contact fields. A linked source
    # collision producer can supply that complete pool independently.
    if incoming_collision_pool is None:
        collision_pool = packets['collision_leave']['pool']
        collision_origin = 'native_collision_leave'
    else:
        if type(incoming_collision_pool) is not bytes or len(incoming_collision_pool) != REGION_SIZES['pool']:
            raise ValueError('Complete source collision pool required')
        collision_pool = incoming_collision_pool
        collision_origin = 'caller_source_collision'
    # Every thermal state and f0 history comes from explicit carry input.
    pool = bytearray(collision_pool)
    for index in range(504):
        base = index * 0x108
        for offset in (*THERMAL_OFFSETS, 0xf0):
            pool[base + offset:base + offset + 8] = incoming_regions['pool'][
                base + offset:base + offset + 8]
    regions = {'pool': pool, 'left': bytearray(incoming_regions['left']),
               'right': bytearray(incoming_regions['right'])}
    if incoming_runtime_header is None:
        entry = packets['runtime_enter']['runtime_header']
        runtime_header_origin = 'native_runtime_enter'
    else:
        if type(incoming_runtime_header) is not bytes or len(incoming_runtime_header) != 0x1408:
            raise ValueError('Complete source runtime-entry header required')
        entry = incoming_runtime_header
        runtime_header_origin = 'caller_source_runtime_entry'
    if incoming_collision_header is None:
        collision = packets['collision_leave']['runtime_header']
        collision_header_origin = 'native_collision_leave'
    else:
        if type(incoming_collision_header) is not bytes or len(incoming_collision_header) != 0x1408:
            raise ValueError('Complete source collision-leave header required')
        collision = incoming_collision_header
        collision_header_origin = 'caller_source_collision_leave'
    native_force = packets['force_enter']['runtime_header']
    phase = struct.unpack_from('<I', entry, 0x3f8)[0]
    sectors = tuple(struct.unpack_from('<10H', collision, 0x400 + sector * 0x60)
                    for sector in range(8))
    schedule = thermal_sector_schedule(phase, 1.0 / 2400.0, sectors)
    if schedule['selected_sectors'] != ((1,) if step == 2 else (2,)) or \
            schedule['final_phase'] != struct.unpack_from('<I', native_force, 0x3f8)[0]:
        raise ValueError('Linked runtime phase/sector schedule differs')
    cp_data = material_report['source_cp']
    cp = PreparedGasCp(cp_data['axis'], cp_data['values'],
                       struct.unpack_from('<4f', collision, 0x1288))
    factor = source_gas_factor(model)['factor_1268']
    if struct.pack('<d', factor) != collision[0x1268:0x1270]:
        raise ValueError('TGM gas factor differs from runtime')
    if incoming_gas_temperature is None:
        gas_reference = _double(collision, 0x12c0)
        gas_origin = 'native_collision_entry'
    else:
        gas_reference = float(incoming_gas_temperature)
        gas_origin = 'caller_source_carry'
    if not math.isfinite(gas_reference) or gas_reference <= 0:
        raise ValueError('Finite positive carried gas temperature required')
    gas = gas_reference
    cp_value = cp.evaluate(gas_reference)
    gas_factor = factor / (cp_value * _double(collision, 0x12b8))
    velocity = struct.unpack_from('<3d', entry, 0xef0)
    speed = math.sqrt((velocity[0] * velocity[0] + velocity[1] * velocity[1]) +
                      velocity[2] * velocity[2])
    header = bytearray(collision)
    struct.pack_into('<d', header, 0x3f0, material_report['source_temperature_normalizer'])
    pe = PE.read_bytes()
    if hashlib.sha256(pe).hexdigest() != ANALYSIS_SHA:
        raise ValueError('Pinned native angle constants PE differs')
    center_pairs = initial_angle_pairs(pe_double(pe, TWO_PI_VA),
                                       pe_double(pe, INV_72_VA))
    stage_rows = []
    for sector in schedule['selected_sectors']:
        cells = sectors[sector]
        remaining_thickness = tuple(tuple(
            _double(regions['pool'], (cell * 7 + material) * 0x108 + 0x30)
            for material in range(7)) for cell in range(72))
        mass = sector_removed_mass(cells, materials[1:8],
                                   remaining_thickness, center_pairs)
        sector_offset = 0x400 + sector * 0x60
        struct.pack_into('<7d', header, sector_offset + 0x18, *mass.fields_18_48)
        states, timers, histories = [], [], []
        for cell in cells:
            state_row, timer_row, history_row = [], [], []
            for material in range(9):
                label, offset = _cell_location(material, cell)
                values = struct.unpack_from('<12d', regions[label], offset)
                state_row.append(DepthState(values[:5], values[6], values[7], values[8:12]))
                if 1 <= material <= 7:
                    timer_row.append(values[5])
                    history_row.append(_double(regions[label], offset + 0xf0))
            states.append(tuple(state_row))
            timers.append(tuple(timer_row))
            histories.append(tuple(history_row))
        result = update_sector_thermal(
            tuple(states), materials, remaining_times_28=tuple(timers),
            histories_f0=tuple(histories), thermal_enabled=bool(collision[0x13d0]),
            wear_enabled=bool(collision[0x13d1]), sector_heat_58=_double(header, sector_offset + 0x58),
            gas_temperature=gas_reference, gas_accumulator=gas, gas_factor=gas_factor,
            angular_speed=speed, radius_718=_double(collision, 0x718),
            emissivity_1250=_double(collision, 0x1250),
            history_origin_b58=_double(collision, 0xb58),
            history_rate_b60=_double(collision, 0xb60))
        gas = result.gas_temperature_12c0
        struct.pack_into('<2d', header, sector_offset + 0x50,
                         result.weighted_temperature_50, result.sector_heat_58)
        for row, cell in enumerate(cells):
            for material in range(9):
                label, at = _cell_location(material, cell)
                prior_timer = _double(regions[label], at + 0x28)
                state = result.states[row][material]
                timer = (result.remaining_times_28[row][material - 1]
                         if 1 <= material <= 7 else prior_timer)
                struct.pack_into('<12d', regions[label], at,
                                 *state.temperatures, timer, state.thickness_30,
                                 state.reciprocal_38, *state.coefficients_40_58)
                if 1 <= material <= 7:
                    struct.pack_into('<d', regions[label], at + 0xf0,
                                     result.histories_f0[row][material - 1])
        stage_rows.append({'sector': sector, 'cells': cells,
                           'removed_mass_moments': mass.fields_18_48,
                           'gas_before': gas_reference, 'gas_after': gas,
                           'cp': cp_value, 'gas_factor': gas_factor})
    struct.pack_into('<I', header, 0x3f8, schedule['final_phase'])
    struct.pack_into('<d', header, 0x12c0, gas)
    output = {key: bytes(value) for key, value in regions.items()}
    native = {'pool': packets['force_enter']['pool'],
              'left': packets['gas_enter']['left'],
              'right': packets['gas_enter']['right']}
    comparison = {key: _comparison(output[key], native[key],
                                  material_count=504 if key == 'pool' else 72)
                  for key in REGION_SIZES}
    full_pool_exact = output['pool'] == native['pool']
    return {'regions': output, 'gas_temperature_k': gas,
            'header': bytes(header),
            'schedule': {key: value for key, value in schedule.items()
                         if key != 'limitation'},
            'stages': stage_rows,
            'comparison': comparison,
            'full_force_entry_pool_bitwise': full_pool_exact,
            'gas_pre_force_bitwise': struct.pack('<d', gas) == native_force[0x12c0:0x12c8],
            'phase_pre_force_bitwise': header[0x3f8:0x3fc] == native_force[0x3f8:0x3fc],
            'full_pre_force_header_bitwise': bytes(header) == native_force,
            'input_origin': {'thermal_regions': region_origin,
                             'gas_temperature': gas_origin,
                             'collision_nonthermal_fields': collision_origin,
                             'runtime_entry_header': runtime_header_origin,
                             'collision_leave_header': collision_header_origin,
                             'material_0x98': 'source_TGM',
                             'material_mass_constants': 'source_TGM'},
            'source_materials': {key: value for key, value in material_report.items()
                                 if key != 'source_cp'}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--step', type=int, choices=(2, 4), required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    result = replay_step(args.capture, args.step)
    report = {key: value for key, value in result.items()
              if key not in ('regions', 'header')}
    report['capture'] = str(args.capture)
    report['step'] = args.step
    report['scope'] = ('Isolated source thermal sector formula with explicit native prior '
                       'gas-leave seed; source carry API accepts all three regions, gas T '
                       'and a complete collision pool. This CLI invocation uses native '
                       'collision fields as inputs; material weights/mass constants '
                       'are source-produced.')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'step': args.step, 'comparison': result['comparison'],
                      'gas_pre_force_bitwise': result['gas_pre_force_bitwise'],
                      'full_pre_force_header_bitwise': result['full_pre_force_header_bitwise'],
                      'full_force_entry_pool_bitwise': result['full_force_entry_pool_bitwise']}))


if __name__ == '__main__':
    main()
