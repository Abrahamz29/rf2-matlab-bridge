"""Check nine source material +0x98 bulk-mass weights against linked R1."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.runtime_source_sector_weight import (  # noqa: E402
    source_sector_bulk_weights, source_sector_temperature_normalizer,
    source_sector_removed_materials)
from tyres.reconstruction.runtime_source_thermal import source_thermal_materials  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402

R1 = ROOT / 'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'


def compare(capture: Path) -> dict:
    manifest = json.loads((capture / 'manifest.json').read_text())
    model = load_tgm(R1).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned R1 TGM/capture mismatch')
    source = source_thermal_materials(model)
    weights = source_sector_bulk_weights(source)
    removed = source_sector_removed_materials(model, source)
    meta = json.loads((capture / 'thermal/028.json').read_text())
    raw = (capture / 'thermal/028.bin').read_bytes()
    if (meta['phase'], meta['step'], meta['edge']) != (
            'runtime_sector', 2, 'enter') or hashlib.sha256(raw).hexdigest() != meta['sha256']:
        raise ValueError('Linked native static material packet identity/hash')
    row = next(item for item in meta['ranges'] if item['label'] == 'materials')
    native = tuple(struct.unpack_from('<d', raw,
                   row['offset'] + i * 0x1cf8 + 0x98)[0] for i in range(9))
    exact = tuple(struct.pack('<d', a) == struct.pack('<d', b)
                  for a, b in zip(weights, native))
    removed_native = tuple({key: struct.unpack_from('<d', raw,
        row['offset'] + i * 0x1cf8 + int(key, 16))[0]
        for key in ('68', 'a0', 'a8', 'b0')} for i in range(9))
    removed_exact = sum(struct.pack('<d', removed[i][key]) ==
                        struct.pack('<d', removed_native[i][key])
                        for i in range(9) for key in ('68', 'a0', 'a8', 'b0'))
    native_normalizer = struct.unpack_from('<d', raw, 0x3f0)[0]
    source_normalizer = source_sector_temperature_normalizer(weights)
    return {'capture': str(capture), 'source_sha256': model.sha256,
            'native_packet_sha256': meta['sha256'],
            'source_weights_kg_per_cell': weights,
            'native_weights_kg_per_cell': native,
            'exact_fields': sum(exact), 'total_fields': 9,
            'source_removed_mass_constants': removed,
            'native_removed_mass_constants': removed_native,
            'removed_mass_constants_exact': removed_exact,
            'removed_mass_constants_total': 36,
            'max_absolute_error': max(abs(a - b) for a, b in zip(weights, native)),
            'source_temperature_normalizer': source_normalizer,
            'native_temperature_normalizer': native_normalizer,
            'normalizer_bitwise': (struct.pack('<d', source_normalizer) ==
                                   struct.pack('<d', native_normalizer)),
            'scope': 'Nine static bulk-mass thermal weights, 36 removed-material constants and one normalizer from TGM descriptors; no dynamic heat/wear state inferred.'}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    report = compare(args.capture)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: report[key] for key in ('exact_fields', 'total_fields',
                                                 'removed_mass_constants_exact',
                                                 'removed_mass_constants_total',
                                                 'normalizer_bitwise',
                                                 'max_absolute_error')}))


if __name__ == '__main__':
    main()
