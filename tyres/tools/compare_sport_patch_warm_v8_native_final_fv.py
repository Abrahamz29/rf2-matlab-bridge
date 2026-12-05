"""Posthoc native F/V for genuine V8 full-110 warm Patch completions."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.build_sport225_source_lookup_precursor import rim_volume_from_tgm
from tyres.tools.build_sport225_source_patch_volume import source_sample
from tyres.tools.solve_patch_contact_warm_v7_bounded import v7_provenance

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
JOURNAL = ROOT / ('tyres/output/reconstruction/'
                  'sport225-patch-cases2to10-warm-all-actual-v8-20261205/journal.json')
CAPTURE = ROOT / ('tyres/output/reconstruction/'
                  'sport225-final-idle-lookup-patch-20261205-run1/report.json')


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _workspace_path(value: str) -> Path:
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('V8 report/checkpoint/entry outside workspace')
    return path


def compare(*, tgm: Path = TGM, journal_path: Path = JOURNAL,
            capture_path: Path = CAPTURE,
            selected_case: int | None = None,
            selected_test: int | None = None) -> dict:
    model = load_tgm(tgm).require_valid()
    journal_bytes = journal_path.read_bytes()
    journal = json.loads(journal_bytes)
    args = journal['args']
    if (journal.get('schema') != 1 or
            journal.get('kind') != 'sport225_patch_warm_all_actual_v8' or
            args.get('tgm_sha256') != model.sha256 or
            args.get('grid_sha256') != sha(Path(args['grid'])) or
            args.get('start_case') != 2 or args.get('start_test') != 0 or
            args.get('end_case') != 10 or
            args.get('initial_entry_manifest_sha256') !=
                sha(Path(args['initial_entry']) / 'manifest.json') or
            args.get('initial_positions_sha256') !=
                sha(Path(args['initial_entry']) / 'positions.f64le') or
            args.get('runner_source_sha256') != sha(ROOT /
                'tyres/tools/run_sport_patch_warm_all_actual_v8_series.py') or
            args.get('solver_source_sha256') != sha(ROOT /
                'tyres/tools/solve_patch_contact_warm_v7_bounded.py') or
            args.get('handoff_source_sha256') != sha(ROOT /
                'tyres/tools/prepare_sport_patch_next_warm_v7.py') or
            args.get('selector_source_sha256') != sha(ROOT /
                'tyres/reconstruction/qsa_patch_warm_start_v1.py')):
        raise ValueError('V8 journal/source/TGM/grid identity differs')
    completed = journal['completed']
    if any((row['case'], row['test']) != (2 + i // 10, i % 10)
           for i, row in enumerate(completed)):
        raise ValueError('V8 completed tests differ from native order')
    if (selected_case is None) != (selected_test is None):
        raise ValueError('Select both case and test')
    if selected_case is not None:
        selected = [row for row in completed if
                    (row['case'], row['test']) ==
                    (selected_case, selected_test)]
        if len(selected) != 1:
            raise ValueError('Selected V8 Patch test not completed')
    else:
        selected = completed
    inner_x = tuple(node.inner[0] for node in geometry_from_tgm(model))
    rim = rim_volume_from_tgm(model)
    source = []
    for row in selected:
        case, test = row['case'], row['test']
        report_path = _workspace_path(row['report'])
        checkpoint = _workspace_path(row['checkpoint'])
        entry = _workspace_path(row['entry'])
        if (checkpoint != report_path.with_suffix('.checkpoint') or
                sha(report_path) != row['report_sha256'] or
                sha(checkpoint / 'manifest.json') !=
                    row['checkpoint_manifest_sha256'] or
                sha(entry / 'manifest.json') != row['entry_manifest_sha256'] or
                sha(entry / 'positions.f64le') !=
                    row['selected_positions_sha256']):
            raise ValueError('V8 completed row digest differs')
        report = json.loads(report_path.read_text())
        provenance = report['provenance']
        if (report.get('backend') != 'fast_block_v7_warm' or
                report.get('source_only') is not False or
                provenance.get('entry_manifest_sha256') !=
                    row['entry_manifest_sha256'] or
                provenance.get('selected_positions_sha256') !=
                    row['selected_positions_sha256'] or
                provenance != v7_provenance(tgm=tgm,
                    grid=Path(args['grid']), entry=entry,
                    case=case, test=test,
                    plane_offset_m=report['plane_offset_m'])):
            raise ValueError('V8 report/entry/position policy differs')
        sample = source_sample(report_path, case=case, test=test,
            model=model, inner_x=inner_x, rim_volume=rim)
        if (sample['report_sha256'] != row['report_sha256'] or
                sample['checkpoint_manifest_sha256'] !=
                    row['checkpoint_manifest_sha256'] or
                sample['steps'] != row['steps'] or
                sample['residual_n'] != row['residual_n']):
            raise ValueError('V8 row/source completion differs')
        source.append((case, test, sample, provenance['position_branch']))
    capture = json.loads(capture_path.read_text())
    raw_path = capture_path.parent / 'patch_test_headers110.bin'
    if (capture.get('kind') != 'sport225_final_idle_lookup_patch' or
            capture.get('read_process_memory_only') is not True or
            capture.get('two_read_identity_and_payload_exact') is not True or
            capture.get('automated_id_raw') != 114 or
            capture.get('tgm_sha256') != model.sha256 or
            capture.get('patch_test_headers110_sha256') != sha(raw_path)):
        raise ValueError('Final native 110-header identity differs')
    raw = raw_path.read_bytes()
    if len(raw) != 110 * 0xb8:
        raise ValueError('Native Patch packet length differs')
    rows = []
    for case, test, sample, branch in source:
        offset = (case * 10 + test) * 0xb8
        if raw[offset + 0x80] != 1:
            raise ValueError('Native Patch F/V record incomplete')
        native_load, native_volume = struct.unpack_from('<dd', raw,
                                                        offset + 0x88)
        computed_load = sample['load_n']
        computed_volume = sample['gas_volume_m3']
        if not all(map(math.isfinite,
                (native_load, native_volume, computed_load,
                 computed_volume))):
            raise ValueError('Nonfinite source/native F/V')
        rows.append({'case': case, 'test': test,
            'position_branch': branch,
            'source_steps': sample['steps'],
            'source_residual_n': sample['residual_n'],
            'source_load_n': computed_load,
            'native_load_n': native_load,
            'load_error_n': computed_load - native_load,
            'source_volume_m3': computed_volume,
            'native_volume_m3': native_volume,
            'volume_error_m3': computed_volume - native_volume,
            'source_report_sha256': sample['report_sha256'],
            'source_checkpoint_manifest_sha256':
                sample['checkpoint_manifest_sha256']})
    return {'kind': 'sport225_source_patch_v8_all_actual_posthoc_native_fv',
        'scope': 'Completed actual V8 source checkpoints; native F/V is a posthoc oracle only',
        'source_only': False,
        'journal_snapshot_sha256': hashlib.sha256(journal_bytes).hexdigest(),
        'capture_report_sha256': sha(capture_path),
        'native_headers_sha256': sha(raw_path),
        'tgm_sha256': model.sha256,
        'compared_tests': len(rows),
        'max_absolute_load_error_n': max((abs(r['load_error_n'])
            for r in rows), default=0.0),
        'max_absolute_volume_error_m3': max((abs(r['volume_error_m3'])
            for r in rows), default=0.0),
        'rows': rows}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tgm', type=Path, default=TGM)
    p.add_argument('--journal', type=Path, default=JOURNAL)
    p.add_argument('--capture', type=Path, default=CAPTURE)
    p.add_argument('--case', type=int)
    p.add_argument('--test', type=int)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error('Fresh posthoc output required')
    result = compare(tgm=a.tgm, journal_path=a.journal,
        capture_path=a.capture, selected_case=a.case,
        selected_test=a.test)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'compared_tests': result['compared_tests'],
        'max_absolute_load_error_n': result['max_absolute_load_error_n'],
        'max_absolute_volume_error_m3':
            result['max_absolute_volume_error_m3']}))


if __name__ == '__main__':
    main()
