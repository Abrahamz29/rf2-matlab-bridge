"""Migrate one genuine V5 30k checkpoint to the V6 60k backend.

No force getter or integration runs at migration. The V5 report's metric is
from before its final two getters; checkpoint forces are after those getters.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_patch_contact_solver import PatchContactProgress
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load as load_v5
from tyres.tools.patch_contact_checkpoint_v6 import save as save_v6
from tyres.tools.solve_patch_contact_bounded import _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs
from tyres.tools.solve_patch_contact_fast_block_v5_bounded import v5_provenance
from tyres.tools.solve_patch_contact_fast_block_v6_bounded import v6_provenance


def migrate(*, tgm: Path, grid: Path, entry: Path, case: int, test: int,
            parent_report: Path, parent_checkpoint: Path, out: Path) -> dict:
    report = json.loads(parent_report.read_text())
    if (case not in range(7, 11) or test not in range(10) or
            (report.get('case'), report.get('test'), report.get('backend')) !=
                (case, test, 'fast_block_v5') or
            report.get('steps') != 30000 or report.get('complete') is not False or
            report.get('stopped') != 'step_limit' or
            report.get('getters_per_block') != 2 or
            parent_checkpoint != parent_report.with_suffix('.checkpoint')):
        raise ValueError('Genuine incomplete V5 30k boundary required')
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(grid, counts=tuple(map(len, axes)),
                           nodes=len(geometry_from_tgm(model)))
    base, _ = _raw_inputs(entry / 'controls.json', entry / 'history.json')
    prepared, settings, _ = prepare_fixed_force_patch_source_test(
        model, base, structural_records=records, case=case, test=test,
        normal=(0., 1., 0.))
    prior = v5_provenance(tgm=tgm, grid=grid, entry=entry, case=case,
                          test=test, plane_offset_m=settings['plane_offset'])
    if report.get('provenance') != prior:
        raise ValueError('V5 report source/binary/input provenance differs')
    state, contact, history, steps = load_v5(parent_checkpoint,
        prepared.state, expected_provenance=prior)
    if steps != 30000 or state.step_counter != 29999:
        raise ValueError('V5 checkpoint 30k state differs')
    if out.exists():
        raise FileExistsError('Fresh V6 migration folder required')
    out.mkdir(parents=True)
    manifest = dict(schema=1, kind='sport225_patch_v5_to_v6',
        case=case, test=test, parent_steps=steps,
        parent_report=str(parent_report.resolve()),
        parent_checkpoint=str(parent_checkpoint.resolve()),
        parent_report_sha256=sha(parent_report),
        parent_checkpoint_manifest_sha256=sha(parent_checkpoint / 'manifest.json'),
        parent_v5_provenance=prior,
        migration_producer_sha256=sha(Path(__file__)),
        transition='state/contact/history copied without physics or getter',
        metric_boundary='V5 report metric before two final getters; checkpoint forces after getters')
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2,
                                              allow_nan=False) + '\n')
    provenance = v6_provenance(tgm=tgm, grid=grid, entry=entry,
        case=case, test=test, plane_offset_m=settings['plane_offset'],
        migration=out)
    progress = PatchContactProgress(state, contact, history, steps, None,
                                    'step_limit', 0)
    save_v6(out / 'checkpoint', progress, provenance=provenance)
    return {'migration_manifest_sha256': sha(out / 'manifest.json'),
            'v6_checkpoint_manifest_sha256': sha(out / 'checkpoint' / 'manifest.json'),
            'case': case, 'test': test, 'steps': steps,
            'parent_report_sha256': manifest['parent_report_sha256'],
            'parent_checkpoint_manifest_sha256':
                manifest['parent_checkpoint_manifest_sha256'],
            'backend': 'fast_block_v6', 'new_physics_steps': 0,
            'new_force_getters': 0, 'source_only': report['source_only']}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'entry', 'parent-report',
                 'parent-checkpoint', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--case', type=int, required=True)
    p.add_argument('--test', type=int, required=True)
    a = p.parse_args()
    result = migrate(tgm=a.tgm.resolve(), grid=a.grid.resolve(),
        entry=a.entry.resolve(), case=a.case, test=a.test,
        parent_report=a.parent_report.resolve(),
        parent_checkpoint=a.parent_checkpoint.resolve(), out=a.out.resolve())
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
