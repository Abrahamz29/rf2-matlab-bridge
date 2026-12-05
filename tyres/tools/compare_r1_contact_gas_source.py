"""Replay the gas phase after R1's first active thermal sector."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from capture_r1_contact_thermal_trajectory import validate_directory
from tyres.reconstruction.gas_state import GasState
from tyres.reconstruction.lookup_runtime import Axis, interpolate_coefficients
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp, update_gas_pressure
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor
from tyres.reconstruction.tgm_input import load_tgm

R1 = ROOT / 'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
SOURCE_TABLE = ROOT / 'tyres/output/reconstruction/r1-runtime-table-source-overlay-20261130.json'
TABLE_SHA = '5d67224e44ae3380a66e39876ebee5646e3d008f01aa671c243ec0ba548b3518'
AXIS_NAMES = ('GaugePressure', 'CarcassTemperature', 'RotationSquared')


def compare(folder: Path, source: Path = R1, source_table: Path = SOURCE_TABLE,
            *, incoming_gas_temperature_k: float | None = None) -> dict:
    """Replay gas with an optional temperature produced by the source sector.

    Captured pressure, amount, volume and motion are still explicit boundary
    inputs. The supplied temperature replaces the native sector result.
    """
    folder, source, source_table = map(Path, (folder, source, source_table))
    before = json.loads((folder / 'before.json').read_text(encoding='utf-8'))
    manifest = validate_directory(folder, before, before['target_tgm_sha256'])
    model = load_tgm(source).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source/capture TGM mismatch')
    if (manifest['runtime_steps'], manifest['first_active_sector_step']) != (2, 2):
        raise ValueError('Expected two-step active-sector fixture')

    def packet(index: int):
        meta = json.loads((folder / f'{index:03d}.json').read_text(encoding='utf-8'))
        raw = (folder / f'{index:03d}.bin').read_bytes()
        return meta, raw, {row['label']: row for row in meta['ranges']}

    initial, entry, native = packet(25), packet(32), packet(33)
    gas_meta, raw, ranges = entry
    if (gas_meta['phase'], gas_meta['edge'], gas_meta['step']) != ('runtime_gas', 'enter', 2):
        raise ValueError('Target gas phase')
    if incoming_gas_temperature_k is not None:
        if (not math.isfinite(incoming_gas_temperature_k) or
                incoming_gas_temperature_k <= 0.0):
            raise ValueError('Positive finite incoming gas temperature required')
        replacement = bytearray(raw)
        struct.pack_into('<d', replacement, 0x12c0, incoming_gas_temperature_k)
        raw = bytes(replacement)
    double = lambda offset: struct.unpack_from('<d', raw, offset)[0]
    source_cp = source_gas_cp_records(model)
    axis_raw = raw[ranges['cp_axis']['offset']:ranges['cp_axis']['offset'] + ranges['cp_axis']['size']]
    value_raw = raw[ranges['cp_values']['offset']:ranges['cp_values']['offset'] + ranges['cp_values']['size']]
    if (axis_raw != b''.join(struct.pack('<2d', *row) for row in source_cp['axis']) or
            value_raw != struct.pack('<' + str(len(source_cp['values'])) + 'd',
                                     *source_cp['values'])):
        raise ValueError('TGM Cp differs from same-step captured vectors')
    cp = PreparedGasCp(source_cp['axis'], source_cp['values'],
                       struct.unpack_from('<4f', raw, 0x1288))
    factor = source_gas_factor(model)['factor_1268']
    if struct.pack('<d', factor) != raw[0x1268:0x1270]:
        raise ValueError('TGM gas factor differs from same-step native field')

    table_range = ranges['volume_table']
    native_table = raw[table_range['offset']:table_range['offset'] + table_range['size']]
    source_doc = json.loads(source_table.read_text(encoding='utf-8'))
    if source_doc['source_sha256'] != model.sha256:
        raise ValueError('Source prepared table TGM identity')
    source_rows = source_doc['table']
    source_table_bytes = b''.join(struct.pack('<52f', *row) for row in source_rows)
    if (len(source_rows) != 60 or source_table_bytes != native_table or
            hashlib.sha256(native_table).hexdigest() != TABLE_SHA):
        raise ValueError('Source/native current prepared table mismatch')
    axes = []
    for name, label, descriptor in zip(AXIS_NAMES,
                                       ('volume_pressure_axis',
                                        'volume_temperature_axis',
                                        'volume_rotation_axis'),
                                       (0x1130, 0x1158, 0x1180)):
        r = ranges[label]
        words = struct.unpack_from('<' + str(r['size'] // 8) + 'd', raw, r['offset'])
        records = tuple(zip(words[::2], words[1::2]))
        if (tuple(source_doc['axes'][name]) != tuple(row[0] for row in records) or
                any(a[1] != 1.0 / (b[0] - a[0]) for a, b in zip(records, records[1:]))):
            raise ValueError('TGM/native prepared axis mismatch')
        axes.append(Axis(tuple(row[0] for row in records),
                         *struct.unpack_from('<4f', raw, descriptor + 24)))
    old_omega = struct.unpack_from('<3d', initial[1], 0xef0)
    old_squared = (old_omega[0] * old_omega[0] + old_omega[1] * old_omega[1]) + old_omega[2] * old_omega[2]
    old_state = GasState(*(double(offset) for offset in
                           (0x12b0, 0x12b8, 0x12c0, 0x12c8)))
    queries = []

    def coefficients(p, t, w):
        queries.append((p, t, w))
        return interpolate_coefficients(source_rows, axes, (p, t, w))

    result = update_gas_pressure(
        old_state, thermal_enabled=bool(raw[0x13d0]), cp=cp,
        gas_factor_1268=factor, carcass_temperature=double(0x12d0),
        rotation_squared=old_squared, contact_normal_load=double(0x12d8),
        volume_coefficients=coefficients)
    predicted = (result.state.volume_m3, result.state.amount_mol,
                 result.state.temperature_k, result.state.absolute_pressure_pa)
    native_fields = (0x12b0, 0x12b8, 0x12c0, 0x12c8)
    comparisons = [{'field': field, 'predicted': value,
                    'native': struct.unpack_from('<d', native[1], offset)[0],
                    'bitwise_equal': struct.pack('<d', value) == native[1][offset:offset+8]}
                   for field, value, offset in zip(('volume_m3', 'amount_mol',
                                                    'temperature_k', 'absolute_pressure_pa'),
                                                   predicted, native_fields)]
    return {'capture': str(folder), 'source_sha256': manifest['source_sha256'],
            'target_tgm_sha256': model.sha256,
            'native_source_table_sha256': TABLE_SHA,
            'source_cp_scalars_exact': len(source_cp['axis']) * 3,
            'source_factor_exact': True, 'old_rotation_squared': old_squared,
            'caller_supplied_gas_temperature': incoming_gas_temperature_k is not None,
            'incoming_state': old_state.__dict__,
            'incoming_contact_load_n': double(0x12d8),
            'volume_queries': len(queries), 'fields': comparisons,
            'exact_fields': sum(row['bitwise_equal'] for row in comparisons),
            'scope': 'one same-process gas phase after active sector, with source TGM Cp/factor and source LookupV2-converted table; previous motion/contact remain captured'}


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
    print(json.dumps({key: report[key] for key in ('volume_queries',
                                               'exact_fields', 'fields')}, indent=2))
