"""Compare source-only Sport225 Case-3 full-3D first step to native packets."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_rf2_sport_case3_firststep import BASE_BYTES, HEADER3, EXTRA, FULL_BYTES, validate_capture
from compare_sport_case1_earlysteps import FIELDS, compare_vector
from compare_sport_case1_late_bracket import selected_bulk
from compare_sport_case2_entry_partial import COUNT, check, scalar_rows, sha, source_bulk_subset
from compare_sport_case2_firststep import contact_rows
from tyres.reconstruction.qsa_convergence import completion_metric

OUT = ROOT / 'tyres/output/reconstruction'
NATIVE = OUT / 'sport225-case3-linked-firststep-20261204-run1'
SOURCE = OUT / 'sport225-case3-source-firststep-20261204'
ENTRY = OUT / 'sport225-case3-source-entry-20261204'
PHASES = (('case3_first_step_enter', 'enter'),
          ('case3_first_step_exit', 'exit'),
          ('case3_first_step_scheduled', 'scheduled'))


def previous_force_rows(base: bytes, previous: bytes) -> dict:
    check(len(previous) == COUNT * 24, 'Source full-3D previous-force size')
    exact, maximum, first = 0, 0., None
    for i in range(COUNT):
        native = base[0x2d0 + i * 0xb0 + 0x98:0x2d0 + i * 0xb0 + 0xb0]
        source = previous[i * 24:(i + 1) * 24]
        if native == source:
            exact += 1
        else:
            a, b = struct.unpack('<3d', native), struct.unpack('<3d', source)
            maximum = max(maximum, *(abs(x-y) for x, y in zip(a, b)))
            if first is None:
                first = dict(node=i, native=a, source=b)
    return dict(exact=exact, count=COUNT, max_abs=maximum, first_nonexact=first)


def compare(native_dir: Path, source_dir: Path, entry: Path) -> dict:
    before = json.loads((native_dir / 'before.json').read_text(encoding='utf-8'))
    observed = validate_capture(native_dir, before)
    check(observed == json.loads((native_dir / 'observation.json').read_text()),
          'Native observation revalidation')
    native_manifest = json.loads((native_dir / 'manifest.json').read_text())
    source_manifest = json.loads((source_dir / 'manifest.json').read_text())
    source_report = json.loads((source_dir / 'report.json').read_text())
    entry_manifest = json.loads((entry / 'manifest.json').read_text())
    check(native_manifest['source_sha256'] == before['source_sha256'] and
          native_manifest['tgm_sha256'] == before['tgm_sha256'] ==
          entry_manifest['provenance']['tgm_sha256'] and
          source_manifest['report_sha256'] == sha(source_dir / 'report.json') and
          source_report['source_entry_manifest_sha256'] == sha(entry / 'manifest.json') and
          source_report['source_only'] and
          source_report['kind'] == 'sport_case3_source_firststep',
          'Native/source identity and report hashes')
    for name, digest in entry_manifest['files'].items():
        check(sha(entry / name) == digest, f'Case-3 entry hash {name}')
    for name, digest in source_manifest['files'].items():
        check(sha(source_dir / name) == digest, f'Case-3 source first-step hash {name}')
    prepared = source_bulk_subset(entry / 'bulk.jsonl.gz')
    prior = json.loads((native_dir / 'case2_success.json').read_text())
    setup = json.loads((native_dir / 'case3_setup_exit.json').read_text())
    carried_display = source_report['carried_case2_display_counter']
    added_getters = setup['ui_getter_calls'][prior['ui_getter_count']:]
    check(carried_display == prior['display_counter'] == 100 and
          setup['display_counter'] == 101 and
          setup['ui_getter_count'] == prior['ui_getter_count'] + 2 and
          len(added_getters) == 2 and
          all(x['test_id'] == 2 and x['step'] == 29999 and
              x['display_counter'] == 101 and x['scheduler_counter'] == 98000
              for x in added_getters),
          'Case-2 success to Case-3 setup getter chronology')
    rows = []
    for (native_name, phase), source_row in zip(PHASES, source_report['rows']):
        check(source_row['phase'] == phase, 'Case-3 source phase order')
        meta = json.loads((native_dir / f'{native_name}.json').read_text())
        raw = (native_dir / f'{native_name}.bin').read_bytes()
        check(meta['sha256'] == sha(native_dir / f'{native_name}.bin') and
              native_manifest['case3_phase_sha256'][native_name] == meta['sha256'],
              f'Native Case-3 packet hash {phase}')
        stem = f'step00001-{phase}'
        with gzip.open(source_dir / f'{stem}.state.json.gz', 'rt') as stream:
            state = json.load(stream)
        check(state['source_sha256'] == before['tgm_sha256'] and
              state['iteration'] == source_row['local_completed_steps'] and
              state['step_counter'] == source_row['state_step_counter'] and
              state['ramp'] == source_row['ramp'] and
              state['damping'] == source_row['damping'],
              f'Source state metadata {phase}')
        # Normalize Case-3's extended 0x3d8 header to the 0x2a0 comparator layout.
        base = raw[:0x2a0] + raw[HEADER3:BASE_BYTES + EXTRA]
        check(len(base) == BASE_BYTES, 'Canonical Case-3 packet length')
        native_forces = tuple(struct.unpack_from('<3d', base, 0x2d0 + i*0xb0)
                              for i in range(COUNT))
        native_metric = None if phase == 'enter' else completion_metric(
            native_forces, total_mass=before['total_mass'],
            full_state_count=COUNT, section_count=122, axisymmetric=False)
        history = source_row['adaptive_history']
        scheduler = meta['scheduler']
        metric = source_row['computed_convergence']
        rows.append(dict(
            phase=phase, native_packet_sha256=meta['sha256'],
            native_display_counter=meta['display_counter'],
            native_getter_count=meta['ui_getter_count'],
            step_counter_exact=meta['step'] == state['step_counter'],
            ramp_difference=struct.unpack_from('<d', base, 0x18)[0] - state['ramp'],
            damping_difference=struct.unpack_from('<d', base, 0x28)[0] - state['damping'],
            scheduler_differences={
                'counter': scheduler['counter'] - history['counter'],
                'previous_mean': scheduler['previous_mean'] - history['previous_mean'],
                'previous_previous_mean': scheduler['previous_previous_mean'] -
                    history['previous_previous_mean'],
                'reference_mean': scheduler['reference_mean'] - history['reference_mean'],
                'stagnant_samples': scheduler['stagnant'] - history['stagnant_samples']},
            convergence=None if native_metric is None else dict(
                native_error_n=native_metric.combined_error,
                source_error_n=metric['combined_error'],
                difference_n=native_metric.combined_error - metric['combined_error'],
                native_complete=native_metric.complete, source_complete=metric['complete']),
            vectors={name: compare_vector(base, state[source_name], offset)
                     for name, (offset, source_name) in FIELDS.items()},
            mass=scalar_rows(base, 0x48, state['masses']),
            contact=contact_rows(base, (source_dir / f'{stem}.contact.f64le').read_bytes()),
            previous_force=previous_force_rows(
                base, (source_dir / f'{stem}.previous-force.f64le').read_bytes()),
            selected_bulk=selected_bulk(base + raw[FULL_BYTES + EXTRA:], state,
                                        prepared, int(meta['state_begin'], 16))))
    return dict(schema=1, kind='sport225_case3_firststep_native_source_comparison',
                native_manifest_sha256=sha(native_dir / 'manifest.json'),
                source_manifest_sha256=sha(source_dir / 'manifest.json'),
                source_entry_manifest_sha256=sha(entry / 'manifest.json'),
                native_transition=dict(source_carried_case2_display=carried_display,
                                       case2_success_display=prior['display_counter'],
                                       case3_setup_display=setup['display_counter'],
                                       old_case2_getter_calls=added_getters),
                rows=rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', type=Path, default=NATIVE)
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--entry', type=Path, default=ENTRY)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    report = compare(args.native, args.source, args.entry)
    if args.out.exists():
        raise FileExistsError('Fresh report path required')
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({'force_exact_rows': [r['vectors']['stored_force']['bitwise_equal_rows']
                                            for r in report['rows']],
                      'error_delta_n': [r['convergence']['difference_n']
                                        for r in report['rows'] if r['convergence']]}))


if __name__ == '__main__':
    main()
