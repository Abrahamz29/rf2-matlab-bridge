"""Compare linked native Case-3 first 100-step display against source checkpoint."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_rf2_sport_case3_boundary_success import (
    BASE_BYTES, HEADER3, EXTRA, validate_capture)
from compare_sport_case1_earlysteps import FIELDS, compare_vector
from compare_sport_case2_entry_partial import COUNT, check, scalar_rows, sha
from compare_sport_case2_firststep import contact_rows
from tyres.reconstruction.qsa_convergence import completion_metric

OUT = ROOT / 'tyres/output/reconstruction'
NATIVE = OUT / 'sport225-case3-boundary-success-20261205-run1'
SOURCE = OUT / 'sport225-case3-source100-nativecheck-20261205.json'


def compare(native_dir: Path, source_report: Path) -> dict:
    before = json.loads((native_dir / 'before.json').read_text())
    observed = validate_capture(native_dir, before)
    check(observed == json.loads((native_dir / 'observation.json').read_text()),
          'Native linked Case-3 packet revalidation')
    source = json.loads(source_report.read_text())
    checkpoint = source_report.with_suffix('.checkpoint')
    manifest = json.loads((checkpoint / 'manifest.json').read_text())
    control = json.loads((checkpoint / 'control.json').read_text())
    with gzip.open(checkpoint / 'state.json.gz', 'rt') as stream:
        state = json.load(stream)
    check(sha(checkpoint / 'manifest.json') == source['checkpoint_manifest_sha256'] and
          sha(checkpoint / 'state.json.gz') == manifest['state_sha256'] and
          sha(checkpoint / 'control.json') == manifest['control_sha256'] and
          source['steps'] == control['steps'] == state['iteration'] == 100 and
          state['step_counter'] == 99 and
          manifest['provenance']['tgm'] == before['tgm_sha256'] and
          manifest['provenance']['executable'] == before['source_sha256'],
          'Source checkpoint identity and first display step')
    rows = []
    for kind in ('case3_first_display_exit', 'case3_first_display_scheduled'):
        meta = json.loads((native_dir / f'{kind}.json').read_text())
        raw = (native_dir / f'{kind}.bin').read_bytes()
        check(sha(native_dir / f'{kind}.bin') == meta['sha256'] and
              meta['step'] == 99 and meta['test_id'] == 3,
              f'{kind} packet identity')
        base = raw[:0x2a0] + raw[HEADER3:BASE_BYTES + EXTRA]
        check(len(base) == BASE_BYTES, 'Canonical Case-3 packet')
        native_forces = tuple(struct.unpack_from('<3d', base, 0x2d0+i*0xb0)
                              for i in range(COUNT))
        native_metric = completion_metric(native_forces,
            total_mass=before['total_mass'], full_state_count=COUNT,
            section_count=122, axisymmetric=False)
        history = control['adaptive_history']
        scheduler = meta['scheduler']
        rows.append(dict(kind=kind, native_sha256=meta['sha256'],
                         source_checkpoint_sha256=source['checkpoint_manifest_sha256'],
                         native_display=meta['display_counter'],
                         source_display=control['display_counter'],
                         native_getter_count=meta['ui_getter_count'],
                         native_error_n=native_metric.combined_error,
                         source_error_n=source['latest']['combined_error'],
                         metric_difference_n=(native_metric.combined_error -
                                              source['latest']['combined_error']),
                         ramp_difference=struct.unpack_from('<d', base, 0x18)[0] - state['ramp'],
                         damping_difference=struct.unpack_from('<d', base, 0x28)[0] - state['damping'],
                         scheduler_differences={
                             'counter': scheduler['counter'] - history['counter'],
                             'previous_mean': scheduler['previous_mean'] - history['previous_mean'],
                             'previous_previous_mean': scheduler['previous_previous_mean'] -
                                 history['previous_previous_mean'],
                             'reference_mean': scheduler['reference_mean'] - history['reference_mean'],
                             'stagnant_samples': scheduler['stagnant'] - history['stagnant_samples']},
                         vectors={name: compare_vector(base, state[key], offset)
                                  for name, (offset, key) in FIELDS.items()},
                         mass=scalar_rows(base, 0x48, state['masses']),
                         contact=contact_rows(base, struct.pack('<%dd' % COUNT,
                                                      *control['contact']))))
    return dict(schema=1, kind='sport225_case3_firstdisplay_native_source_comparison',
                native_manifest_sha256=sha(native_dir / 'manifest.json'),
                source_checkpoint_manifest_sha256=source['checkpoint_manifest_sha256'],
                rows=rows,
                native_getters=observed['first_display_getters'])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', type=Path, default=NATIVE)
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh comparison path required')
    result = compare(args.native, args.source)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'force_exact_rows': [r['vectors']['stored_force']['bitwise_equal_rows']
                                            for r in result['rows']],
                      'metric_difference_n': [r['metric_difference_n'] for r in result['rows']],
                      'display_delta': [r['source_display']-r['native_display'] for r in result['rows']]}))


if __name__ == '__main__':
    main()
