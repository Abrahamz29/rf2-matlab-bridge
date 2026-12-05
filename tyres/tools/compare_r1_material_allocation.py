"""Compare source-composed complete nine-material allocation with native."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.runtime_r1_material_allocation import build_material_allocation
from tyres.reconstruction.tgm_input import load_tgm


def compare(capture: Path) -> dict:
    capture = Path(capture)
    manifest = json.loads((capture / 'manifest.json').read_text())
    tgm = Path(json.loads((capture / 'before.json').read_text())['target_tgm'])
    model = load_tgm(tgm).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source R1 TGM mismatch')
    source = build_material_allocation(model, tgm)
    meta = json.loads((capture / 'force/989870_enter-ranges.json').read_text())
    raw = (capture / 'force/989870_enter.bin').read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta['sha256']:
        raise ValueError('Native material oracle digest mismatch')
    row, = (r for r in meta['ranges'] if r['label'] == 'nine materials')
    native = raw[row['offset']:row['offset'] + row['size']]
    if len(source) != len(native):
        raise ValueError('Material allocation length mismatch')
    selected = range(len(source))
    first = next((i for i in selected if source[i] != native[i]), None)
    return dict(capture=str(capture), tgm_sha256=model.sha256,
                source_bytes=len(source), native_bytes=len(native),
                selected_bytes=len(selected),
                selected_exact_bytes=sum(source[i] == native[i] for i in selected),
                first_difference=first,
                source_sha256=hashlib.sha256(source).hexdigest(),
                native_sha256=hashlib.sha256(native).hexdigest(),
                sidewall_patch_tail_origin='source TGM D integrated over '
                    'both outside arc regions; non-null pointer branch')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
                      ('selected_exact_bytes', 'selected_bytes', 'first_difference')}))
