"""Substitute the R1 source molar-mass factor and Cp into one native gas call."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor
from tyres.reconstruction.tgm_input import load_tgm
from replay_native_linked_gas_coupling import compare as replay


def compare(source: Path, capture: Path) -> dict:
    source, capture = Path(source), Path(capture)
    model = load_tgm(source)
    manifest = json.loads((capture / 'manifest.json').read_text(encoding='utf-8'))
    if model.sha256 != manifest['tgm_sha256']:
        raise ValueError('TGM/capture SHA-256 mismatch')
    prepared = source_gas_factor(model)
    native = manifest['replay_inputs']['decoded']['gas_enter']['gas_factor']
    same = struct.pack('<d', prepared['factor_1268']) == struct.pack('<d', native)
    if not same:
        raise ValueError('Source gas factor differs from captured runtime field')
    cp = source_gas_cp_records(model)
    native_gas = manifest['replay_inputs']['decoded']['gas_enter']
    if len(cp['axis']) != len(native_gas['cp_axis']) or len(cp['values']) != len(native_gas['cp_values']):
        raise ValueError('Source/native Cp dimensions differ')
    for (temperature, inverse), (target_temperature, target_inverse), value, target_value in zip(
            cp['axis'], native_gas['cp_axis'], cp['values'], native_gas['cp_values']):
        if any(struct.pack('<d', a) != struct.pack('<d', b) for a, b in
               ((temperature, target_temperature), (inverse, target_inverse), (value, target_value))):
            raise ValueError('Source Cp differs from captured prepared Cp')
    result = replay(capture, source_cp=cp, source_gas_factor=prepared['factor_1268'])
    if result['gas']['exact_fields'] != 3:
        raise ValueError('Source Cp/factor replay differs from native gas output')
    return {'tgm_sha256': model.sha256, 'capture_source_sha256': result['source_sha256'],
            'molar_mass': prepared['molar_mass'], 'origin': prepared['origin'],
            'source_line': prepared['source_line'], 'source_factor_1268': prepared['factor_1268'],
            'native_factor_1268': native, 'factor_bitwise_exact': same,
            'source_cp_exact_scalars': 3 * len(cp['axis']),
            'gas_exact_fields': result['gas']['exact_fields'],
            'gas_errors': result['gas']['errors'],
            'limitations': ['Source Cp and gas factor only; extrapolation policy, volume lookup and incoming gas state remain captured',
                            'One same-invocation gas call, not independent multistep heat/pressure/wear evolution']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh output report')
    report = compare(args.source, args.capture)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('origin', 'molar_mass',
          'factor_bitwise_exact', 'source_cp_exact_scalars', 'gas_exact_fields', 'gas_errors')}))
