"""Derive Lookup header 9..11 only from completed source Patch tests.

Input is an explicit ordered manifest of source reports for cases 0..6 and
tests 0..9. Partial manifests produce an inventory, never fabricated words.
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

from build_sport225_source_lookup_precursor import rim_volume_from_tgm
from capture_source_sport_case2_entry import sha
from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_volume import (
    VolumeCase, fit_patch_volume, lookup_volume_coefficients,
    sum_contact_normal_force)
from tyres.reconstruction.tgm_input import load_tgm

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
PRECURSOR = ROOT / 'tyres/output/reconstruction/sport225-source-lookup-precursor217-20261205.json'
DISASSEMBLY = ROOT / 'references/rf2-reconstruction/qsa_volume_sources.json'
COUNT = 11956


def path_from_manifest(value: str) -> Path:
    path = Path(value)
    path = path if path.is_absolute() else ROOT / path
    path = path.resolve()
    if not path.is_relative_to(ROOT) or path.suffix != '.json':
        raise ValueError('Source report must be a workspace JSON path')
    return path


def source_sample(report_path: Path, *, case: int, test: int,
                  model, inner_x: tuple[float, ...], rim_volume: float) -> dict:
    report = json.loads(report_path.read_text())
    folder = report_path.with_suffix('.checkpoint')
    manifest_path = folder / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    provenance = report.get('provenance', {})
    if (report.get('case') != case or report.get('test') != test or
            report.get('complete') is not True or
            report.get('stopped') != 'converged_block' or
            report.get('steps', 0) % 100 != 0 or
            provenance.get('case') != case or provenance.get('test') != test or
            provenance.get('tgm_sha256') != model.sha256 or
            manifest.get('provenance') != provenance or
            sha(folder / 'state.json.gz') != manifest.get('state_sha256') or
            sha(folder / 'control.json') != manifest.get('control_sha256') or
            any(sha(ROOT / name) != digest
                for name, digest in provenance['source_files'].items()) or
            any(sha(ROOT / 'tyres/output/reconstruction/native' / name) != digest
                for name, digest in provenance['binary_sha256'].items())):
        raise ValueError(f'Unverified source Patch completion: {report_path}')
    with gzip.open(folder / 'state.json.gz', 'rt') as stream:
        state = json.load(stream)
    control = json.loads((folder / 'control.json').read_text())
    positions, masses, forces = (state[key] for key in
                                 ('positions', 'masses', 'forces'))
    contact = control['contact']
    if (len(positions) != len(masses) or len(masses) != len(forces) or
            len(forces) != len(contact) or len(contact) != COUNT or
            state['step_counter'] + 1 != report['steps'] or
            control['steps'] != report['steps']):
        raise ValueError(f'Source Patch checkpoint dimensions/step: {report_path}')
    mass = native_total_mass(masses)
    metric = completion_metric(forces, total_mass=mass,
                               full_state_count=COUNT, axisymmetric=False)
    if (not metric.complete or
            struct.pack('<d', metric.combined_error) !=
                struct.pack('<d', report['combined_error_n']) or
            struct.pack('<d', metric.threshold) !=
                struct.pack('<d', report['threshold_n'])):
        raise ValueError(f'Source Patch metric not reproduced: {report_path}')
    load = sum_contact_normal_force(contact)
    volume = air_volume(positions, inner_x, section_count=122,
                        layer_count=2, rim_volume=rim_volume).volume
    return dict(case=case, test=test, load_n=load, gas_volume_m3=volume,
                steps=report['steps'], residual_n=metric.combined_error,
                report_sha256=sha(report_path),
                checkpoint_manifest_sha256=sha(manifest_path),
                grid_sha256=provenance['grid_sha256'],
                grid_origin=provenance['grid_origin'],
                controls_origin=provenance['controls_origin'],
                history_origin=provenance['history_origin'])


def pin_disassembly() -> dict:
    evidence = json.loads(DISASSEMBLY.read_text())
    for row in evidence['files']:
        if sha(ROOT / row['path']) != row['sha256']:
            raise ValueError(f"Disassembly changed: {row['path']}")
    return {row['path']: row['sha256'] for row in evidence['files']}


def build(input_path: Path, *, tgm_path: Path = TGM,
          precursor_path: Path = PRECURSOR) -> dict:
    model = load_tgm(tgm_path).require_valid()
    precursor = json.loads(precursor_path.read_text())
    if (precursor.get('kind') != 'sport225_lookup_v2_source_precursor' or
            precursor.get('complete_record') is not False or
            precursor.get('missing_indices') != [9, 10, 11] or
            precursor.get('tgm_sha256') != model.sha256):
        raise ValueError('Source Lookup precursor identity/gap')
    header8_rows = [row for row in precursor['words'] if row['index'] == 8]
    if len(header8_rows) != 1 or header8_rows[0]['origin'] != 'source_case0_header_observer':
        raise ValueError('Source unloaded-volume header8')
    header8 = header8_rows[0]['value']
    geometry = geometry_from_tgm(model)
    inner_x = tuple(node.inner[0] for node in geometry)
    rim_volume = rim_volume_from_tgm(model)
    spec = json.loads(input_path.read_text())
    if (spec.get('schema') != 1 or
            spec.get('kind') != 'sport225_source_patch_volume_input' or
            not isinstance(spec.get('entries'), list)):
        raise ValueError('Explicit source Patch report manifest required')
    samples = {}
    seen = set()
    for row in spec['entries']:
        case, test = row['case'], row['test']
        if (type(case) is not int or type(test) is not int or
                not 0 <= case <= 6 or not 0 <= test <= 9 or
                (case, test) in seen):
            raise ValueError('Unique Patch case 0..6 / test 0..9 required')
        seen.add((case, test))
        path = path_from_manifest(row['report'])
        samples[(case, test)] = source_sample(
            path, case=case, test=test, model=model,
            inner_x=inner_x, rim_volume=rim_volume)
    grouped = {case: [samples[(case, test)] for test in range(10)
                      if (case, test) in samples] for case in range(7)}
    grid_hashes = {sample['grid_sha256'] for sample in samples.values()}
    if len(grid_hashes) > 1:
        raise ValueError('Patch samples mix structural-grid lineages')
    fits = {}
    for case, rows in grouped.items():
        if len(rows) == 10:
            grids = {row['grid_sha256'] for row in rows}
            if len(grids) != 1:
                raise ValueError(f'Patch case {case} mixes structural grids')
            fit = fit_patch_volume(tuple((row['load_n'], row['gas_volume_m3'])
                                   for row in rows))
            fits[case] = dict(coefficients=fit['patch_r10_13'],
                              fallback=fit['fallback'],
                              selected_tests=list(fit['sample_indices']),
                              cubic_status=fit['solve'].status,
                              pivot_rows=list(fit['solve'].pivot_rows),
                              source_grid_sha256=next(iter(grids)))
    missing = {str(case): [test for test in range(10)
                           if (case, test) not in samples] for case in range(7)}
    result = dict(schema=1, kind='sport225_source_patch_volume_header9_11',
                  input_manifest_sha256=sha(input_path),
                  source_precursor_sha256=sha(precursor_path),
                  source_header8_m3=header8,
                  tgm_sha256=model.sha256,
                  disassembly_sources=pin_disassembly(),
                  producer_sha256=sha(Path(__file__)),
                  independent_variable='summed contact normal force [N]',
                  dependent_variable='gas volume [m^3]',
                  sample_indices_for_cubic=[0, 2, 4, 6],
                  quadratic_fallback_endpoint_tests=[0, 9],
                  samples=[samples[key] for key in sorted(samples)],
                  source_only_ancestry=all(
                      row[name] == 'source' for row in samples.values()
                      for name in ('grid_origin', 'controls_origin', 'history_origin'))
                      if samples else None,
                  structural_grid_sha256=next(iter(grid_hashes)) if grid_hashes else None,
                  completed_case_fits={str(k): v for k, v in fits.items()},
                  missing_tests_by_case=missing,
                  missing_cases=[case for case in range(7) if case not in fits],
                  header9_11=None,
                  complete=False)
    if len(fits) == 7:
        axes = tuple(model.axes[key] for key in
                     ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
        if any(len(axis) != 1 for axis in axes):
            raise ValueError('This producer is pinned to one-point Sport225 axes')
        query = tuple(axis[0] for axis in axes)
        cases = tuple(VolumeCase(*query, fits[case]['coefficients'])
                      for case in range(7))
        try:
            blended = lookup_volume_coefficients(cases, query, header8)
        except (ZeroDivisionError, ValueError) as error:
            result['blocked_condition'] = (
                'Seven completed cases exist, but one-point duplicate axis '
                f'coordinates make the active native blend branch unresolved: {error}')
        else:
            result['header9_11'] = list(blended['header8_11'][1:])
            result['complete'] = True
            result['blend'] = blended
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--precursor', type=Path, default=PRECURSOR)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh volume report required')
    report = build(args.input, tgm_path=args.tgm,
                   precursor_path=args.precursor)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'samples': len(report['samples']),
                      'complete_cases': list(report['completed_case_fits']),
                      'missing_cases': report['missing_cases'],
                      'header9_11': report['header9_11'],
                      'blocked_condition': report.get('blocked_condition')}))


if __name__ == '__main__':
    main()
