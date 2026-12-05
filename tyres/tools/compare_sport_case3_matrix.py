"""Rebuild the four-case compliance prefix from source states and compare native C."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import math
from pathlib import Path
import struct
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from build_sport225_source_structural_matrix import (
    DEFAULT_REPORTS, TGM, load_success, number)
from capture_source_sport_case2_entry import sha
from tyres.reconstruction.qsa_compliance import initial_compliance, compliance_from_tests
from tyres.reconstruction.qsa_native_crt_atan import load_atan_table
from tyres.reconstruction.qsa_native_crt_atan_small import atan2_observed
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_observers import observe_ring
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.tgm_input import load_tgm

NATIVE = ROOT / 'tyres/output/reconstruction/sport225-case3-boundary-success-20261205-run1'


def compare(reports: tuple[Path, ...], native_dir: Path, tgm_path: Path) -> dict:
    if len(reports) != 4:
        raise ValueError('Case 0–3 source reports required')
    model = load_tgm(tgm_path).require_valid()
    before = json.loads((native_dir / 'before.json').read_text())
    matrix_meta = json.loads((native_dir / 'case3_matrix.json').read_text())
    matrix_raw = (native_dir / 'case3_matrix.bin').read_bytes()
    if (model.sha256 != before['tgm_sha256'] or
            matrix_meta['sha256'] != sha(native_dir / 'case3_matrix.bin') or
            matrix_meta['test_id'] != 3):
        raise ValueError('Native Case-3 matrix identity')
    states, lineage = zip(*(load_success(path, index, model.sha256,
                            before['source_sha256'], before['total_mass'], reports[0])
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
    if len(inner) != len(native_inner) or len(outer) != len(native_outer):
        raise ValueError('Source/native authoring profile length')
    geometry_comparison = {
        'inner_exact_pairs': sum(a == b for a, b in zip(inner, native_inner)),
        'outer_exact_pairs': sum(a == b for a, b in zip(outer, native_outer)),
        'inner_max_abs_error': max(abs(x-y) for a, b in zip(inner, native_inner)
                                   for x, y in zip(a, b)),
        'outer_max_abs_error': max(abs(x-y) for a, b in zip(outer, native_outer)
                                   for x, y in zip(a, b)),
        'node_count': len(inner),
    }
    # The API requires a fifth observation even when stage 4 is skipped.
    source = compliance_from_tests(initial_compliance(), before['total_mass'],
                                   *rings, rings[3], through_test=3)
    flat = tuple(value for row in source['matrix'] for value in row)
    native = struct.unpack_from('<36d', matrix_raw, 0x18)
    rows = [number(a, b) for a, b in zip(flat, native)]
    return dict(schema=1, kind='sport225_case3_source_native_compliance_prefix',
                source_lineage=list(lineage),
                native_manifest_sha256=sha(native_dir / 'manifest.json'),
                native_case3_matrix_sha256=sha(native_dir / 'case3_matrix.bin'),
                profile_source='geometry_from_tgm(model) with source libm authoring geometry; pinned native CRT atan/trig only in ring observer',
                geometry_comparison=geometry_comparison,
                source_rings=[dict(case=i, center=r.center, rotation=r.rotation)
                              for i, r in enumerate(rings)],
                source_compliance=source['matrix'],
                native_compliance=[list(native[i:i+6]) for i in range(0, 36, 6)],
                comparison=rows,
                exact_words=sum(row['exact'] for row in rows),
                max_abs_error=max(row['abs_error'] for row in rows))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case0', type=Path, default=DEFAULT_REPORTS[0])
    parser.add_argument('--case1', type=Path, default=DEFAULT_REPORTS[1])
    parser.add_argument('--case2', type=Path, default=DEFAULT_REPORTS[2])
    parser.add_argument('--case3', type=Path, required=True)
    parser.add_argument('--native', type=Path, default=NATIVE)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh comparison path required')
    report = compare((args.case0, args.case1, args.case2, args.case3),
                     args.native, args.tgm)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'exact_words': report['exact_words'],
                      'max_abs_error': report['max_abs_error']}))


if __name__ == '__main__':
    main()
