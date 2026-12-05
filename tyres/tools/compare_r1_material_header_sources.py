"""Inventory source-derived 0x228-byte material prefixes against native R1."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.runtime_r1_material_headers import material_header_fields
from tyres.reconstruction.tgm_input import load_tgm


def compare(capture: Path) -> dict:
    capture = Path(capture)
    manifest = json.loads((capture / 'manifest.json').read_text())
    tgm = Path(json.loads((capture / 'before.json').read_text())['target_tgm'])
    model = load_tgm(tgm).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source R1 TGM mismatch')
    source = material_header_fields(model)
    meta = json.loads((capture / 'force/989870_enter-ranges.json').read_text())
    raw = (capture / 'force/989870_enter.bin').read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta['sha256']:
        raise ValueError('Native material oracle digest mismatch')
    row, = (r for r in meta['ranges'] if r['label'] == 'nine materials')
    material = raw[row['offset']:row['offset'] + row['size']]
    if len(material) != 9 * 0x1cf8:
        raise ValueError('Nine 0x1cf8-byte materials required')
    results = []
    for index, fields in enumerate(source):
        native = material[index * 0x1cf8:(index + 1) * 0x1cf8]
        observed = []
        for offset, value in sorted(fields.items()):
            expected = struct.pack('<d', value)
            actual = native[offset:offset + 8]
            observed.append(dict(offset=hex(offset), exact=expected == actual,
                                 source=value,
                                 native=struct.unpack('<d', actual)[0]))
        unknown = [dict(offset=hex(offset), bytes=native[offset:offset + 8].hex(),
                        value=struct.unpack_from('<d', native, offset)[0])
                   for offset in range(0, 0x228, 8) if offset not in fields]
        results.append(dict(material=index, produced_fields=len(observed),
                            exact_fields=sum(x['exact'] for x in observed),
                            mismatches=[x for x in observed if not x['exact']],
                            remaining_slots=unknown))
    return dict(capture=str(capture), tgm_sha256=model.sha256,
                produced_fields=sum(r['produced_fields'] for r in results),
                exact_fields=sum(r['exact_fields'] for r in results),
                results=results,
                boundary='Only listed fields are claimed source-produced; '
                         'remaining slots may include runtime outputs, '
                         'administrative pointers, padding and unclassified inputs.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(exact=result['exact_fields'],
                          produced=result['produced_fields'],
                          remaining=[len(r['remaining_slots']) for r in result['results']])))
