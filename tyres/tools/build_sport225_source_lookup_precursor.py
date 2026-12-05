"""Join 217 independently available source LookupV2 words without filling gaps.

Header 9..11 remain absent. This tool emits JSON with indexed values and
provenance; it intentionally cannot write a complete 220-double TGM record.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from build_sport225_source_structural_matrix import (
    DEFAULT_REPORTS, TGM, load_success)
from capture_source_sport_case2_entry import sha
from compare_sport_patch_raw_to_processed import _spans
from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_compliance import invert_compliance
from tyres.reconstruction.qsa_convergence import native_total_mass
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_lookup_profile_direction import lookup_profile_from_solved_state
from tyres.reconstruction.qsa_observers import observe_ring, ring_inertia, total_inertia
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.tgm_input import load_tgm, strict_numbers

MATRIX = ROOT / 'tyres/output/reconstruction/sport225-source-full6x6-matrix-20261205-v3.json'
NATIVE = ROOT / 'tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130'
CASE0 = DEFAULT_REPORTS[0]
TOTAL_WORDS = 220
MISSING = (9, 10, 11)


def rim_volume_from_tgm(model) -> float:
    sections = [section for section in model.sections
                if section.name == 'QuasiStaticAnalysis']
    if len(sections) != 1:
        raise ValueError('One QSA section required')
    values = [strict_numbers(field.raw_value) for field in sections[0].assignments
              if field.key == 'RimVolume']
    if len(values) != 1 or len(values[0]) != 1 or values[0][0] <= 0:
        raise ValueError('One positive TGM RimVolume required')
    return values[0][0]


def oracle_record(native_dir: Path, *, tgm_sha: str, exe_sha: str,
                  matrix_report: dict) -> tuple[tuple[float, ...], dict]:
    meta = json.loads((native_dir / 'matrix-ranges.json').read_text())
    manifest = json.loads((native_dir / 'manifest.json').read_text())
    raw = (native_dir / 'matrix.bin').read_bytes()
    ranges = meta['ranges']
    if (sha(native_dir / 'matrix.bin') != meta.get('sha256') or
            manifest['observation']['raw_sha256'] != meta['sha256'] or
            matrix_report['native_packet_sha256'] != meta['sha256'] or
            matrix_report['native_manifest_sha256'] != sha(native_dir / 'manifest.json') or
            meta.get('total_bytes') != len(raw) or meta.get('kind') != 'matrix' or
            meta.get('test_id') != 4 or meta.get('axis_counts') != [1, 1, 1] or
            manifest['tgm_sha256'] != tgm_sha or
            manifest['source_sha256'] != exe_sha or
            len({row['label'] for row in ranges}) != len(ranges) or
            [row['offset'] for row in ranges] !=
                [sum(prior['size'] for prior in ranges[:i])
                 for i in range(len(ranges))] or
            sum(row['size'] for row in ranges) != len(raw) or
            [row['size'] for row in ranges if row['label'] == 'lookup_record'] !=
                [TOTAL_WORDS * 8]):
        raise ValueError('Native lookup comparison packet identity/layout')
    record = struct.unpack('<220d', _spans(meta, raw)['lookup_record'])
    return record, manifest


def build(case0_report: Path, matrix_path: Path, native_dir: Path,
          tgm_path: Path) -> dict:
    model = load_tgm(tgm_path).require_valid()
    matrix_report = json.loads(matrix_path.read_text())
    if (matrix_report['schema'] != 1 or
            matrix_report['kind'] != 'sport225_independent_onepoint_structural_matrix' or
            matrix_report['tgm_sha256'] != model.sha256 or
            matrix_report['native_C_inverse_stored_exact_words'] != 12 or
            len(matrix_report['lineage']) != 5 or
            matrix_report['lineage'][0]['report_sha256'] != sha(case0_report)):
        raise ValueError('Source full-matrix report identity')
    with gzip.open(case0_report.with_suffix('.checkpoint') / 'state.json.gz', 'rt') as stream:
        source_case0_state = json.load(stream)
    source_mass = native_total_mass(source_case0_state['masses'])
    state, lineage = load_success(case0_report, 0, model.sha256,
                                  matrix_report['executable_sha256'],
                                  source_mass)
    if (lineage['checkpoint_manifest_sha256'] !=
            matrix_report['lineage'][0]['checkpoint_manifest_sha256'] or
            lineage['steps'] != matrix_report['lineage'][0]['steps']):
        raise ValueError('Source Case-0 checkpoint/matrix lineage')
    geometry = geometry_from_tgm(model)
    inner = tuple(node.inner for node in geometry)
    outer = tuple(node.outer for node in geometry)
    factors = tuple(_field(node, 'RingAndRim')[0] for node in model.nodes)
    positions, masses = state['positions'], state['masses']
    if (len(positions) != len(masses) or len(positions) != 11956 or
            not math.isfinite(source_mass) or source_mass <= 0 or
            struct.pack('<d', native_total_mass(masses)) !=
                struct.pack('<d', source_mass)):
        raise ValueError('Source Case-0 full mesh dimensions')
    ring = observe_ring(positions, masses, factors, inner, outer,
                        section_count=122, layer_count=2)
    inertia = total_inertia(positions, masses)
    ring_i = ring_inertia(positions, masses, factors,
                          section_count=122, layer_count=2)
    volume = air_volume(positions, [point[0] for point in inner],
                        section_count=122, layer_count=2,
                        rim_volume=rim_volume_from_tgm(model),
                        axisymmetric=True).volume
    header = (*inertia, ring.center[0], ring.rotation[0], *ring_i, volume)
    if len(header) != 9:
        raise ValueError('Source Case-0 header width')
    inverse = invert_compliance(matrix_report['source_compliance'])
    if (inverse['status'] != 'solved' or
            len(inverse['header12_23']) != 12 or
            any(struct.pack('<d', a) != struct.pack('<d', b)
                for a, b in zip(inverse['header12_23'],
                                matrix_report['source_inverse_header12']))):
        raise ValueError('Source C inverse does not reproduce matrix report')
    profile = lookup_profile_from_solved_state(
        positions, inner, outer, section_count=122, layer_count=2)
    if len(profile) != 196:
        raise ValueError('Source Case-0 profile must contain 196 doubles')
    values = {**{i: value for i, value in enumerate(header)},
              **{12+i: value for i, value in enumerate(inverse['header12_23'])},
              **{24+i: value for i, value in enumerate(profile)}}
    if len(values) != 217 or set(values) != set(range(TOTAL_WORDS)) - set(MISSING):
        raise ValueError('Lookup precursor index inventory')
    native, _ = oracle_record(native_dir, tgm_sha=model.sha256,
                              exe_sha=matrix_report['executable_sha256'],
                              matrix_report=matrix_report)
    origins = {**{i: 'source_case0_header_observer' for i in range(9)},
               **{i: 'source_6x6_compliance_inverse' for i in range(12, 24)},
               **{i: 'source_case0_lookup_profile' for i in range(24, 220)}}
    words = [dict(index=i, value=values[i], origin=origins[i],
                  native_oracle=native[i],
                  native_bitwise_equal=(struct.pack('<d', values[i]) ==
                                        struct.pack('<d', native[i])),
                  native_abs_error=abs(values[i]-native[i]))
             for i in sorted(values)]
    parts = {name: [row for row in words if lo <= row['index'] <= hi]
             for name, lo, hi in (('header0_8', 0, 8),
                                  ('inverse12_23', 12, 23),
                                  ('profile24_219', 24, 219))}
    return dict(schema=1, kind='sport225_lookup_v2_source_precursor',
                complete_record=False, total_record_words=TOTAL_WORDS,
                available_word_count=len(words), missing_indices=list(MISSING),
                missing_reason='Header 9..11 require source PatchV1 volume over seven cases',
                tgm_sha256=model.sha256,
                source_case0_report_sha256=sha(case0_report),
                source_case0_checkpoint_manifest_sha256=
                    lineage['checkpoint_manifest_sha256'],
                source_matrix_report_sha256=sha(matrix_path),
                source_matrix_builder_sha256=sha(ROOT / 'tyres/tools/build_sport225_source_structural_matrix.py'),
                source_profile_builder_sha256=sha(ROOT / 'tyres/reconstruction/qsa_lookup_profile_direction.py'),
                source_header_observer_sha256=sha(ROOT / 'tyres/reconstruction/qsa_observers.py'),
                native_oracle_manifest_sha256=sha(native_dir / 'manifest.json'),
                native_oracle_packet_sha256=sha(native_dir / 'matrix.bin'),
                initial_control_ancestry=matrix_report['initial_control_ancestry'],
                parts={name: dict(count=len(rows), exact_words=sum(r['native_bitwise_equal'] for r in rows),
                                  max_abs_error=max(r['native_abs_error'] for r in rows))
                       for name, rows in parts.items()},
                words=words)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case0', type=Path, default=CASE0)
    parser.add_argument('--matrix', type=Path, default=MATRIX)
    parser.add_argument('--native', type=Path, default=NATIVE)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh source precursor path required')
    result = build(args.case0, args.matrix, args.native, args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'available': result['available_word_count'],
                      'missing': result['missing_indices'],
                      'parts': result['parts']}))


if __name__ == '__main__':
    main()
