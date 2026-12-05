"""Pin independent R/D word witnesses before eleven cases are concatenated.

Partial mode is a development check only. Full mode requires the actual-110
export specification and revalidates its completed source manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from build_sport225_patch_warm_all_actual_v8_manifest import validate_manifest
from tgm_container_writer import PATCH_NAMES

KIND = 'sport225_source_bundle_index_witness_v1'
POLICY = 'native_patch_position_cache_v1'
D_SHAPE = (49, 12, 13)
D_WORDS = math.prod(D_SHAPE)


def _path(value: str | Path) -> Path:
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('Witness source outside workspace')
    return path


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _word(data: bytes, index: int, width: int) -> dict:
    bits = struct.unpack_from('<I' if width == 4 else '<Q', data, index * width)[0]
    value = struct.unpack_from('<f' if width == 4 else '<d', data, index * width)[0]
    if not math.isfinite(value) or value == 0.:
        raise ValueError('A physical witness must be finite and nonzero')
    return dict(flat_index_zero_based=index, bits=f'0x{bits:0{width*2}x}', value=value)


def _d_index(node: int, depth: int, circ: int) -> int:
    return (node * 12 + depth) * 13 + circ


def _d_witness(data: bytes, node: int, depth: int, circ: int) -> dict:
    result = _word(data, _d_index(node, depth, circ), 4)
    result.update(node_zero_based=node, depth_zero_based=depth,
                  circumferential_zero_based=circ, unit='Pa')
    return result


def _d_locations(data: bytes, case: int) -> list[tuple[int, int, int]]:
    # Two shared anchors test the case axis; two case-specific addresses test
    # node/depth/circ strides even where singleton cases have identical bytes.
    preferred = [(24, 4, 6), (24, 8, 6),
                 (18 + case, 5 + case % 6, 4 + case % 5),
                 (30 - case, 9 - case % 6, 8 - case % 5)]
    candidates = preferred + [(n, dep, circ) for dep in range(4, 12)
                               for n in range(18, 31) for circ in range(4, 9)]
    selected = []
    for location in candidates:
        if location in selected:
            continue
        index = _d_index(*location)
        value = struct.unpack_from('<f', data, index * 4)[0]
        if math.isfinite(value) and value != 0.:
            selected.append(location)
        if len(selected) == 4:
            return selected
    raise ValueError('Four nonzero tread witnesses unavailable')


def build(cases: list[tuple[int, Path]], *, spec_path: Path | None = None) -> dict:
    if not cases or len(cases) > 11 or [case for case, _ in cases] != list(range(len(cases))):
        raise ValueError('Contiguous actual cases starting at Case0 required')
    full = spec_path is not None
    actual = None
    spec_sha = None
    if full:
        if len(cases) != 11:
            raise ValueError('Full witness requires all eleven source cases')
        spec_path = _path(spec_path)
        spec_raw = spec_path.read_bytes()
        spec = json.loads(spec_raw)
        if (spec.get('schema'), spec.get('kind')) != (1, 'sport225_source_actual_export_input'):
            raise ValueError('Final actual-110 export specification required')
        if [(row['case'], _path(row['folder'])) for row in spec['cases']] != cases:
            raise ValueError('Witness case directories differ from export specification')
        actual_path = _path(spec['actual_manifest'])
        if _sha(actual_path.read_bytes()) != spec['actual_manifest_sha256']:
            raise ValueError('Actual manifest SHA differs')
        actual = validate_manifest(actual_path, required_cases=range(11))
        if (actual.get('actual_integrated_fit_tests') != 110 or
                actual.get('derived_cases') != [] or
                actual.get('initial_position_policy') != POLICY):
            raise ValueError('110 actual tests without derived cases required')
        spec_sha = _sha(spec_raw)
    rows = []
    for case, folder in cases:
        folder = _path(folder)
        report_raw = (folder / 'report.json').read_bytes()
        report = json.loads(report_raw)
        expected = ('sport225_source_patch_case_warm_v7' if case <= 1 else
                    'sport225_source_patch_case_warm_actual_v8')
        if (report.get('case') != case or report.get('kind') != expected or
                report.get('complete') is not True or
                report.get('actual_source_integrations') != 10 or
                report.get('initial_position_policy') != POLICY or
                len(report.get('test_proof', [])) != (9 if case == 0 else 10)):
            raise ValueError(f'Case{case} is not a complete actual warm source wrapper')
        if full:
            if _sha(report_raw) != spec['cases'][case]['report_sha256']:
                raise ValueError('Witness wrapper digest differs from export spec')
            observed = actual['inventory'][str(case)]['observed_rows']
            keys = ('test', 'report_sha256', 'checkpoint_manifest_sha256',
                    'entry_manifest_sha256', 'selected_positions_sha256', 'position_branch')
            proof = [{key: row[key] for key in keys} for row in observed
                     if not (case == 0 and row['test'] == 0)]
            if report['test_proof'] != proof:
                raise ValueError('Witness wrapper does not match actual test proofs')
        r = (folder / 'patch-r16.f64le').read_bytes()
        d = (folder / 'patch-d49x12x13.f32le').read_bytes()
        if (len(r) != 16 * 8 or len(d) != D_WORDS * 4 or
                _sha(r) != report['patch_r_sha256'] or
                _sha(d) != report['patch_d_sha256']):
            raise ValueError('Individual R/D bytes or SHA differ')
        r_indices = [0, 10, 15]
        unique = next((i for i in [1 + case % 15, 14, 6, 2, 3]
                       if i not in r_indices and
                       struct.unpack_from('<d', r, i * 8)[0] != 0.), None)
        if unique is None:
            raise ValueError('Case-specific nonzero R witness unavailable')
        r_indices.append(unique)
        rows.append(dict(case=case, name=PATCH_NAMES[case],
            wrapper_folder=str(folder), wrapper_report_sha256=_sha(report_raw),
            patch_r_sha256=_sha(r), patch_d_sha256=_sha(d),
            patch_r=[dict(index_zero_based=i, **_word(r, i, 8), unit='R mixed')
                     for i in r_indices],
            patch_d=[_d_witness(d, *location) for location in
                     _d_locations(d, case)]))
    return dict(schema=1, kind=KIND, diagnostic_only=True,
        full_actual_110_proof=full, fixture_only=False,
        actual_integrated_fit_tests=110 if full else len(cases) * 10,
        case_count=len(cases), case_names=[PATCH_NAMES[i] for i, _ in cases],
        d_shape=list(D_SHAPE), d_order='C-order case,node,depth,circ',
        r_shape=[11, 16], index_base=0, cases=rows,
        export_spec=str(spec_path) if full else None,
        export_spec_sha256=spec_sha,
        actual_manifest_sha256=spec['actual_manifest_sha256'] if full else None,
        producer_sha256=_sha(Path(__file__).read_bytes()),
        limitation=('All eleven actual cases, with real test proofs' if full else
                    'Partial development witnesses only; no full-110 or bundle claim'))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--spec', type=Path)
    group.add_argument('--case', action='append', metavar='INDEX=FOLDER')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh witness JSON required')
    if args.spec:
        spec = json.loads(_path(args.spec).read_text())
        cases = [(row['case'], _path(row['folder'])) for row in spec['cases']]
    else:
        cases = [(int(value.split('=', 1)[0]), _path(value.split('=', 1)[1]))
                 for value in args.case]
    result = build(cases, spec_path=args.spec)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
                      ('case_count', 'full_actual_110_proof', 'actual_integrated_fit_tests')}))


if __name__ == '__main__':
    main()
