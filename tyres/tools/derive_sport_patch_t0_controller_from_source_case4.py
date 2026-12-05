"""Carry converged source Case-4 controls/history into a fresh Patch T0 base.

The output controls are pre-Patch-test base inputs: Patch setup overwrites
plane height, selected load and other test-specific fields using the chosen
structural grid. Native Patch T0 is used only for the equality audit.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_source_sport_case2_entry import sha
from capture_source_sport_case4_firststep import ENTRY, load_entry
from compare_sport_patch_raw_to_processed import _spans
from solve_sport_case1_bounded import TGM
from sport_case4_checkpoint import load
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.tgm_input import load_tgm

REPORT = ROOT / 'tyres/output/reconstruction/sport225-case4-batch-seg07-20261205.json'
CHECKPOINT = REPORT.with_suffix('.checkpoint')
NATIVE_MATRIX = ROOT / 'tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130'
NATIVE_PATCH = ROOT / 'tyres/output/reconstruction/sport225-patch-step-20261130-41896'
NATIVE_HISTORY = ROOT / 'tyres/output/reconstruction/sport225-patch-cli-fixture-20261205/history.json'
COUNT = 11956


def binary64_equal(left, right) -> bool:
    """Preserve signed zero and every float bit when auditing nested settings."""
    if isinstance(left, dict) and isinstance(right, dict):
        return (left.keys() == right.keys() and
                all(binary64_equal(left[key], right[key]) for key in left))
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return (len(left) == len(right) and
                all(binary64_equal(a, b) for a, b in zip(left, right)))
    if type(left) is float or type(right) is float:
        return (type(left) in (float, int) and type(right) in (float, int) and
                struct.pack('<d', float(left)) == struct.pack('<d', float(right)))
    return type(left) is type(right) and left == right


def derive(out: Path, *, report_path: Path = REPORT,
           checkpoint: Path = CHECKPOINT) -> dict:
    if out.exists():
        raise FileExistsError('Fresh source Patch-controller output required')
    report = json.loads(report_path.read_text())
    manifest_path = checkpoint / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    source = manifest['provenance']
    before, prepared, settings, _, _, entry_manifest, _ = load_entry(ENTRY)
    if (report.get('schema') != 1 or
            report.get('kind') != 'sport_case4_source_bounded' or
            report.get('checkpoint_manifest_sha256') != sha(manifest_path) or
            source['entry_manifest_sha256'] != sha(ENTRY / 'manifest.json') or
            source['firststep_manifest_sha256'] != report['identity']['firststep_manifest_sha256'] or
            source['tgm'] != entry_manifest['provenance']['tgm_sha256'] or
            source['executable'] != entry_manifest['provenance']['executable_sha256'] or
            source['backend'] != report['identity']['backend'] or
            any(sha(ROOT / name) != digest
                for name, digest in source['source_files'].items()) or
            any(sha(ROOT / 'tyres/output/reconstruction/native' / name) != digest
                for name, digest in source['accelerator_artifacts'].items())):
        raise ValueError('Case-4 source completion provenance changed')
    state, _, history, steps, display, _ = load(
        checkpoint, prepared.state, expected_source=source, count=COUNT)
    source_total_mass = native_total_mass(state.masses)
    if not binary64_equal(source_total_mass, before['total_mass']):
        raise ValueError('Source Case-4 total mass differs from initial condition')
    metric = completion_metric(state.forces, total_mass=source_total_mass,
                               full_state_count=COUNT, section_count=122,
                               axisymmetric=False)
    if (not report['complete'] or not metric.complete or
            steps != report['steps'] or steps % 100 != 0 or
            history.counter != report['global_scheduler_counter'] or
            display != report['display_counter'] or
            report['latest'] != asdict(metric) or
            state.step_counter != steps - 1):
        raise ValueError('Case-4 checkpoint is not a validated completion')
    model = load_tgm(TGM).require_valid()
    if model.sha256 != source['tgm']:
        raise ValueError('Case-4/Patch TGM identity')
    base = dict(settings)
    base['ramp'], base['damping'] = state.ramp, state.damping

    # Compare every field consumed by the existing Patch T0 preparation under
    # the same retained structural-grid oracle. This grid is not an output seed.
    meta = json.loads((NATIVE_MATRIX / 'matrix-ranges.json').read_text())
    matrix_packet = (NATIVE_MATRIX / 'matrix.bin').read_bytes()
    matrix_manifest = json.loads((NATIVE_MATRIX / 'manifest.json').read_text())
    ranges = meta['ranges']
    if (sha(NATIVE_MATRIX / 'matrix.bin') !=
            matrix_manifest['observation']['raw_sha256'] or
            meta.get('sha256') != sha(NATIVE_MATRIX / 'matrix.bin') or
            meta.get('total_bytes') != len(matrix_packet) or
            meta.get('kind') != 'matrix' or
            meta.get('test_id') != 4 or
            meta.get('axis_counts') != [1, 1, 1] or
            not isinstance(ranges, list) or
            len({row['label'] for row in ranges}) != len(ranges) or
            [row['offset'] for row in ranges] !=
                [sum(prior['size'] for prior in ranges[:i])
                 for i in range(len(ranges))] or
            sum(row['size'] for row in ranges) != len(matrix_packet) or
            [(row['size']) for row in ranges
             if row['label'] == 'lookup_record'] != [1760] or
            matrix_manifest['tgm_sha256'] != source['tgm'] or
            matrix_manifest['source_sha256'] != source['executable']):
        raise ValueError('Native grid comparison identity changed')
    record = struct.unpack('<220d', _spans(meta, matrix_packet)['lookup_record'])
    _, prepared_settings, _ = prepare_patch_source_test(
        model, base, structural_records=(record,), case=0, test=0,
        normal=(0.0, 1.0, 0.0))
    native_report = json.loads((NATIVE_PATCH / 'source-start-first-force.json').read_text())
    native_settings = native_report['controls']
    native_history = json.loads(NATIVE_HISTORY.read_text())
    if (set(native_settings) - set(prepared_settings) or
            set(native_history) != set(asdict(history))):
        raise ValueError('Patch T0 consumed-field inventory changed')
    differences = {key: {'source': prepared_settings[key], 'native': value}
                   for key, value in native_settings.items()
                   if not binary64_equal(prepared_settings[key], value)}
    history_differences = {key: {'source': asdict(history)[key], 'native': value}
                           for key, value in native_history.items()
                           if not binary64_equal(asdict(history)[key], value)}

    controls_payload = {'schema': 1, 'kind': 'source_case4_patch_t0_base_controls',
                        'phase': 'pre_patch_test0_base', 'controls': base}
    history_payload = {'schema': 1, 'kind': 'source_case4_patch_t0_history',
                       'adaptive_history': asdict(history)}
    audit = {'schema': 1, 'kind': 'sport225_source_case4_to_patch_t0_controller',
             'source_case4_report_sha256': sha(report_path),
             'source_case4_checkpoint_manifest_sha256': sha(manifest_path),
             'source_case4_entry_manifest_sha256': sha(ENTRY / 'manifest.json'),
             'case4_steps': steps, 'case4_residual_n': metric.combined_error,
             'source_total_mass_kg': source_total_mass,
             'scheduler_counter': history.counter, 'display_counter': display,
             'native_grid_comparison_sha256': sha(NATIVE_MATRIX / 'matrix.bin'),
             'native_patch_controls_comparison_sha256': sha(NATIVE_PATCH / 'source-start-first-force.json'),
             'native_patch_history_comparison_sha256': sha(NATIVE_HISTORY),
             'consumed_patch_t0_fields': len(native_settings),
             'consumed_patch_t0_exact_fields': len(native_settings)-len(differences),
             'patch_t0_field_differences': differences,
             'adaptive_history_exact_fields': len(native_history)-len(history_differences),
             'adaptive_history_differences': history_differences,
             'comparison_equality': 'recursive binary64 for floats, exact type/value for other scalars',
             'extra_source_field': {'patch_case_target_offsets': prepared_settings['patch_case_target_offsets']},
             'control_origin': 'source Case-4 terminal state; static base from source Case-4 entry',
             'history_origin': 'source Case-4 terminal adaptive history',
             'comparison_grid_origin': 'retained native structural record, comparison only'}
    out.mkdir(parents=True)
    for name, payload in (('controls.json', controls_payload),
                          ('history.json', history_payload), ('audit.json', audit)):
        (out / name).write_text(json.dumps(payload, indent=2, allow_nan=False) + '\n')
    output_manifest = {'schema': 1,
                       'source_case4_checkpoint_manifest_sha256': sha(manifest_path),
                       'adapter_sha256': sha(Path(__file__)),
                       'files': {name: sha(out / name) for name in
                                 ('controls.json', 'history.json', 'audit.json')}}
    (out / 'manifest.json').write_text(
        json.dumps(output_manifest, indent=2, allow_nan=False) + '\n')
    return audit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--case4-report', type=Path, default=REPORT)
    parser.add_argument('--case4-checkpoint', type=Path, default=CHECKPOINT)
    args = parser.parse_args()
    audit = derive(args.out, report_path=args.case4_report,
                   checkpoint=args.case4_checkpoint)
    print(json.dumps({key: audit[key] for key in
                      ('case4_steps', 'case4_residual_n',
                       'consumed_patch_t0_exact_fields',
                       'adaptive_history_exact_fields',
                       'patch_t0_field_differences',
                       'adaptive_history_differences')}, indent=2))


if __name__ == '__main__':
    main()
