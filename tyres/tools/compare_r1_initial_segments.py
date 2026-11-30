"""Regenerate initial aabd70 input segments from the R1 TGM and idle query."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools"), str(ROOT / "tyres/reconstruction")]

from capture_initial_segment_bvh import R1_SHA, ANALYSIS_SHA, validate
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from lookup_query import AXIS_ORDER, query_lookup, R1_BOUNDARY_POLICY
from runtime_table import samples_from_geometry, build_runtime_table
from tgm_container_schema import inspect
from tgm_input import load_tgm, strict_numbers
from tyres.reconstruction.runtime_initial_segments import initial_angle_pairs, initial_segments
from verify_runtime_angle_table import TWO_PI_VA, INV_72_VA, pe_double


def _field(model, section: str, name: str, count: int | None = None):
    values = [a for group in model.sections if group.name == section
              for a in group.assignments if a.key == name]
    if len(values) != 1:
        raise ValueError(f"Unique {section}/{name} source field required")
    raw = values[0].raw_value
    return strict_numbers(raw, count if count != 1 or raw.startswith('(') else None)


def _source_query(tgm: Path, query: tuple[float, float, float]):
    model = load_tgm(tgm).require_valid()
    schema = inspect(tgm)
    if not schema['lookup']['length_matches'] or len(model.nodes) != schema['lookup']['nodes']:
        raise ValueError("R1 source lookup/geometry inconsistency")
    geometry = [tuple(node.geometry[:2]) for node in model.nodes]
    camber = _field(model, 'QuasiStaticAnalysis', 'RealtimeCamberLimit', 1)[0]
    samples = samples_from_geometry(geometry, (camber * math.pi) / 180)
    size = _field(model, 'Realtime', 'SizeMultiplier', 2)
    inertia = _field(model, 'Realtime', 'MassInertiaMultiplier', 4)
    overrides = [a for group in model.sections if group.name == 'Realtime'
                 for a in group.assignments if a.key == 'TemporaryRingMassInertia']
    if len(overrides) > 1:
        raise ValueError("Duplicate TemporaryRingMassInertia")
    options = dict(coordinate_scales=size, inertia_multipliers=inertia[1:])
    if overrides:
        override = strict_numbers(overrides[0].raw_value, 4)
        if all(v > 0 for v in override[1:]):
            options.update(inertia_override=override[1:],
                           source_inertia=_field(model, 'QuasiStaticAnalysis', 'RingInertiaStandard', 3),
                           source_header012=_field(model, 'QuasiStaticAnalysis', 'TotalInertiaStandard', 3))
    table = build_runtime_table(schema['lookup']['records'], samples, **options)
    document = dict(schema_version=1, status='partial_reconstruction',
                    source_sha256=model.sha256, axes=model.axes,
                    axis_order=AXIS_ORDER, table=table)
    return query_lookup(document, query, boundary_policy=R1_BOUNDARY_POLICY), model


def compare(directory: Path, tgm: Path, analysis: Path) -> dict:
    directory, tgm, analysis = Path(directory), Path(tgm), Path(analysis)
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    before = json.loads((directory / 'before.json').read_text(encoding='utf-8'))
    after = json.loads((directory / 'after.json').read_text(encoding='utf-8'))
    if (hashlib.sha256(tgm.read_bytes()).hexdigest() != R1_SHA or
            hashlib.sha256(analysis.read_bytes()).hexdigest() != ANALYSIS_SHA or
            manifest['source_sha256'] != EXPECTED_SOURCE or manifest['tgm_sha256'] != R1_SHA or
            manifest['analysis_sha256'] != ANALYSIS_SHA or
            any(state['source_sha256'] != EXPECTED_SOURCE or state['tgm_sha256'] != R1_SHA
                for state in (before, after))):
        raise ValueError("Native/source executable or TGM identity mismatch")
    config = manifest['configuration']
    observation = validate(directory, config['runtime'], config['container'], config['base'])
    if observation['raw_sha256'] != manifest['raw_sha256']:
        raise ValueError("Native segment packet identity mismatch")
    if before['runtime_contacts']['runtime'] != config['runtime'] or after['runtime_contacts']['runtime'] != config['runtime']:
        raise ValueError("Runtime allocation changed across capture")
    settings = before['settings_f64']
    query = (settings['0x48'] - settings['0x38'], settings['0x60'], settings['0x68'])
    source_lookup, model = _source_query(tgm, query)
    source_depth = _field(model, 'Realtime', 'BristleLength', 1)[0]
    pe = analysis.read_bytes()
    two_pi, inverse_72 = pe_double(pe, TWO_PI_VA), pe_double(pe, INV_72_VA)
    angles = initial_angle_pairs(two_pi, inverse_72)
    predicted = initial_segments(source_lookup['node7'], source_depth, angles)
    raw = (directory / 'entry.bin').read_bytes()
    meta = json.loads((directory / 'entry-ranges.json').read_text(encoding='utf-8'))
    segment_range = next(row for row in meta['ranges'] if row['label'] == 'initial_segments')
    native = raw[segment_range['offset']:segment_range['offset'] + segment_range['size']]
    predicted_bytes = b''.join(struct.pack('<6d', *row) for row in predicted)
    first = None
    exact = 0
    for index in range(3024):
        expected, observed = predicted_bytes[index*8:index*8+8], native[index*8:index*8+8]
        if expected == observed:
            exact += 1
        elif first is None:
            first = dict(segment=index//6, component=index%6,
                         predicted=struct.unpack('<d', expected)[0], native=struct.unpack('<d', observed)[0],
                         predicted_bits=expected.hex(), native_bits=observed.hex())
    snapshot_node7 = before['runtime_contacts']['runtime52'][24:52]
    source_node7 = [value for row in source_lookup['node7'] for value in row]
    profile_snapshot_exact = sum(struct.pack('<f', a) == struct.pack('<f', b)
                                 for a, b in zip(source_node7, snapshot_node7))
    return dict(status='exact' if first is None else 'divergent',
                exact_components=exact, compared_components=3024,
                predicted_segment_sha256=hashlib.sha256(predicted_bytes).hexdigest(),
                native_segment_sha256=hashlib.sha256(native).hexdigest(),
                first_divergence=first, profile_snapshot_exact=profile_snapshot_exact,
                profile_snapshot_fields=28, source_query=source_lookup['inputs'],
                source_bristle_length_m=source_depth,
                native_raw_sha256=observation['raw_sha256'],
                tgm_sha256=R1_SHA, executable_sha256=EXPECTED_SOURCE,
                analysis_sha256=ANALYSIS_SHA,
                limitation=('One initial R1 load. Query comes from the bracketing idle QSA snapshot; '
                            'the aabd70 hook did not capture its loader call arguments or Runtime+1080. '
                            'The 504 input segments are reconstructed, not the BVH builder or later contact state.'))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--analysis', type=Path,
                        default=ROOT / 'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    result = compare(args.capture, args.tgm, args.analysis)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('status', 'exact_components', 'compared_components', 'first_divergence')}))


if __name__ == '__main__':
    main()
