"""Compare source TGM D-derived seven material tables to native setup."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.runtime_r1_patch_material_tables import material_tables
from tyres.reconstruction.tgm_input import load_tgm


def compare(capture: Path) -> dict:
    capture = Path(capture)
    manifest = json.loads((capture / 'manifest.json').read_text())
    before = json.loads((capture / 'before.json').read_text())
    tgm = Path(before['target_tgm'])
    model = load_tgm(tgm).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned R1 TGM identity mismatch')
    source = material_tables(model, tgm)
    meta = json.loads((capture / 'force/989870_enter-ranges.json').read_text())
    raw = (capture / 'force/989870_enter.bin').read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta['sha256']:
        raise ValueError('Force-entry native packet digest mismatch')
    row, = (r for r in meta['ranges'] if r['label'] == 'nine materials')
    native = raw[row['offset']:row['offset'] + row['size']]
    if len(native) != 9 * 0x1cf8:
        raise ValueError('Nine native material records required')
    rows = []
    for index, values in enumerate(source, 1):
        expected = struct.pack('<1716f', *values)
        actual = native[index * 0x1cf8 + 0x228:
                        index * 0x1cf8 + 0x228 + len(expected)]
        exact = sum(a == b for a, b in zip(expected, actual))
        first = next((i for i,(a,b) in enumerate(zip(expected,actual))
                      if a != b), None)
        rows.append(dict(material=index, bytes_exact=exact,
                         bytes_total=len(expected), first_byte_difference=first,
                         first_source=values[:11],
                         first_native=struct.unpack_from('<11f', actual)))
    return dict(capture=str(capture), tgm_sha256=model.sha256, rows=rows,
                bytes_exact=sum(r['bytes_exact'] for r in rows),
                bytes_total=sum(r['bytes_total'] for r in rows))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps([(r['material'], r['bytes_exact'],r['bytes_total'])
                      for r in result['rows']]))
