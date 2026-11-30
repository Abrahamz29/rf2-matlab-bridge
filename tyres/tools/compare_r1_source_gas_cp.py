"""Check TGM-produced Cp samples and replay the same native gas invocation.

This substitutes the source Cp axis/values only. The gas factor, extrapolation
policy, volume lookup and incoming gas state still come from the captured run.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.tgm_input import load_tgm
from replay_native_linked_gas_coupling import compare as replay


def _same_bits(a, b):
    return struct.pack('<d', a) == struct.pack('<d', b)


def compare(source: Path, capture: Path):
    source, capture = Path(source), Path(capture)
    model = load_tgm(source)
    manifest = json.loads((capture / 'manifest.json').read_text(encoding='utf-8'))
    if model.sha256 != manifest['tgm_sha256']:
        raise ValueError('TGM/capture SHA-256 mismatch')
    prepared = source_gas_cp_records(model)
    native = manifest['replay_inputs']['decoded']['gas_enter']
    if len(prepared['axis']) != len(native['cp_axis']) or len(prepared['values']) != len(native['cp_values']):
        raise ValueError('TGM/native Cp sample count mismatch')
    rows = []
    for i, ((temperature, inverse), (native_temperature, native_inverse), value, native_value) in enumerate(
            zip(prepared['axis'], native['cp_axis'], prepared['values'], native['cp_values'])):
        rows.append(dict(index=i, source_line=prepared['source_lines'][i],
                         temperature_exact=_same_bits(temperature, native_temperature),
                         inverse_exact=_same_bits(inverse, native_inverse),
                         cp_exact=_same_bits(value, native_value)))
    if any(not all(row[key] for key in ('temperature_exact', 'inverse_exact', 'cp_exact')) for row in rows):
        raise ValueError('TGM-produced Cp differs from captured prepared Cp')
    result = replay(capture, source_cp=prepared)
    return dict(tgm_sha256=model.sha256, capture_source_sha256=result['source_sha256'],
                capture_directory=str(capture), samples=len(rows), exact_scalars=3 * len(rows),
                rows=rows, gas=result['gas'],
                limitations=['Cp axis and values are TGM-produced; extrapolation policy, gas factor, volume lookup and entry state remain captured',
                             'One same-invocation gas update, not an independent multistep heat/pressure/wear trajectory'])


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
    print(json.dumps(dict(samples=report['samples'], exact_scalars=report['exact_scalars'],
                          gas_exact_fields=report['gas']['exact_fields'],
                          gas_errors=report['gas']['errors'])))
