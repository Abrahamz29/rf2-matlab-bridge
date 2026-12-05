"""Assemble a Sport225 Lookup record after seventy real source Patch tests.

The one-point validation grid may produce native IEEE NaNs in header9..11.
A complete diagnostic record is therefore distinct from a finite production
lookup. Partial inputs never produce binary records or fabricated headers.
No native snapshot is read by this assembler.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from build_sport225_source_lookup_precursor import CASE0, MATRIX
from build_sport225_source_patch_volume import build as build_volume, PRECURSOR, TGM
from capture_source_sport_case2_entry import sha
from tyres.reconstruction.qsa_volume import VolumeCase
from tyres.reconstruction.tgm_input import load_tgm

GRID = ROOT / 'tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le'
GAPS = (9, 10, 11)


def _precursor(path: Path, *, model, grid: Path) -> tuple[dict, dict[int, float]]:
    report = json.loads(path.read_text())
    if (report.get('kind') != 'sport225_lookup_v2_source_precursor' or
            report.get('complete_record') is not False or
            report.get('available_word_count') != 217 or
            report.get('total_record_words') != 220 or
            report.get('missing_indices') != list(GAPS) or
            report.get('tgm_sha256') != model.sha256):
        raise ValueError('Pinned source Lookup precursor required')
    rows = report['words']
    if ([row['index'] for row in rows] !=
            [i for i in range(220) if i not in GAPS] or
            any(not math.isfinite(row['value']) for row in rows)):
        raise ValueError('Source precursor index/value inventory differs')
    bindings = {
        'source_case0_report_sha256': CASE0,
        'source_case0_checkpoint_manifest_sha256': CASE0.with_suffix('.checkpoint') / 'manifest.json',
        'source_matrix_report_sha256': MATRIX,
        'source_matrix_builder_sha256': ROOT / 'tyres/tools/build_sport225_source_structural_matrix.py',
        'source_profile_builder_sha256': ROOT / 'tyres/reconstruction/qsa_lookup_profile_direction.py',
        'source_header_observer_sha256': ROOT / 'tyres/reconstruction/qsa_observers.py',
    }
    if any(report.get(key) != sha(value) for key, value in bindings.items()):
        raise ValueError('Source precursor structural lineage/source digest differs')
    values = {row['index']: float(row['value']) for row in rows}
    profile = struct.pack('<196d', *(values[i] for i in range(24, 220)))
    if profile != grid.read_bytes():
        raise ValueError('Patch structural grid is not the precursor profile')
    return report, values


def _word(index: int, value: float, origin: str) -> dict:
    bits = struct.unpack('<Q', struct.pack('<d', value))[0]
    return dict(index=index, value=value if math.isfinite(value) else None,
                classification='finite' if math.isfinite(value) else
                    'nan' if math.isnan(value) else 'infinity',
                binary64_bits=f'0x{bits:016x}', origin=origin)


def build(patch_input: Path, *, precursor_path: Path = PRECURSOR,
          tgm_path: Path = TGM, grid_path: Path = GRID) -> tuple[dict, bytes | None]:
    model = load_tgm(tgm_path).require_valid()
    if len(model.nodes) != 49 or any(len(model.axes[key]) != 1 for key in
            ('GaugePressure', 'CarcassTemperature', 'RotationSquared')):
        raise ValueError('This assembler is scoped to one-point Sport225')
    precursor, values = _precursor(precursor_path, model=model, grid=grid_path)
    volume = build_volume(patch_input, tgm_path=tgm_path,
                          precursor_path=precursor_path)
    if (volume['structural_grid_sha256'] is not None and
            volume['structural_grid_sha256'] != sha(grid_path)):
        raise ValueError('Patch samples and Lookup precursor use different profiles')
    origins = {row['index']: row['origin'] for row in precursor['words']}
    result = dict(schema=2, kind='sport225_lookup_v2_source_record',
                  complete_record=False, finite_record=False,
                  suitable_for_runtime=False, total_record_words=220,
                  available_word_count=217, missing_indices=list(GAPS),
                  source_only_ancestry=False,
                  initial_control_ancestry=precursor['initial_control_ancestry'],
                  source_scope='source-integrated structure and Patch states with retained native-seeded ancestry',
                  tgm_sha256=model.sha256,
                  structural_grid_sha256=sha(grid_path),
                  source_precursor_sha256=sha(precursor_path),
                  patch_input_sha256=sha(patch_input),
                  assembler_sha256=sha(Path(__file__)),
                  patch_volume=volume,
                  limitation='Singleton-axis diagnostic data; no finite production-grid validation')
    payload = None
    fits = volume['completed_case_fits']
    if set(fits) == {str(case) for case in range(7)}:
        # Import only at the completed producer boundary. The original strict
        # helper and its hashes stay unchanged for running Patch checkpoints.
        from tyres.reconstruction.qsa_volume_ieee_v2 import lookup_volume_coefficients_ieee
        query = tuple(model.axes[key][0] for key in
                      ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
        cases = tuple(VolumeCase(*query, tuple(fits[str(case)]['coefficients']))
                      for case in range(7))
        blend = lookup_volume_coefficients_ieee(cases, query, values[8])
        for index, value in zip(GAPS, blend['header8_11'][1:]):
            values[index] = value
            origins[index] = 'source_patch_volume_ieee_blend'
        if set(values) != set(range(220)):
            raise ValueError('Completed Lookup index inventory differs')
        payload = struct.pack('<220d', *(values[i] for i in range(220)))
        finite = all(map(math.isfinite, values.values()))
        result.update(complete_record=True, finite_record=finite,
                      available_word_count=220, missing_indices=[],
                      record_sha256=hashlib.sha256(payload).hexdigest(),
                      record_bytes=len(payload),
                      volume_blend_classification='finite' if finite else 'nonfinite_singleton_axis',
                      nonfinite_indices=[i for i in range(220) if not math.isfinite(values[i])])
        # JSON keeps nonfinite words as null + exact binary64 bit strings.
    result['words'] = [_word(i, values[i], origins[i]) for i in sorted(values)]
    loaded = {path.relative_to(ROOT).as_posix(): sha(path)
              for module in tuple(sys.modules.values())
              if (value := getattr(module, '__file__', None)) and
              (path := Path(value).resolve()).suffix == '.py' and
              path.is_relative_to(ROOT)}
    result['loaded_local_source_sha256'] = dict(sorted(loaded.items()))
    return result, payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--patch-input', type=Path, required=True)
    parser.add_argument('--precursor', type=Path, default=PRECURSOR)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--grid', type=Path, default=GRID)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh diagnostic output folder')
    report, payload = build(args.patch_input, precursor_path=args.precursor,
                            tgm_path=args.tgm, grid_path=args.grid)
    args.out.mkdir(parents=True)
    if payload is not None:
        (args.out / 'lookup-record220.f64le').write_bytes(payload)
    (args.out / 'report.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: report[key] for key in
                      ('complete_record', 'finite_record', 'available_word_count', 'missing_indices')}))


if __name__ == '__main__':
    main()
