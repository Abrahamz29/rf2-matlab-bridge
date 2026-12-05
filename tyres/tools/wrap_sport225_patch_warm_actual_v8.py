"""Wrap frozen V3 Patch R/D for ten genuinely integrated warm V8 tests.

Cases2..10 are actual source solves in this route. No singleton-equivalence
copy, virtual checkpoint or native final R/D contributes to these payloads.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from capture_source_sport_case2_entry import sha

POLICY = 'native_patch_position_cache_v1'
FILES = ('patch-r16.f64le', 'patch-d49x12x13.f32le')


def _path(value: str | Path) -> Path:
    value = Path(value)
    path = (ROOT / value).resolve() if not value.is_absolute() else value.resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('All-actual warm R/D input outside retained workspace')
    return path


def wrap(manifest_path: Path, source_v3_dir: Path, *, case: int,
         out: Path) -> dict:
    if case not in range(2, 11):
        raise ValueError('Genuine all-actual warm Case2..10 required')
    manifest_path, source_v3_dir, out = map(_path,
        (manifest_path, source_v3_dir, out))
    manifest = json.loads(manifest_path.read_text())
    if (manifest.get('schema') != 1 or
            manifest.get('kind') != 'sport225_source_patch_volume_input' or
            manifest.get('initial_position_policy') != POLICY or
            manifest.get('derived_cases') != [] or
            manifest.get('producer_sha256') != sha(ROOT /
                'tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py') or
            case not in manifest.get('complete_cases', [])):
        raise ValueError('Completed all-actual warm source input manifest required')
    entries = [row for row in manifest['entries'] if row['case'] == case]
    observed = manifest['inventory'][str(case)]['observed_rows']
    if ([row['test'] for row in entries] != list(range(10)) or
            [row['test'] for row in observed] != list(range(10)) or
            any(entry['report_sha256'] != obs['report_sha256'] or
                entry['checkpoint_manifest_sha256'] != obs['checkpoint_manifest_sha256']
                for entry, obs in zip(entries, observed))):
        raise ValueError('Ten actual ordered V8 warm records required')
    proof = []
    for row in observed:
        report_path = _path(row['report'])
        entry = _path(row['entry'])
        positions = _path(row['positions'])
        report = json.loads(report_path.read_text())
        entry_meta = json.loads((entry / 'manifest.json').read_text())
        selector = entry_meta.get('selector_proof', {})
        if (row['report_sha256'] != sha(report_path) or
            row['checkpoint_manifest_sha256'] != sha(
                report_path.with_suffix('.checkpoint') / 'manifest.json') or
            row['entry_manifest_sha256'] != sha(entry / 'manifest.json') or
            row['selected_positions_sha256'] != sha(positions) or
            positions != entry / 'positions.f64le' or
            (report.get('case'), report.get('test'), report.get('backend'),
             report.get('complete'), report.get('stopped')) !=
                (case, row['test'], 'fast_block_v7_warm', True, 'converged_block') or
            report.get('source_only') is not False or
            report['provenance'].get('entry_manifest_sha256') != row['entry_manifest_sha256'] or
            report['provenance'].get('selected_positions_sha256') !=
                row['selected_positions_sha256'] or
            report['provenance'].get('position_branch') != row['position_branch'] or
            entry_meta.get('position_branch') != row['position_branch'] or
            entry_meta.get('selected_positions_sha256') != row['selected_positions_sha256'] or
            selector.get('native_route') != '0x14099f260.c:2343-2501' or
            selector.get('selected_sha256') != row['selected_positions_sha256']):
            raise ValueError('All-actual V8 source position/terminal proof differs')
        proof.append(dict(test=row['test'],
            report_sha256=row['report_sha256'],
            checkpoint_manifest_sha256=row['checkpoint_manifest_sha256'],
            entry_manifest_sha256=row['entry_manifest_sha256'],
            selected_positions_sha256=row['selected_positions_sha256'],
            position_branch=row['position_branch']))
    base = json.loads((source_v3_dir / 'report.json').read_text())
    if (base.get('schema') != 3 or
            base.get('kind') != 'sport225_source_patch_case' or
            base.get('case') != case or base.get('complete') is not True or
            base.get('completed_tests') != 10 or
            base.get('manifest_sha256') != sha(manifest_path) or
            base.get('tgm_sha256') != manifest['tgm_sha256'] or
            base.get('structural_grid_sha256') != manifest['structural_grid_sha256'] or
            base.get('source_producer_sha256') != sha(ROOT /
                'tyres/tools/build_sport225_source_patch_cases_v3.py') or
            [(row['report_sha256'], row['checkpoint_manifest_sha256'])
             for row in base['test_records']] !=
                [(row['report_sha256'], row['checkpoint_manifest_sha256'])
                 for row in entries]):
        raise ValueError('Frozen V3 R/D report does not match all-actual warm manifest')
    payloads = {filename: (source_v3_dir / filename).read_bytes()
                for filename in FILES}
    if (hashlib.sha256(payloads[FILES[0]]).hexdigest() != base['patch_r_sha256'] or
            hashlib.sha256(payloads[FILES[1]]).hexdigest() != base['patch_d_sha256'] or
            len(payloads[FILES[0]]) != 16 * 8 or
            len(payloads[FILES[1]]) != 49 * 12 * 13 * 4):
        raise ValueError('All-actual warm Patch R/D payload differs')
    if out.exists():
        raise FileExistsError('Fresh all-actual warm R/D wrapper directory required')
    out.mkdir(parents=True)
    for filename, payload in payloads.items():
        (out / filename).write_bytes(payload)
    result = dict(schema=1, kind='sport225_source_patch_case_warm_actual_v8',
        case=case, complete=True, completed_tests=10,
        source_only=False, input_origin='source_native_seeded',
        initial_position_policy=POLICY,
        actual_source_integrations=10, warm_v7_actual_tests=10,
        derived_from_representative=False,
        tgm_sha256=manifest['tgm_sha256'],
        structural_grid_sha256=manifest['structural_grid_sha256'],
        deflection_step_m=base['deflection_step_m'],
        manifest_path=str(manifest_path), manifest_sha256=sha(manifest_path),
        journal_snapshot_sha256=manifest['v8_journal_snapshot_sha256'],
        source_rd_dir=str(source_v3_dir),
        source_rd_report_sha256=sha(source_v3_dir / 'report.json'),
        patch_r_sha256=base['patch_r_sha256'],
        patch_d_sha256=base['patch_d_sha256'], test_proof=proof,
        wrapper_producer_sha256=sha(Path(__file__)),
        loaded_local_source_sha256={
            **base['loaded_local_source_sha256'],
            'tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py':
                manifest['producer_sha256'],
            'tyres/tools/wrap_sport225_patch_warm_actual_v8.py':
                sha(Path(__file__))},
        limitation='Ten real warm V7 solver completions per case under V8 series; native-seeded controls, no representative case substitution or native R/D input.')
    (out / 'report.json').write_text(json.dumps(result, indent=2,
        allow_nan=False) + '\n')
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--source-v3-dir', type=Path, required=True)
    parser.add_argument('--case', type=int, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = wrap(args.manifest, args.source_v3_dir,
                  case=args.case, out=args.out)
    print(json.dumps({'case': result['case'],
                      'completed_tests': result['completed_tests'],
                      'actual_source_integrations': result['actual_source_integrations']}))


if __name__ == '__main__':
    main()
