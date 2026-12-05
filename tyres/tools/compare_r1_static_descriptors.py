"""Audit flat-ground consumed fields and retained-PE default RGBA."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.runtime_r1_static_descriptors import (
    CONSUMED_FLOAT_OFFSETS, SURFACE_OFFSET, FlatGroundDescriptor,
    consumed_terrain_bytes, default_rgba_from_runtime_initializer)


def compare(captures: list[Path]) -> dict:
    expected = consumed_terrain_bytes(FlatGroundDescriptor())
    expected_rgba = default_rgba_from_runtime_initializer()
    used = {byte for start in (*CONSUMED_FLOAT_OFFSETS, SURFACE_OFFSET)
            for byte in range(start, start + 4)}
    rows = []
    for folder in captures:
        folder = Path(folder)
        meta = json.loads((folder / 'motion/01/force_enter-ranges.json').read_text())
        raw = (folder / 'motion/01/force_enter.bin').read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta['sha256']:
            raise ValueError('Force-entry packet identity changed')
        ranges = {row['label']: row for row in meta['ranges']}
        values = {key: raw[ranges[key]['offset']:ranges[key]['offset'] +
                           ranges[key]['size']]
                  for key in ('terrain_material_0', 'terrain_material_1',
                              'default_rgba')}
        terrain = values['terrain_material_0']
        rows.append(dict(capture=str(folder),
                         terrain_consumed_bytes_exact=sum(terrain[i] == expected[i]
                                                          for i in used),
                         terrain_consumed_bytes_total=len(used),
                         first_other_diffs=[hex(i) for i in range(0x5c)
                                            if i not in used and
                                            terrain[i] != expected[i]][:24],
                         default_rgba_exact=values['default_rgba'] == expected_rgba,
                         default_rgba_hex=values['default_rgba'].hex(),
                         second_descriptor_used=False))
    return dict(declared_ground=FlatGroundDescriptor().__dict__,
                runtime_initializer_rgba_hex=expected_rgba.hex(), rows=rows,
                boundary='Only scene material ID zero is used by both flat '
                         'triangles. Six float32 terrain scalars and signed '
                         'surface selector are consumed. Other bytes in the '
                         '0x5c reader extent and descriptor 1 are not asserted '
                         'physical or source produced.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('captures', nargs='+', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.captures)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps([(r['terrain_consumed_bytes_exact'],
                       r['terrain_consumed_bytes_total'],r['default_rgba_exact'])
                      for r in result['rows']]))
