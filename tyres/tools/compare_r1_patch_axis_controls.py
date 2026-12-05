"""Verify TGM PatchV1 axis controls against both retained native setups."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from analyze_r1_linked_wear_motion import load
from tgm_container_schema import inspect
from tyres.reconstruction.runtime_patch_axis_controls import patch_axis_controls


def compare(tgm: Path, captures: tuple[Path, ...]) -> dict:
    source = patch_axis_controls(inspect(tgm)['patch_cases'])
    rows = []
    for folder in captures:
        manifest = json.loads((folder / 'manifest.json').read_text())
        native = load(folder, 1, 'runtime_enter', manifest['runtime'],
                      manifest['thread'])[1]['runtime_header']
        fields = {}
        for key, value in source.items():
            offset = int(key, 16)
            observed = struct.unpack_from('<d', native, offset)[0]
            fields['0x' + key] = dict(source=value, native=observed,
                bitwise_exact=struct.pack('<d', value) ==
                              native[offset:offset + 8])
        rows.append(dict(capture=str(folder), fields=fields,
                         exact=sum(x['bitwise_exact'] for x in fields.values()),
                         total=len(fields)))
    return dict(tgm=str(tgm), captures=rows,
                source_offsets=sorted('0x' + x for x in source))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tgm', type=Path)
    p.add_argument('captures', nargs='+', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.tgm, tuple(a.captures))
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps([(x['capture'], x['exact'], x['total'])
                      for x in result['captures']]))
