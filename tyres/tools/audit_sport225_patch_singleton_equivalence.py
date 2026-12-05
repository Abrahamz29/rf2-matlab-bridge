"""Compare all prepared QSA inputs for singleton-axis Patch Cases1..6.

No contact solver is run. Identical base controls are supplied to each case
at a given test. Native-seeded ancestry of the selected base is retained.
"""
from __future__ import annotations

import argparse
from dataclasses import fields, is_dataclass
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.solve_patch_contact_bounded import _records, sha


def _digest(value) -> str:
    """Digest nested prepared data with binary64 float identity."""
    h = hashlib.sha256()

    def walk(v):
        if is_dataclass(v):
            h.update(b'D' + type(v).__name__.encode() + b':')
            for f in fields(v):
                h.update(f.name.encode() + b'=')
                walk(getattr(v, f.name))
        elif isinstance(v, dict):
            h.update(b'M' + str(len(v)).encode() + b':')
            for key in sorted(v):
                walk(key)
                walk(v[key])
        elif isinstance(v, (tuple, list)):
            h.update((b'T' if isinstance(v, tuple) else b'L') +
                     str(len(v)).encode() + b':')
            for item in v:
                walk(item)
        elif type(v) is float:
            h.update(b'F' + struct.pack('<d', v))
        elif type(v) is bool:
            h.update(b'B1' if v else b'B0')
        elif type(v) is int:
            h.update(b'I' + str(v).encode() + b';')
        elif type(v) is str:
            raw = v.encode()
            h.update(b'S' + str(len(raw)).encode() + b':' + raw)
        elif v is None:
            h.update(b'N')
        else:
            raise TypeError(f'Unsupported prepared value: {type(v).__name__}')

    walk(value)
    return h.hexdigest()


def _sections(value):
    return {f.name: _digest(getattr(value, f.name)) for f in fields(value)}


def audit(*, tgm: Path, grid: Path, bases: dict[int, Path]) -> dict:
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    if any(len(axis) != 1 for axis in axes):
        raise ValueError('Singleton axes required')
    records, kind = _records(grid, counts=(1, 1, 1),
                             nodes=len(geometry_from_tgm(model)))
    if kind not in ('outer_profiles_only', 'full_lookup_records'):
        raise ValueError('Admitted source structural grid required')
    comparison = {}
    for test in (0, 9):
        raw = json.loads(bases[test].read_text())
        base = raw.get('controls', raw)
        prepared_rows = {}
        for case in range(1, 7):
            prepared, settings, sweep = prepare_patch_source_test(
                model, base, structural_records=records,
                case=case, test=test, normal=(0., 1., 0.))
            prepared_rows[case] = {
                'settings': {key: _digest(value) for key, value in settings.items()},
                'sweep': {key: _digest(value) for key, value in sweep.items()},
                'state': _sections(prepared.state),
                'assembly_inputs': {key: _digest(value) for key, value in
                                    prepared.assembly_inputs.items()},
                'gas': _sections(prepared.gas),
                'bulk_pairs': _digest(prepared.bulk_pairs),
                'source_transition': _digest(prepared.source_transition),
                'transition_is_override': _digest(prepared.transition_is_override),
                'plane_magnitudes': _digest(prepared.plane_magnitudes),
                'source_sha256': _digest(prepared.source_sha256),
                'require_noncontact': _digest(prepared.require_noncontact),
            }
        reference = prepared_rows[1]
        different = {str(case): {group: sorted(key for key in rows
                   if rows[key] != reference[group].get(key))
                   if isinstance(rows, dict) else
                   ([] if rows == reference[group] else ['value'])
                   for group, rows in prepared_rows[case].items()}
                   for case in range(2, 7)}
        if any(fields for row in different.values() for fields in row.values()):
            raise ValueError(f'Case prepared inputs differ at test{test}: {different}')
        comparison[str(test)] = {
            'base_controls_sha256': sha(bases[test]),
            'reference_case': 1,
            'compared_cases': [2, 3, 4, 5, 6],
            'all_groups_binary64_exact': True,
            'field_counts': {group: len(rows) if isinstance(rows, dict) else 1
                             for group, rows in reference.items()},
            'reference_field_digests': reference,
        }
    return {'kind': 'sport225_patch_singleton_prepared_case_equivalence',
            'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
            'grid_kind': kind, 'producer_sha256': sha(Path(__file__)),
            'setup_source_sha256': sha(ROOT/'tyres/reconstruction/qsa_patch_source_setup.py'),
            'grid_source_sha256': sha(ROOT/'tyres/reconstruction/qsa_patch_structural_grid.py'),
            'scope': 'Prepared source state/settings/sweep/assembly/bulk/gas equality with identical base controls; no contact integrations or inherited adaptive-history identity claim',
            'tests': comparison}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tgm', type=Path, default=ROOT/
        'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm')
    p.add_argument('--grid', type=Path, default=ROOT/
        'tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le')
    for test in (0, 9):
        p.add_argument(f'--base-test{test}', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError('Fresh audit report required')
    result = audit(tgm=a.tgm.resolve(), grid=a.grid.resolve(),
                   bases={0: a.base_test0.resolve(), 9: a.base_test9.resolve()})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    print(json.dumps({test: row['all_groups_binary64_exact'] for test, row
                      in result['tests'].items()}))


if __name__ == '__main__':
    main()
