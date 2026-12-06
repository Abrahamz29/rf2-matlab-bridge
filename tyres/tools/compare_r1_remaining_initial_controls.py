"""Audit five R1 constructor controls from TGM fields and native defaults."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from tgm_container_schema import inspect


def scalar(text: str, key: str, *, default: float | None = None) -> float:
    values = re.findall(r'(?m)^' + re.escape(key) + r'\s*=\s*([^\r\n]+)', text)
    if not values:
        if default is None:
            raise ValueError(f'Missing required {key}')
        return default
    if len(values) != 1:
        raise ValueError(f'Duplicate {key}')
    return float(values[0].strip())


def dry_terrain(text: str):
    values = re.findall(r'(?m)^DryTerrainEffect\s*=\s*\(([^)]*)\)', text)
    if not values:
        return (0.0, 1.0, 1.0), 'FUN_1400b2580 defaults +0x7e0/7e8/7f0'
    if len(values) != 1:
        raise ValueError('Duplicate DryTerrainEffect')
    fields = tuple(float(part.strip()) for part in values[0].split(','))
    if len(fields) != 3:
        raise ValueError('DryTerrainEffect requires three scalars')
    return fields, 'Realtime DryTerrainEffect'


def controls(tgm: Path, *, patch_cases=None) -> dict:
    text = tgm.read_text(encoding='latin-1')
    # The R1 text has no assignments for InclinationExtrapolation or
    # DryTerrainEffect. 0b2580 establishes their exact constructor defaults.
    dry, dry_origin = dry_terrain(text)
    inclination = scalar(text, 'InclinationExtrapolation', default=1.0)
    deflection_step = scalar(text, 'DeflectionStepSize')
    if patch_cases is None:
        patch_cases = inspect(tgm)['patch_cases']
    mid, = (case for case in patch_cases if case['name'] == 'MID')
    angular_step = mid['r_f64'][1]
    if deflection_step <= 0 or angular_step <= 0:
        raise ValueError('Positive PatchV1 depth/angular step required')
    return {
        '9a8': dict(value=dry[1], source=dry_origin,
                    meaning='dry terrain kinetic factor, dimensionless'),
        '9b0': dict(value=dry[2], source=dry_origin,
                    meaning='dry terrain sliding-energy multiplier, dimensionless'),
        '11c0': dict(value=inclination + 1.0,
                     source='InclinationExtrapolation or 0b2580 default 1',
                     meaning='upper angular interpolation fraction'),
        '11c8': dict(value=1.0 / deflection_step,
                     source='PatchV1 DeflectionStepSize',
                     meaning='inverse depth step, 1/m'),
        '11d0': dict(value=1.0 / angular_step,
                     source='PatchV1 MID R[1]',
                     meaning='inverse angular/arc query step'),
    }


def compare(captures: list[Path]) -> dict:
    rows = []
    tgm_sha = None
    for folder in captures:
        folder = Path(folder)
        manifest = json.loads((folder / 'manifest.json').read_text())
        before = json.loads((folder / 'before.json').read_text())
        tgm = Path(before['target_tgm'])
        model = inspect(tgm)
        if tgm_sha is None:
            tgm_sha = manifest['target_tgm_sha256']
        if manifest['target_tgm_sha256'] != tgm_sha:
            raise ValueError('Expected one pinned R1 TGM across captures')
        source = controls(tgm)
        header = load(folder, 1, 'runtime_enter', manifest['runtime'],
                      manifest['thread'])[1]['runtime_header']
        fields = {}
        for key, entry in source.items():
            offset = int(key, 16)
            native = struct.unpack_from('<d', header, offset)[0]
            fields[key] = {**entry, 'native': native,
                           'bitwise_exact': struct.pack('<d', entry['value']) ==
                                            header[offset:offset + 8]}
        rows.append(dict(capture=str(folder), fields=fields,
                         exact=sum(x['bitwise_exact'] for x in fields.values())))
    return dict(tgm_sha256=tgm_sha, rows=rows,
                total_exact=sum(r['exact'] for r in rows),
                total_fields=5 * len(rows),
                limitation='Source values are independently computed here; '
                           'the prospective engine still uses its frozen '
                           'initial reader adapter for these five lanes.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('captures', nargs='+', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.captures)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(exact=result['total_exact'],
                          fields=result['total_fields'])))
