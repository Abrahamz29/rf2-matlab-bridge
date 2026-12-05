"""Wrap frozen V3 Patch R/D with verified warm V7 test provenance.

This changes no R/D word. Case0 may include one explicitly pinned legacy
Case0/Test0; Case1 must contain ten actual warm V7 completions. Certification
of singleton-derived Cases2..6 is a later, separate boundary.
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
        raise ValueError('Warm R/D input outside retained workspace')
    return path


def wrap(manifest_path: Path, source_v3_dir: Path, *, case: int,
         out: Path) -> dict:
    if case not in (0, 1):
        raise ValueError('This pre-certificate wrapper admits only warm Cases0/1')
    manifest_path, source_v3_dir, out = map(_path,
        (manifest_path, source_v3_dir, out))
    manifest = json.loads(manifest_path.read_text())
    if (manifest.get('schema') != 1 or
            manifest.get('kind') != 'sport225_source_patch_volume_input' or
            manifest.get('initial_position_policy') != POLICY or
            manifest.get('producer_sha256') != sha(ROOT /
                'tyres/tools/build_sport225_patch_warm01_manifest_v1.py') or
            case not in manifest.get('complete_cases', [])):
        raise ValueError('Completed warm 20-test source input manifest required')
    entries = [row for row in manifest['entries'] if row['case'] == case]
    observed = manifest['inventory'][str(case)]['observed_rows']
    if ([row['test'] for row in entries] != list(range(10)) or
            [row['test'] for row in observed] != list(range(10)) or
            any(entry['report_sha256'] != obs['report_sha256'] or
                entry['checkpoint_manifest_sha256'] != obs['checkpoint_manifest_sha256']
                for entry, obs in zip(entries, observed))):
        raise ValueError('Ten actual ordered warm test records required')
    proof = []
    for row in observed:
        test = row['test']
        report_path = _path(row['report'])
        report = json.loads(report_path.read_text())
        if (row['report_sha256'] != sha(report_path) or
                row['checkpoint_manifest_sha256'] != sha(
                    report_path.with_suffix('.checkpoint') / 'manifest.json')):
            raise ValueError('Warm test source report/checkpoint changed')
        if case == 0 and test == 0:
            if (row.get('backend') != 'legacy_actual_source' or
                    row['report_sha256'] !=
                        manifest['legacy_case0_test0_report_sha256'] or
                    row['checkpoint_manifest_sha256'] !=
                        manifest['legacy_case0_test0_checkpoint_manifest_sha256']):
                raise ValueError('Legacy Case0/Test0 parent differs')
            continue
        provenance = report['provenance']
        entry = _path(row['entry'])
        position_path = _path(row['positions'])
        entry_meta = json.loads((entry / 'manifest.json').read_text())
        selector = entry_meta.get('selector_proof', {})
        if ((report.get('case'), report.get('test'), report.get('backend'),
             report.get('complete'), report.get('stopped')) !=
                (case, test, 'fast_block_v7_warm', True, 'converged_block') or
            row['entry_manifest_sha256'] != sha(entry / 'manifest.json') or
            row['selected_positions_sha256'] != sha(position_path) or
            position_path != entry / 'positions.f64le' or
            entry_meta.get('position_branch') != row.get('position_branch') or
            entry_meta.get('selected_positions_sha256') != sha(position_path) or
            selector.get('native_route') != '0x14099f260.c:2343-2501' or
            selector.get('selected_sha256') != sha(position_path) or
            provenance.get('entry_manifest_sha256') != row.get('entry_manifest_sha256') or
            provenance.get('selected_positions_sha256') != row.get('selected_positions_sha256') or
            provenance.get('position_branch') != row.get('position_branch')):
            raise ValueError('Warm V7 selector provenance differs')
        proof.append(dict(test=test,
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
        raise ValueError('Frozen V3 R/D report does not match warm manifest')
    payloads = {filename: (source_v3_dir / filename).read_bytes()
                for filename in FILES}
    if (hashlib.sha256(payloads[FILES[0]]).hexdigest() != base['patch_r_sha256'] or
            hashlib.sha256(payloads[FILES[1]]).hexdigest() != base['patch_d_sha256'] or
            len(payloads[FILES[0]]) != 16 * 8 or
            len(payloads[FILES[1]]) != 49 * 12 * 13 * 4):
        raise ValueError('Warm source Patch R/D payload differs')
    if out.exists():
        raise FileExistsError('Fresh warm R/D wrapper directory required')
    out.mkdir(parents=True)
    for filename, payload in payloads.items():
        (out / filename).write_bytes(payload)
    result = dict(schema=1, kind='sport225_source_patch_case_warm_v7',
        case=case, complete=True, completed_tests=10,
        source_only=False, input_origin='source_native_seeded',
        initial_position_policy=POLICY,
        actual_source_integrations=10, legacy_actual_tests=1 if case == 0 else 0,
        warm_v7_actual_tests=9 if case == 0 else 10,
        tgm_sha256=manifest['tgm_sha256'],
        structural_grid_sha256=manifest['structural_grid_sha256'],
        deflection_step_m=base['deflection_step_m'],
        manifest_path=str(manifest_path), manifest_sha256=sha(manifest_path),
        journal_snapshot_sha256=manifest['journal_snapshot_sha256'],
        source_rd_dir=str(source_v3_dir),
        source_rd_report_sha256=sha(source_v3_dir / 'report.json'),
        patch_r_sha256=base['patch_r_sha256'],
        patch_d_sha256=base['patch_d_sha256'],
        test_proof=proof,
        wrapper_producer_sha256=sha(Path(__file__)),
        loaded_local_source_sha256={
            **base['loaded_local_source_sha256'],
            'tyres/tools/build_sport225_patch_warm01_manifest_v1.py':
                manifest['producer_sha256'],
            'tyres/tools/wrap_sport225_patch_warm_rd_v7.py': sha(Path(__file__))},
        limitation='Actual warm V7 source trajectory and native-seeded input ancestry; no new native validation or singleton-derived Case2..6 integration.')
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
                      'warm_v7_actual_tests': result['warm_v7_actual_tests']}))


if __name__ == '__main__':
    main()
