"""Rebuild R1 virgin thermal grid and gas seed from TGM plus constructor inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[2]),
                str(Path(__file__).resolve().parent)]
from capture_r1_contact_thermal_trajectory import validate_directory
from tyres.reconstruction.gas_state import initialize_gas
from tyres.reconstruction.lookup_runtime import Axis, evaluate_cubic, interpolate_coefficients
from tyres.reconstruction.runtime_initial_thermal_grid import initial_thermal_grid
from tyres.reconstruction.runtime_source_thermal import source_thermal_materials
from tyres.reconstruction.tgm_input import load_tgm

ROOT = Path(__file__).resolve().parents[2]
R1 = ROOT / 'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
TABLE = ROOT / 'tyres/output/reconstruction/r1-runtime-table-source-overlay-20261130.json'
TABLE_SHA = '5d67224e44ae3380a66e39876ebee5646e3d008f01aa671c243ec0ba548b3518'


def compare(capture: Path, source: Path = R1, table_path: Path = TABLE) -> dict:
    capture = Path(capture)
    before = json.loads((capture / 'before.json').read_text(encoding='utf-8'))
    validated = validate_directory(capture, before, before['target_tgm_sha256'])
    model = load_tgm(source).require_valid()
    table_doc = json.loads(Path(table_path).read_text(encoding='utf-8'))
    table = table_doc['table']
    packed = b''.join(struct.pack('<52f', *row) for row in table)
    if (model.sha256 != validated['target_tgm_sha256'] or
            table_doc['source_sha256'] != model.sha256 or
            table_doc['axis_order'] != 'GaugePressure -> CarcassTemperature -> RotationSquared' or
            len(table) != 60 or hashlib.sha256(packed).hexdigest() != TABLE_SHA or
            validated['volume_table_sha256'] != TABLE_SHA):
        raise ValueError('Pinned source TGM/table/native table provenance')
    start = json.loads((capture / 'start.json').read_text(encoding='utf-8'))
    constructor = start['constructor']
    gauge = struct.unpack('<d', bytes.fromhex(constructor['xmm0']))[0]
    temperature = struct.unpack('<d', bytes.fromhex(constructor['xmm1']))[0]
    axes = tuple(Axis(tuple(table_doc['axes'][key])) for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    # Initial stationary, unloaded tTool case: explicit scenario inputs. The
    # native constructor packet independently checks zero load below.
    rotation_squared, load_n = 0.0, 0.0
    coefficients = interpolate_coefficients(table, axes,
                                             (gauge, temperature, rotation_squared))
    volume = evaluate_cubic(coefficients, load_n)
    gas = initialize_gas(volume, gauge, temperature)
    gas_fields = (gas.volume_m3, gas.amount_mol, gas.temperature_k,
                  gas.absolute_pressure_pa)
    packet0_meta = json.loads((capture / '000.json').read_text(encoding='utf-8'))
    packet0 = (capture / '000.bin').read_bytes()
    packet16_meta = json.loads((capture / '016.json').read_text(encoding='utf-8'))
    packet16 = (capture / '016.bin').read_bytes()
    for meta, raw in ((packet0_meta, packet0), (packet16_meta, packet16)):
        if meta['sha256'] != hashlib.sha256(raw).hexdigest():
            raise ValueError('Constructor packet hash')
    if struct.unpack_from('<d', packet16, 0x12d8)[0] != 0.0:
        raise ValueError('Constructor normal load differs from stationary scenario')
    gas_native = tuple(struct.unpack_from('<d', packet16, off)[0]
                       for off in (0x12b0, 0x12b8, 0x12c0, 0x12c8))
    gas_exact = tuple(struct.pack('<d', a) == struct.pack('<d', b)
                      for a, b in zip(gas_fields, gas_native))
    ranges = {row['label']: row for row in packet0_meta['ranges']}
    initial = initial_thermal_grid(source_thermal_materials(model), temperature)
    exact = 0
    for cell in range(72):
        for material in range(9):
            row = initial[cell * 9 + material]
            expected = (*row['temperatures'], row['remaining_time_28'],
                        row['thickness_30'], row['reciprocal_38'],
                        *row['coefficients_40_58'])
            if material == 0:
                region, offset = ranges['left'], cell * 0x60
            elif material == 8:
                region, offset = ranges['right'], cell * 0x60
            else:
                region, offset = ranges['pool'], (cell * 7 + material - 1) * 0x108
            native = packet0[region['offset'] + offset:
                             region['offset'] + offset + 12 * 8]
            exact += sum(struct.pack('<d', value) == native[i * 8:(i + 1) * 8]
                         for i, value in enumerate(expected))
    return dict(capture=str(capture), source_sha256=model.sha256,
                declared_scenario=dict(gauge_pressure_pa=gauge,
                                       initial_temperature_k=temperature,
                                       rotation_squared=rotation_squared,
                                       contact_normal_load_n=load_n),
                source_volume_table_sha256=TABLE_SHA,
                source_volume_coefficients=coefficients,
                virgin_thermal_exact=exact, virgin_thermal_fields=648 * 12,
                gas_seed_exact=sum(gas_exact), gas_seed_fields=4,
                source_gas=gas_fields, native_gas=gas_native,
                boundary='TGM-derived prepared table and material fields plus explicit '
                         'constructor pressure/temperature and stationary unloaded state; '
                         'later sector timers, contact heat and wear remain dynamic')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--source', type=Path, default=R1)
    parser.add_argument('--table', type=Path, default=TABLE)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh report path')
    result = compare(args.capture, args.source, args.table)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps({key: result[key] for key in
                      ('virgin_thermal_exact', 'virgin_thermal_fields',
                       'gas_seed_exact', 'gas_seed_fields')}, indent=2))
