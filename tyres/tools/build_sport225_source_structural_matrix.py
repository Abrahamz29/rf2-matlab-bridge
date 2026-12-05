"""Build the one-point 6x6 structural matrix from five converged source states.

No native solved node state is used. A separate native Case-4 record is
compared only after the independent source matrix/inverse has been built.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import gzip
import json
import math
from pathlib import Path
import struct
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_compliance import (  # noqa: E402
    compliance_from_tests, initial_compliance, invert_compliance,
)
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.qsa_native_crt_atan import load_atan_table  # noqa: E402
from tyres.reconstruction.qsa_native_crt_atan_small import atan2_observed  # noqa: E402
from tyres.reconstruction.qsa_native_crt_trig import sin_cos  # noqa: E402
from tyres.reconstruction.qsa_geometry import geometry_from_tgm  # noqa: E402
from tyres.reconstruction.qsa_observers import observe_ring  # noqa: E402
from tyres.reconstruction.qsa_preparation import _field  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402

OUT = ROOT / 'tyres/output/reconstruction'
TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
NATIVE = OUT / 'sport225-onepoint-native-matrix-20261130'
DEFAULT_REPORTS = (
    OUT / 'sport225-case0-source-current-20261130.json',
    OUT / 'sport225-case1-counter22-to-success-20261201/segment-11-target-48000.json',
    OUT / 'sport225-case2-source-bounded-seg03-20261204.json',
)
COUNT = 11956
ACTIVE = 98


def sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def load_success(report_path: Path, case: int, tgm_sha: str,
                 executable_sha: str, total_mass: float,
                 baseline_report: Path | None = None) -> tuple[dict, dict]:
    report = json.loads(report_path.read_text())
    folder = report_path.with_suffix('.checkpoint')
    manifest_path = folder / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    expected_manifest_sha = report.get('checkpoint_manifest_sha256')
    check(manifest['schema'] == 1 and
          (expected_manifest_sha is None if case == 0 else
           expected_manifest_sha == sha(manifest_path)) and
          sha(folder / 'state.json.gz') == manifest['state_sha256'] and
          sha(folder / 'control.json') == manifest['control_sha256'] and
          manifest['provenance']['tgm'] == tgm_sha and
          manifest['provenance']['executable'] == executable_sha and
          report['complete'], f'Case {case} report/checkpoint identity')
    if case in (0, 1):
        check(report['identity']['tgm_sha256'] == tgm_sha and
              report['identity']['executable_sha256'] == executable_sha and
              report['identity']['snapshot_sha256'] ==
              manifest['provenance']['native_snapshot'],
              f'Case {case} report/snapshot lineage')
    if case == 1:
        check(baseline_report is not None and
              report['identity']['case0_report_sha256'] == sha(baseline_report) and
              report['identity']['case0_manifest_sha256'] ==
              sha(baseline_report.with_suffix('.checkpoint') / 'manifest.json'),
              'Case 1 derived from source Case 0')
    with gzip.open(folder / 'state.json.gz', 'rt') as stream:
        state = json.load(stream)
    control = json.loads((folder / 'control.json').read_text())
    steps = report['steps']
    check(steps == state['iteration'] == control['steps'] and
          state['step_counter'] == steps - 1 and
          len(state['positions']) == len(state['masses']) ==
          len(state['forces']) == COUNT and
          control['adaptive_history']['counter'] ==
          (20000 if case == 0 else report['global_scheduler_counter']),
          f'Case {case} terminal step/state')
    axis = case < 3
    metric = completion_metric(state['forces'][:ACTIVE] if axis else state['forces'],
                               total_mass=total_mass, full_state_count=COUNT,
                               section_count=122, axisymmetric=axis)
    check(metric.complete and
          metric.combined_error == report['latest']['combined_error'] and
          metric.threshold == report['latest']['threshold'],
          f'Case {case} recomputed convergence')
    return state, dict(case=case, report_sha256=sha(report_path),
                       checkpoint_manifest_sha256=sha(manifest_path),
                       steps=steps,
                       scheduler=control['adaptive_history']['counter'],
                       residual_n=metric.combined_error,
                       threshold_n=metric.threshold,
                       backend=manifest['provenance'].get('backend', 'python'))


def number(source: float, native: float) -> dict:
    return dict(source=source, native=native,
                exact=struct.pack('<d', source) == struct.pack('<d', native),
                abs_error=abs(source - native))


def build(reports: tuple[Path, ...], tgm_path: Path, native_dir: Path) -> dict:
    check(len(reports) == 5, 'Five structural case reports required')
    model = load_tgm(tgm_path).require_valid()
    before = json.loads((native_dir / 'before.json').read_text())
    native_manifest = json.loads((native_dir / 'manifest.json').read_text())
    native_observation = json.loads((native_dir / 'observation.json').read_text())
    check(before['tgm_sha256'] == model.sha256 == native_manifest['tgm_sha256'] and
          before['source_sha256'] == native_manifest['source_sha256'] and
          native_observation['test_id'] == 4 and
          native_observation['grid_index'] == 0 and
          native_observation['axis_counts'] == [1, 1, 1] and
          native_observation['mass_kg'] == before['total_mass'] and
          sha(native_dir / 'matrix.bin') == native_observation['raw_sha256'],
          'Native reference identity/condition')
    states, lineage = zip(*(load_success(path, index, model.sha256,
                                         before['source_sha256'],
                                         before['total_mass'], reports[0])
                            for index, path in enumerate(reports)))
    factors = tuple(_field(node, 'RingAndRim')[0] for node in model.nodes)
    geometry = geometry_from_tgm(model)
    inner = tuple(g.inner for g in geometry)
    outer = tuple(g.outer for g in geometry)
    table = load_atan_table(Path(before['source']))
    with ExitStack() as stack:
        stack.enter_context(patch.object(math, 'atan2',
                            lambda y, x: atan2_observed(y, x, table)))
        stack.enter_context(patch.object(math, 'sin', lambda a: sin_cos(a)[0]))
        stack.enter_context(patch.object(math, 'cos', lambda a: sin_cos(a)[1]))
        rings = tuple(observe_ring(state['positions'], state['masses'],
                                   factors, inner, outer,
                                   section_count=122, layer_count=2)
                      for state in states)
    native_inner = tuple(tuple(row['inner']) for row in before['profile'])
    native_outer = tuple(tuple(row['outer'][:2]) for row in before['profile'])
    check(len(inner) == len(native_inner) == len(outer) == len(native_outer),
          'Source/native authoring profile length')
    geometry_comparison = {
        'inner_exact_pairs': sum(a == b for a, b in zip(inner, native_inner)),
        'outer_exact_pairs': sum(a == b for a, b in zip(outer, native_outer)),
        'inner_max_abs_error': max(abs(x-y) for a, b in zip(inner, native_inner)
                                   for x, y in zip(a, b)),
        'outer_max_abs_error': max(abs(x-y) for a, b in zip(outer, native_outer)
                                   for x, y in zip(a, b)),
        'node_count': len(inner),
    }
    source = compliance_from_tests(initial_compliance(), before['total_mass'],
                                   *rings, through_test=4)
    flat = tuple(value for row in source['matrix'] for value in row)
    native = tuple(native_observation['matrix_row_major'])
    check(len(native) == len(flat) == 36, '6x6 matrix dimension')
    compliance = [number(a, b) for a, b in zip(flat, native)]
    inverse = invert_compliance(source['matrix'])
    check(inverse['status'] == 'solved' and
          len(inverse['header12_23']) == len(native_observation['stored_inverse12']) == 12,
          'Complete nonsingular source matrix')
    stored_inverse = [number(a, b) for a, b in zip(
        inverse['header12_23'], native_observation['stored_inverse12'])]
    native_inverse = invert_compliance([list(native[i:i+6])
                                        for i in range(0, 36, 6)])
    check(native_inverse['status'] == 'solved' and
          all(struct.pack('<d', a) == struct.pack('<d', b)
              for a, b in zip(native_inverse['header12_23'],
                              native_observation['stored_inverse12'])),
          'Native stored inverse must equal the inverse of native C')
    return dict(schema=1, kind='sport225_independent_onepoint_structural_matrix',
                source_only_states=True,
                initial_control_ancestry='Case-0 source starts from a native-captured idle snapshot; Case-1..4 controls are source-carried and all structural integrations are source-only',
                profile_source='geometry_from_tgm(model) with source libm authoring geometry; pinned native CRT atan/trig behavior only in ring observer; native profile used only for independent comparison',
                geometry_comparison=geometry_comparison,
                tgm_sha256=model.sha256, executable_sha256=before['source_sha256'],
                native_manifest_sha256=sha(native_dir / 'manifest.json'),
                native_packet_sha256=native_observation['raw_sha256'],
                pe_sha256=table.pe_sha256,
                lineage=list(lineage),
                rings=[dict(case=i, center=ring.center, rotation=ring.rotation)
                       for i, ring in enumerate(rings)],
                source_compliance=source['matrix'],
                native_compliance=[list(native[i:i+6]) for i in range(0, 36, 6)],
                compliance_rows=compliance,
                compliance_exact_words=sum(row['exact'] for row in compliance),
                compliance_max_abs_error=max(row['abs_error'] for row in compliance),
                source_inverse_header12=inverse['header12_23'],
                inverse_rows=stored_inverse,
                inverse_exact_words=sum(row['exact'] for row in stored_inverse),
                inverse_max_abs_error=max(row['abs_error'] for row in stored_inverse),
                native_C_inverse_stored_exact_words=12,
                source_inverse_identity_residual=inverse['diagnostic_max_identity_residual'],
                scope='Five independently converged source structural states; native Case-4 record is a separate-run comparison oracle, not a state seed.')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case0', type=Path, default=DEFAULT_REPORTS[0])
    parser.add_argument('--case1', type=Path, default=DEFAULT_REPORTS[1])
    parser.add_argument('--case2', type=Path, default=DEFAULT_REPORTS[2])
    parser.add_argument('--case3', type=Path, required=True)
    parser.add_argument('--case4', type=Path, required=True)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--native', type=Path, default=NATIVE)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    result = build((args.case0, args.case1, args.case2,
                    args.case3, args.case4), args.tgm, args.native)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(compliance_exact=result['compliance_exact_words'],
                          inverse_exact=result['inverse_exact_words'],
                          compliance_max_abs=result['compliance_max_abs_error'],
                          inverse_max_abs=result['inverse_max_abs_error'])))


if __name__ == '__main__':
    main()
