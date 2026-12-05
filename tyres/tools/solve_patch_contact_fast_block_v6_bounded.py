"""Bounded 60k fixed-force Patch continuation after explicit V5 migration."""
from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_patch_block_v6 import FastPatchBlockV6
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint_v6 import load, save
from tyres.tools.solve_patch_contact_bounded import _provenance, _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs
from tyres.tools.solve_patch_contact_fast_block_v5_bounded import v5_provenance


def _fresh_v6_provenance(*, tgm: Path, grid: Path, entry: Path, case: int,
                         test: int, plane_offset_m: float) -> dict:
    manifest_path = entry / 'manifest.json'
    if manifest_path.stat().st_size > 65536:
        raise ValueError('V6 fresh entry manifest too large')
    manifest = json.loads(manifest_path.read_text())
    controls, history = entry / 'controls.json', entry / 'history.json'
    previous_case_test = ((case - 1, 9) if test == 0 else (case, test - 1))
    if (manifest.get('schema') != 1 or
            manifest.get('entry_derivation') != 'real_v6_predecessor' or
            manifest.get('previous_backend') != 'fast_block_v6' or
            (manifest.get('next_case'), manifest.get('next_test')) !=
                (case, test) or
            (manifest.get('previous_case'), manifest.get('previous_test')) !=
                previous_case_test or
            manifest.get('next_plane_offset_m') != plane_offset_m or
            manifest.get('tgm_sha256') != sha(tgm) or
            manifest.get('grid_sha256') != sha(grid) or
            manifest.get('controls_sha256') != sha(controls) or
            manifest.get('history_sha256') != sha(history) or
            manifest.get('handoff_producer_sha256') != sha(ROOT /
                'tyres/tools/prepare_sport_patch_next_block_v6.py') or
            manifest.get('input_origin') != {
                'grid_origin': 'source_native_seeded',
                'controls_origin': 'source_native_seeded',
                'history_origin': 'source_native_seeded'}):
        raise ValueError('V6 fresh source entry differs')
    cert_path = Path(manifest['certificate_path'])
    if (not cert_path.resolve().is_relative_to(ROOT) or
            manifest.get('certification_sha256') != sha(cert_path)):
        raise ValueError('V6 fresh certificate differs')
    cert = json.loads(cert_path.read_text())
    native = ROOT / 'tyres/output/reconstruction/native'
    if (cert.get('certified') is not True or
            cert.get('kind') !=
                'sport225_patch_singleton_deterministic_equivalence' or
            cert.get('source_only') is not False or
            cert.get('input_origin') != 'source_native_seeded' or
            cert.get('no_new_checkpoints') is not True or
            cert.get('tgm_sha256') != sha(tgm) or
            cert.get('grid_sha256') != sha(grid) or
            cert.get('producer_sha256') != sha(ROOT /
                'tyres/tools/certify_sport225_patch_singleton_equivalence_v1.py') or
            cert.get('input_manifest_sha256') !=
                sha(Path(cert['input_manifest'])) or
            cert.get('source_rd_report_sha256') !=
                sha(Path(cert['source_rd_dir'])/'report.json') or
            any(sha(ROOT/name) != digest for name,digest in
                cert['source_dependencies_sha256'].items()) or
            cert.get('resident_c_binary_sha256') !=
                sha(native/'rf2_qsa_fast_block_v3_checked.dll') or
            cert.get('resident_c_build_manifest_sha256') !=
                sha(native/'rf2_qsa_fast_block_v3_checked.build.json')):
        raise ValueError('V6 fresh certificate source/binary identity differs')
    previous_report = Path(manifest['previous_report'])
    previous_checkpoint = Path(manifest['previous_checkpoint'])
    previous_entry = Path(manifest['previous_entry'])
    root_migration = Path(manifest['root_migration_path'])
    if (any(not path.resolve().is_relative_to(ROOT) for path in
            (previous_report, previous_checkpoint, previous_entry,
             root_migration)) or
            manifest.get('previous_report_sha256') != sha(previous_report) or
            manifest.get('previous_checkpoint_manifest_sha256') !=
                sha(previous_checkpoint / 'manifest.json') or
            manifest.get('previous_entry_manifest_sha256') !=
                sha(previous_entry / 'manifest.json') or
            manifest.get('root_migration_manifest_sha256') !=
                sha(root_migration / 'manifest.json')):
        raise ValueError('V6 fresh predecessor file changed')
    prior = json.loads(previous_report.read_text())
    checkpoint_meta = json.loads((previous_checkpoint/'manifest.json').read_text())
    if ((prior.get('case'), prior.get('test'), prior.get('backend')) !=
            (*previous_case_test, 'fast_block_v6') or
            prior.get('complete') is not True or
            prior.get('stopped') != 'converged_block' or
            prior.get('provenance') != checkpoint_meta.get('provenance') or
            prior.get('migration_path') != str(root_migration.resolve()) or
            any(sha(ROOT/name) != digest for name,digest in
                prior['provenance']['source_files'].items()) or
            any(sha(ROOT/'tyres/output/reconstruction/native'/name) != digest
                for name,digest in prior['provenance']['binary_sha256'].items())):
        raise ValueError('V6 fresh predecessor completion/provenance differs')
    origins = manifest['input_origin']
    base = _provenance(tgm, grid, controls, history,
        grid_origin=origins['grid_origin'],
        controls_origin=origins['controls_origin'],
        history_origin=origins['history_origin'], case=case, test=test,
        plane_offset_m=plane_offset_m, backend='python',
        getters_per_block=2)
    own = (
        'tyres/reconstruction/qsa_patch_source_setup_v2.py',
        'tyres/reconstruction/qsa_patch_force_defaults_v2.py',
        'tyres/reconstruction/qsa_fast_backend.py',
        'tyres/reconstruction/qsa_fast_patch_block_v4.py',
        'tyres/reconstruction/qsa_fast_patch_block_v6.py',
        'tyres/tools/patch_contact_checkpoint_v6.py',
        'tyres/tools/solve_patch_contact_fast_block_v6_bounded.py',
        'tyres/tools/migrate_patch_contact_v5_to_v6.py',
        'tyres/tools/prepare_sport_patch_next_block_v6.py',
        'tyres/tools/certify_sport225_patch_singleton_equivalence_v1.py',
        'tyres/tools/build_rf2_qsa_fast_block_v4.py',
        'tyres/tools/native/rf2_qsa_fast_block_v4.c',
        'tyres/tools/native/rf2_qsa_fast_block_v3.c',
        'tyres/tools/native/rf2_qsa_fast.c',
        'tyres/tools/native/rf2_bulk_batch.c',
        'tyres/tools/native/rf2_bulk.c',
        'tyres/tools/native/rf2_qsa_stages.c',
    )
    binaries = ('rf2_qsa_fast.dll', 'rf2_qsa_fast_block_v4.dll',
                'rf2_bulk_batch.dll', 'rf2_qsa_stages.dll')
    return {**base, 'backend': 'fast_block_v6',
        'source_files': {**base['source_files'],
            **{name: sha(ROOT/name) for name in own}},
        'binary_sha256': {name: sha(native/name) for name in binaries},
        'fast_build_sha256': sha(native/'rf2_qsa_fast.build.json'),
        'block_build_sha256': sha(native/'rf2_qsa_fast_block_v4.build.json'),
        'entry_manifest_sha256': sha(manifest_path),
        'entry_derivation': 'real_v6_predecessor',
        'certification_sha256': manifest['certification_sha256'],
        'previous_report_sha256': manifest['previous_report_sha256'],
        'previous_checkpoint_manifest_sha256':
            manifest['previous_checkpoint_manifest_sha256'],
        'previous_entry_manifest_sha256':
            manifest['previous_entry_manifest_sha256'],
        'migration_manifest_sha256':
            manifest['root_migration_manifest_sha256']}


def v6_provenance(*, tgm: Path, grid: Path, entry: Path, case: int,
                  test: int, plane_offset_m: float,
                  migration: Path | None) -> dict:
    entry = Path(entry)
    if migration is None:
        return _fresh_v6_provenance(tgm=tgm, grid=grid, entry=entry,
            case=case, test=test, plane_offset_m=plane_offset_m)
    migration = Path(migration)
    migration_manifest = migration / 'manifest.json'
    if migration_manifest.stat().st_size > 65536:
        raise ValueError('V6 migration manifest too large')
    migrated = json.loads(migration_manifest.read_text())
    if (migrated.get('schema') != 1 or
            migrated.get('kind') != 'sport225_patch_v5_to_v6' or
            (migrated.get('case'), migrated.get('test')) != (case, test) or
            migrated.get('migration_producer_sha256') != sha(ROOT /
                'tyres/tools/migrate_patch_contact_v5_to_v6.py')):
        raise ValueError('Explicit V6 migration identity required')
    manifest_path = entry / 'manifest.json'
    if manifest_path.stat().st_size > 65536:
        raise ValueError('V5 entry manifest too large')
    manifest = json.loads(manifest_path.read_text())
    controls, history = entry / 'controls.json', entry / 'history.json'
    if (manifest.get('schema') != 1 or
            (manifest.get('next_case'), manifest.get('next_test')) !=
            (case, test) or manifest.get('next_plane_offset_m') !=
            plane_offset_m or
            manifest.get('tgm_sha256') != sha(tgm) or
            manifest.get('grid_sha256') != sha(grid) or
            manifest.get('controls_sha256') != sha(controls) or
            manifest.get('history_sha256') != sha(history) or
            manifest.get('entry_derivation') not in
                ('certified_equivalence', 'real_v5_predecessor') or
            manifest.get('handoff_producer_sha256') != sha(ROOT /
                ('tyres/tools/prepare_sport_patch_certified_case7_entry_v5.py'
                 if manifest['entry_derivation'] == 'certified_equivalence'
                 else 'tyres/tools/prepare_sport_patch_next_block_v5.py'))):
        raise ValueError('V5 entry inputs/producer differ')
    certificate_path = Path(manifest['certificate_path'])
    if (not certificate_path.resolve().is_relative_to(ROOT) or
            certificate_path.suffix != '.json' or
            manifest.get('certification_sha256') != sha(certificate_path) or
            manifest.get('input_origin') != {
                'grid_origin': 'source_native_seeded',
                'controls_origin': 'source_native_seeded',
                'history_origin': 'source_native_seeded'}):
        raise ValueError('V5 certificate or native-seeded ancestry differs')
    certificate = json.loads(certificate_path.read_text())
    if (certificate.get('certified') is not True or
            certificate.get('kind') !=
                'sport225_patch_singleton_deterministic_equivalence' or
            certificate.get('certification_scope') !=
                'entry_static_and_actual_test0' or
            certificate.get('input_origin') != 'source_native_seeded' or
            certificate.get('source_only') is not False or
            certificate.get('no_new_checkpoints') is not True or
            certificate.get('no_new_native_validations') is not True or
            len(certificate.get('derived_cases', [])) != 6 or
            certificate['derived_cases'][-1].get('cycle_exit_counter')
                != 1145700):
        raise ValueError('V5 certified equivalence evidence differs')
    certifier = ROOT / 'tyres/tools/certify_sport225_patch_singleton_equivalence_v1.py'
    native = ROOT / 'tyres/output/reconstruction/native'
    if (certificate.get('producer_sha256') != sha(certifier) or
            certificate.get('tgm_sha256') != sha(tgm) or
            certificate.get('grid_sha256') != sha(grid) or
            certificate.get('input_manifest_sha256') != sha(
                Path(certificate['input_manifest'])) or
            certificate.get('source_rd_report_sha256') != sha(
                Path(certificate['source_rd_dir']) / 'report.json') or
            any(sha(ROOT / name) != digest for name, digest in
                certificate['source_dependencies_sha256'].items()) or
            certificate.get('resident_c_binary_sha256') != sha(
                native / 'rf2_qsa_fast_block_v3_checked.dll') or
            certificate.get('resident_c_build_manifest_sha256') != sha(
                native / 'rf2_qsa_fast_block_v3_checked.build.json')):
        raise ValueError('V5 certificate source/binary/input identity differs')
    if manifest['entry_derivation'] == 'certified_equivalence' and (
            (case, test) != (7, 0) or
            (manifest.get('previous_case'), manifest.get('previous_test'))
                != (1, 9) or
            manifest.get('certified_cases') != list(range(2, 7)) or
            manifest.get('derived_case6_exit_counter') != 1145700 or
            manifest.get('inherited_adaptive_counter') != 1145700):
        raise ValueError('First V5 entry must be certified Case7/Test0')
    if manifest['entry_derivation'] == 'real_v5_predecessor' and (
            manifest.get('previous_backend') != 'fast_block_v5'):
        raise ValueError('Later V5 entry needs real V5 predecessor')
    previous_report = Path(manifest['previous_report'])
    previous_checkpoint = Path(manifest['previous_checkpoint'])
    if (not previous_report.resolve().is_relative_to(ROOT) or
            not previous_checkpoint.resolve().is_relative_to(ROOT) or
            sha(previous_report) != manifest['previous_report_sha256'] or
            sha(previous_checkpoint / 'manifest.json') !=
            manifest['previous_checkpoint_manifest_sha256']):
        raise ValueError('V5 predecessor file changed')
    prior = json.loads(previous_report.read_text())
    expected_prior = ((case - 1, 9) if test == 0 else (case, test - 1))
    if manifest['entry_derivation'] == 'certified_equivalence':
        expected_prior = (1, 9)
    if ((prior.get('case'), prior.get('test')) != expected_prior or
            prior.get('backend') !=
                ('fast_block_v3' if manifest['entry_derivation'] ==
                    'certified_equivalence' else 'fast_block_v5') or
            prior.get('complete') is not True or
            prior.get('stopped') != 'converged_block' or
            (manifest.get('previous_case'), manifest.get('previous_test')) !=
                expected_prior):
        raise ValueError('V5 predecessor identity/completion differs')
    if manifest['entry_derivation'] == 'real_v5_predecessor':
        previous_entry = Path(manifest['previous_entry'])
        if (not previous_entry.resolve().is_relative_to(ROOT) or
                sha(previous_entry / 'manifest.json') !=
                    manifest.get('previous_entry_manifest_sha256')):
            raise ValueError('Real V5 predecessor entry digest differs')
    origins = manifest['input_origin']
    if set(origins) != {'grid_origin', 'controls_origin', 'history_origin'} or \
            any(value not in ('source', 'native', 'source_native_seeded')
                for value in origins.values()):
        raise ValueError('Explicit V5 input ancestry required')
    base = _provenance(tgm, grid, controls, history,
        grid_origin=origins['grid_origin'],
        controls_origin=origins['controls_origin'],
        history_origin=origins['history_origin'], case=case, test=test,
        plane_offset_m=plane_offset_m, backend='python',
        getters_per_block=2)
    sources = (
        'tyres/reconstruction/qsa_patch_source_setup_v2.py',
        'tyres/reconstruction/qsa_patch_force_defaults_v2.py',
        'tyres/reconstruction/qsa_fast_backend.py',
        'tyres/reconstruction/qsa_fast_patch_block_v4.py',
        'tyres/tools/solve_patch_contact_fast_block_v5_bounded.py',
        'tyres/tools/prepare_sport_patch_certified_case7_entry_v5.py',
        'tyres/tools/prepare_sport_patch_next_block_v5.py',
        'tyres/tools/certify_sport225_patch_singleton_equivalence_v1.py',
        'tyres/tools/build_rf2_qsa_fast_block_v4.py',
        'tyres/tools/native/rf2_qsa_fast_block_v4.c',
        'tyres/tools/native/rf2_qsa_fast_block_v3.c',
        'tyres/tools/native/rf2_qsa_fast.c',
        'tyres/tools/native/rf2_bulk_batch.c',
        'tyres/tools/native/rf2_bulk.c',
        'tyres/tools/native/rf2_qsa_stages.c',
    )
    native = ROOT / 'tyres/output/reconstruction/native'
    binaries = ('rf2_qsa_fast.dll', 'rf2_qsa_fast_block_v4.dll',
                'rf2_bulk_batch.dll', 'rf2_qsa_stages.dll')
    prior = v5_provenance(tgm=tgm, grid=grid, entry=entry, case=case,
        test=test, plane_offset_m=plane_offset_m)
    parent_report = Path(migrated['parent_report'])
    parent_checkpoint = Path(migrated['parent_checkpoint'])
    if (not parent_report.resolve().is_relative_to(ROOT) or
            not parent_checkpoint.resolve().is_relative_to(ROOT) or
            migrated.get('parent_report_sha256') != sha(parent_report) or
            migrated.get('parent_checkpoint_manifest_sha256') !=
                sha(parent_checkpoint / 'manifest.json') or
            migrated.get('parent_v5_provenance') != prior or
            migrated.get('parent_steps') != 30000):
        raise ValueError('V6 migration parent changed')
    new_sources = (
        'tyres/reconstruction/qsa_fast_patch_block_v6.py',
        'tyres/tools/patch_contact_checkpoint_v6.py',
        'tyres/tools/migrate_patch_contact_v5_to_v6.py',
        'tyres/tools/solve_patch_contact_fast_block_v6_bounded.py',
    )
    return {**prior, 'backend': 'fast_block_v6',
            'source_files': {**base['source_files'],
                **{name: sha(ROOT / name) for name in sources},
                **{name: sha(ROOT / name) for name in new_sources}},
            'binary_sha256': {name: sha(native / name) for name in binaries},
            'fast_build_sha256': sha(native / 'rf2_qsa_fast.build.json'),
            'block_build_sha256':
                sha(native / 'rf2_qsa_fast_block_v4.build.json'),
            'entry_manifest_sha256': sha(manifest_path),
            'entry_derivation': manifest['entry_derivation'],
            'certification_sha256': manifest['certification_sha256'],
            'previous_report_sha256': manifest['previous_report_sha256'],
            'previous_checkpoint_manifest_sha256':
                manifest['previous_checkpoint_manifest_sha256'],
            'migration_manifest_sha256': sha(migration_manifest),
            'parent_v5_report_sha256': migrated['parent_report_sha256'],
            'parent_v5_checkpoint_manifest_sha256':
                migrated['parent_checkpoint_manifest_sha256']}


def solve(*, tgm: Path, grid: Path, entry: Path, case: int, test: int,
          migration: Path | None, resume: Path | None,
          step_limit: int, deadline_seconds: float,
          checkpoint: Path) -> dict:
    if (case not in range(7, 11) or test not in range(10) or
            not 0 < deadline_seconds <= 600 or
            not 1 <= step_limit <= 60000):
        raise ValueError('Bounded V6 Case7..10 inputs required')
    entry = Path(entry)
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, grid_kind = _records(grid, counts=tuple(map(len, axes)),
                                   nodes=len(geometry_from_tgm(model)))
    base, initial_history = _raw_inputs(entry / 'controls.json',
                                         entry / 'history.json')
    prepared, settings, sweep = prepare_fixed_force_patch_source_test(
        model, base, structural_records=records, case=case, test=test,
        normal=(0., 1., 0.))
    provenance = v6_provenance(tgm=tgm, grid=grid, entry=entry,
        case=case, test=test, plane_offset_m=settings['plane_offset'],
        migration=migration)
    if resume is None:
        if migration is not None:
            raise ValueError('Migrated V6 run requires explicit checkpoint')
        state, contact, history, steps = (prepared.state,
            prepared.plane_magnitudes, initial_history, 0)
    else:
        state, contact, history, steps = load(resume, prepared.state,
                                              expected_provenance=provenance)
    if migration is not None and steps < 30000:
        raise ValueError('Migrated V6 requires a 30k or later checkpoint')
    if step_limit <= steps:
        raise ValueError('Step limit must advance V6 state')
    native = ROOT / 'tyres/output/reconstruction/native'
    inputs = {**prepared.assembly_inputs,
        'stage_kernel': NativeQsaStages(native / 'rf2_qsa_stages.dll'),
        'bulk_batch_kernel': NativeBulkBatch(native / 'rf2_bulk_batch.dll')}
    fast = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                          state=state, assembly_inputs=inputs)
    block = FastPatchBlockV6(fast=fast,
        block_dll=native / 'rf2_qsa_fast_block_v4.dll')
    began = monotonic()
    initial_steps = steps
    getter_calls = 0
    completion = None
    stopped = 'step_limit'
    while steps < step_limit:
        if steps > initial_steps and monotonic() - began >= deadline_seconds:
            stopped = 'wall_time_limit'
            break
        progress = block.advance(state, contact, history,
            assembly_inputs=inputs, gas=prepared.gas,
            step_factor=settings['step_factor'],
            time_scale_s=settings['time_scale_s'],
            goal_load_n=settings['goal_load_n'], steps_done=steps,
            step_limit=min(steps + 100, step_limit),
            getters_per_block=2)
        state, contact, history, steps = (progress.state, progress.contact,
                                          progress.history, progress.steps)
        getter_calls += progress.getter_calls
        if progress.completion is not None:
            completion = progress.completion
        if progress.stopped == 'converged_block':
            stopped = progress.stopped
            break
    if steps <= initial_steps:
        raise ValueError('V6 deadline before first block')
    final = replace(progress, completion=completion,
                    stopped=stopped, getter_calls=getter_calls)
    save(checkpoint, final, provenance=provenance)
    return {'case': case, 'test': test, 'steps': steps,
            'grid_kind': grid_kind, 'backend': 'fast_block_v6',
            'getters_per_block': 2,
            'getter_calls_this_segment': getter_calls,
            'stopped': stopped, 'completion_checked': completion is not None,
            'complete': bool(completion and completion.complete),
            'combined_error_n': (completion.combined_error
                                 if completion else None),
            'threshold_n': (completion.threshold if completion else None),
            'plane_offset_m': settings['plane_offset'],
            'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
            'initial_patch_force_n': list(prepared.state.patch_force),
            'migration_path': str(Path(migration).resolve()) if migration
                else str(Path(json.loads((entry / 'manifest.json').read_text())
                              ['root_migration_path']).resolve()),
            'provenance': provenance,
            'source_only': all(provenance[key] == 'source' for key in
                ('grid_origin', 'controls_origin', 'history_origin'))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'entry', 'checkpoint', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--migration', type=Path)
    p.add_argument('--resume', type=Path)
    p.add_argument('--case', type=int, required=True)
    p.add_argument('--test', type=int, required=True)
    p.add_argument('--step-limit', type=int, required=True)
    p.add_argument('--deadline-seconds', type=float, default=300.)
    a = p.parse_args()
    if a.out.exists() or a.checkpoint.exists():
        p.error('Fresh output/checkpoint paths required')
    result = solve(tgm=a.tgm, grid=a.grid, entry=a.entry,
        case=a.case, test=a.test, migration=a.migration, resume=a.resume,
        step_limit=a.step_limit, deadline_seconds=a.deadline_seconds,
        checkpoint=a.checkpoint)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('case', 'test', 'steps', 'stopped', 'complete', 'source_only')}, indent=2))


if __name__ == '__main__':
    main()
