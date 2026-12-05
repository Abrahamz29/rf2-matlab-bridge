"""Prepare a real native-order Patch successor with an explicit position cache.

The Case0/Test1 seed is the genuine legacy converged Test0 checkpoint and its
already validated successor-control entry.  Later parents must be genuine
V7 warm completions.  This producer never invents a certified case endpoint.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_patch_warm_start_v1 import (
    PatchPositionCache, patch_auto_id, select_patch_start_positions,
    positions_sha256)
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.build_sport225_source_lookup_precursor import rim_volume_from_tgm
from tyres.tools.build_sport225_source_patch_volume import source_sample
from tyres.tools.solve_patch_contact_bounded import _records, sha


def _sample(report_path: Path, *, model, inner_x, rim):
    report_path = Path(report_path)
    report = json.loads(report_path.read_text())
    case, test = report.get('case'), report.get('test')
    if (type(case) is not int or type(test) is not int or
            case not in range(11) or test not in range(10) or
            report.get('source_only') is not False):
        raise ValueError('Genuine source-native-seeded Patch report required')
    sample = source_sample(report_path, case=case, test=test,
        model=model, inner_x=inner_x, rim_volume=rim)
    checkpoint = report_path.with_suffix('.checkpoint')
    with gzip.open(checkpoint / 'state.json.gz', 'rt') as stream:
        state = json.load(stream)
    control = json.loads((checkpoint / 'control.json').read_text())
    if (sample['steps'] != report['steps'] or
            len(state['positions']) != len(control['contact']) or
            state['step_counter'] + 1 != sample['steps']):
        raise ValueError('Converged Patch checkpoint state differs')
    return report, checkpoint, state, control


def _setup(model, controls, records, *, case, test):
    producer = (prepare_fixed_force_patch_source_test if case >= 7
                else prepare_patch_source_test)
    return producer(model, controls, structural_records=records,
                    case=case, test=test, normal=(0., 1., 0.))


def _raw_positions(positions) -> bytes:
    return b''.join(struct.pack('<ddd', *row) for row in positions)


def prepare(*, previous_report: Path, previous_entry: Path | None,
            legacy_seed_entry: Path | None, tgm: Path, grid: Path,
            out: Path) -> dict:
    if out.exists():
        raise FileExistsError('Fresh V7 warm entry required')
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    structural_count = 5 * len(axes[0]) * len(axes[1]) * len(axes[2])
    records, _ = _records(grid, counts=tuple(map(len, axes)),
                           nodes=len(geometry_from_tgm(model)))
    inner_x = tuple(node.inner[0] for node in geometry_from_tgm(model))
    rim = rim_volume_from_tgm(model)
    prior, prior_checkpoint, state, control = _sample(previous_report,
        model=model, inner_x=inner_x, rim=rim)
    case, test = prior['case'], prior['test']
    next_case, next_test = ((case + 1, 0) if test == 9
                            else (case, test + 1))
    if next_case > 10:
        raise ValueError('Case10/Test9 has no successor')
    legacy = (case, test) == (0, 0) and prior['backend'] == 'batch'
    if legacy:
        if previous_entry is not None or legacy_seed_entry is None:
            raise ValueError('Legacy Case0/Test0 needs its real T1 seed entry')
        seed = Path(legacy_seed_entry)
        seed_manifest = json.loads((seed / 'manifest.json').read_text())
        if (seed_manifest.get('schema') != 1 or
                (seed_manifest.get('case'), seed_manifest.get('next_test')) !=
                    (0, 1) or
                seed_manifest.get('previous_report_sha256') !=
                    sha(previous_report) or
                seed_manifest.get('previous_checkpoint_manifest_sha256') !=
                    sha(prior_checkpoint / 'manifest.json') or
                seed_manifest.get('tgm_sha256') != sha(tgm) or
                seed_manifest.get('grid_sha256') != sha(grid) or
                seed_manifest.get('controls_sha256') !=
                    sha(seed / 'controls.json') or
                seed_manifest.get('history_sha256') !=
                    sha(seed / 'history.json') or
                seed_manifest.get('inherited_ramp') != state['ramp'] or
                seed_manifest.get('inherited_damping') != state['damping'] or
                seed_manifest.get('inherited_adaptive_counter') !=
                    control['adaptive_history']['counter']):
            raise ValueError('Legacy T1 seed differs from genuine Test0')
        control_bytes = (seed / 'controls.json').read_bytes()
        history_bytes = (seed / 'history.json').read_bytes()
        base = json.loads(control_bytes)
        inherited_origins = seed_manifest['input_origin']
        derivation = 'real_legacy_predecessor'
        previous_entry_value = None
        previous_entry_sha = None
        legacy_seed_value = str(seed.resolve())
        legacy_seed_sha = sha(seed / 'manifest.json')
    else:
        if (prior['backend'] != 'fast_block_v7_warm' or
                previous_entry is None or legacy_seed_entry is not None):
            raise ValueError('Later warm successor needs real V7 parent entry')
        from tyres.tools.solve_patch_contact_warm_v7_bounded import v7_provenance
        previous_entry = Path(previous_entry)
        prior_manifest = json.loads((previous_entry / 'manifest.json').read_text())
        if ((prior_manifest.get('next_case'), prior_manifest.get('next_test'))
                != (case, test) or
                prior['provenance']['entry_manifest_sha256'] !=
                    sha(previous_entry / 'manifest.json')):
            raise ValueError('V7 parent entry identity differs')
        previous_base = json.loads((previous_entry / 'controls.json').read_text())
        base = {**previous_base,
                'ramp': state['ramp'], 'damping': state['damping']}
        control_bytes = (json.dumps(base, indent=2,
                                    allow_nan=False) + '\n').encode()
        history_bytes = (json.dumps(control['adaptive_history'], indent=2,
                                    allow_nan=False) + '\n').encode()
        expected = v7_provenance(tgm=tgm, grid=grid, entry=previous_entry,
            case=case, test=test,
            plane_offset_m=prior['plane_offset_m'])
        if expected != prior['provenance']:
            raise ValueError('V7 parent source/binary/provenance changed')
        inherited_origins = prior_manifest['input_origin']
        derivation = 'real_v7_warm_predecessor'
        previous_entry_value = str(previous_entry.resolve())
        previous_entry_sha = sha(previous_entry / 'manifest.json')
        legacy_seed_value = None
        legacy_seed_sha = None
    if (not isinstance(base, dict) or
            inherited_origins != {key: prior['provenance'][key] for key in
                ('grid_origin', 'controls_origin', 'history_origin')} or
            base['ramp'] != state['ramp'] or
            base['damping'] != state['damping'] or
            json.loads(history_bytes) != control['adaptive_history']):
        raise ValueError('Inherited controls/history differ from terminal parent')
    prepared, settings, sweep = _setup(model, base, records,
        case=next_case, test=next_test)
    if (prepared.state.step_counter != 0xffffffff or
            any(any(x != 0. for x in row) for row in
                (*prepared.state.forces, *prepared.state.velocities))):
        raise ValueError('Successor needs fresh zero dynamics')
    previous_previous_report = None
    previous_previous_checkpoint = None
    previous_previous_report_sha = None
    previous_previous_checkpoint_sha = None
    previous_positions = None
    previous_auto_id = None
    if next_test >= 2:
        assert previous_entry is not None
        previous_manifest = json.loads((previous_entry / 'manifest.json').read_text())
        previous_previous_report = Path(previous_manifest['previous_report'])
        previous_previous_checkpoint = Path(
            previous_manifest['previous_checkpoint'])
        older, older_checkpoint, older_state, _ = _sample(
            previous_previous_report, model=model, inner_x=inner_x, rim=rim)
        if (older_checkpoint.resolve() !=
                previous_previous_checkpoint.resolve() or
            previous_manifest['previous_report_sha256'] !=
                sha(previous_previous_report) or
            previous_manifest['previous_checkpoint_manifest_sha256'] !=
                sha(previous_previous_checkpoint / 'manifest.json') or
            (older['case'], older['test']) != (case, test - 1)):
            raise ValueError('Predictor previous-previous completion differs')
        previous_positions = tuple(tuple(row) for row in older_state['positions'])
        previous_auto_id = patch_auto_id(older['case'], older['test'],
            structural_test_count=structural_count)
        previous_previous_report_sha = sha(previous_previous_report)
        previous_previous_checkpoint_sha = sha(
            previous_previous_checkpoint / 'manifest.json')
    cache = None if next_test == 0 else PatchPositionCache(
        latest_auto_id=patch_auto_id(case, test,
            structural_test_count=structural_count),
        latest_positions=tuple(tuple(row) for row in state['positions']),
        previous_auto_id=previous_auto_id,
        previous_positions=previous_positions)
    selected = select_patch_start_positions(case=next_case, test=next_test,
        structural_test_count=structural_count,
        fresh_positions=prepared.state.positions, cache=cache)
    position_bytes = _raw_positions(selected.positions)
    if (len(position_bytes) != 24 * len(prepared.state.positions) or
            sha_bytes(position_bytes) != selected.proof['selected_sha256'] or
            positions_sha256(selected.positions) !=
                selected.proof['selected_sha256']):
        raise ValueError('Selected binary64 position payload differs')
    manifest = {'schema': 1, 'entry_derivation': derivation,
        'next_case': next_case, 'next_test': next_test,
        'previous_case': case, 'previous_test': test,
        'previous_backend': prior['backend'],
        'previous_steps': prior['steps'],
        'previous_report': str(previous_report.resolve()),
        'previous_checkpoint': str(prior_checkpoint.resolve()),
        'previous_entry': previous_entry_value,
        'previous_report_sha256': sha(previous_report),
        'previous_checkpoint_manifest_sha256':
            sha(prior_checkpoint / 'manifest.json'),
        'previous_entry_manifest_sha256': previous_entry_sha,
        'legacy_seed_entry': legacy_seed_value,
        'legacy_seed_entry_manifest_sha256': legacy_seed_sha,
        'previous_previous_report': (str(previous_previous_report.resolve())
            if previous_previous_report else None),
        'previous_previous_checkpoint':
            (str(previous_previous_checkpoint.resolve())
             if previous_previous_checkpoint else None),
        'previous_previous_report_sha256': previous_previous_report_sha,
        'previous_previous_checkpoint_manifest_sha256':
            previous_previous_checkpoint_sha,
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'controls_sha256': sha_bytes(control_bytes),
        'history_sha256': sha_bytes(history_bytes),
        'handoff_producer_sha256': sha(Path(__file__)),
        'selector_producer_sha256': sha(ROOT /
            'tyres/reconstruction/qsa_patch_warm_start_v1.py'),
        'positions_sha256': sha_bytes(position_bytes),
        'selected_positions_sha256': selected.proof['selected_sha256'],
        'position_branch': selected.branch,
        'selector_proof': selected.proof,
        'structural_test_count': structural_count,
        'position_count': len(selected.positions),
        'next_plane_offset_m': settings['plane_offset'],
        'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
        'inherited_ramp': state['ramp'],
        'inherited_damping': state['damping'],
        'inherited_adaptive_counter': control['adaptive_history']['counter'],
        'dynamic_state': 'fresh mesh/zero dynamics; positions from native-order cache',
        'input_origin': inherited_origins}
    out.mkdir(parents=True)
    (out / 'controls.json').write_bytes(control_bytes)
    (out / 'history.json').write_bytes(history_bytes)
    (out / 'positions.f64le').write_bytes(position_bytes)
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('previous-report', 'tgm', 'grid', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--previous-entry', type=Path)
    p.add_argument('--legacy-seed-entry', type=Path)
    a = p.parse_args()
    result = prepare(previous_report=a.previous_report,
        previous_entry=a.previous_entry,
        legacy_seed_entry=a.legacy_seed_entry,
        tgm=a.tgm, grid=a.grid, out=a.out)
    print(json.dumps({key: result[key] for key in
        ('next_case', 'next_test', 'position_branch',
         'selected_positions_sha256')}))


if __name__ == '__main__':
    main()
