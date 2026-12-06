"""Reduce a completed fresh-source Patch checkpoint to one encoder input."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.native_calculated_output import (
    CalculatedTgmEncoder, Completed, SolvedPatch, SolvedPoint,
)
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_native_crt_atan import load_atan_table
from tyres.reconstruction.qsa_native_crt_atan_small import atan2_observed
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.reconstruction.qsa_patch_case_producer import SolvedPatchTest, produce_patch_case
from tyres.reconstruction.qsa_patch_force_defaults_v2 import patch_test_forces_v2
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_patch_test_record import patch_test_summary
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.tools.tyre_build_patch_start import completed_predecessor
from tyres.tools.tyre_build_patch_warm import terminal
from tyres.tools.tyre_build_patch_resident_runner import preflight_parent, workspace_identity
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary


PE = Path('C:/Program Files (x86)/Steam/steamapps/common/rFactor 2/Bin64/rFactor2 Mod Mode.exe')
PE_SHA = '0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460'
AXES = ('GaugePressure', 'CarcassTemperature', 'RotationSquared')
TESTS_PER_CASE = 10
PATCH_CASES = 11


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observe(model, prepared, settings, sweep, state, controls, report, *, atan2_fn, summary_fn=None):
    case = report['case']
    test = report['test']
    positions, contact = state['positions'], controls['contact']
    normal = tuple(settings['plane_normal'])
    plane = sweep['plane_heights_m'][test]
    if normal != (0., 1., 0.) or state['plane_offset'] != plane or report['planeOffsetM'] != plane:
        raise ValueError('Verified Y-up source plane required')

    mesh = prepared.assembly_inputs
    inner, outer = mesh['inner_geometry'], mesh['outer_geometry']
    sections, layers, nodes = mesh['sections'], mesh['layers'], len(inner)
    factors = tuple(_field(node, 'RingAndRim')[0] for node in model.nodes)
    gas = settings['gas']
    summarize = patch_test_summary if summary_fn is None else summary_fn
    summary = summarize(positions=positions, masses=state['masses'],
        contact_loads=contact, profile_factors=factors, inner_geometry=inner,
        outer_geometry=outer, section_count=sections, layer_count=layers,
        pressure_pa=gas['pressure_pa'], outer_pressure_pa=settings['outer_pressure_pa'],
        carcass_temperature_k=settings['carcass_temperature_k'],
        angular_speed_rad_s=settings['angular_speed_rad_s'], rim_volume_m3=gas['rim_volume'],
        completed=True, atan2_fn=atan2_fn, sin_cos_fn=sin_cos)
    header = list(summary.header_first16)
    if case >= 7:
        force = tuple(state['patch_force'])
        lateral, longitudinal = patch_test_forces_v2(model)
        expected = ((-lateral, 0.), (lateral, 0.), (0., -longitudinal), (0., longitudinal))[case - 7]
        if (force != expected or tuple(settings['patch_force']) != expected
                or settings['target_x'] != 0. or settings['target_z'] != 0.
                or mesh['target_x'] != 0. or mesh['target_z'] != 0.):
            raise ValueError('Expected source-derived fixed signed Patch force')
        header[7:9] = force
    outer_slots = tuple((((sections - 6 + c) % sections) * layers + layers - 1) * nodes
                        for c in range(13))
    result = SolvedPatchTest(
        prepared_coordinate=tuple(tuple(row) for row in sweep['prepared_penetrations_m'][test]),
        solved_positions=tuple(tuple(positions[slot+n] for slot in outer_slots) for n in range(nodes)),
        contact_loads=tuple(tuple(contact[slot+n] for slot in outer_slots) for n in range(nodes)),
        plane_height=plane, plane_normal=normal, header_first16=tuple(header),
        load_volume=summary.load_volume, completed=True)
    completion = report['completion']
    return result, Completed(report['patchSteps'], completion['combined_error'], completion['threshold'])


def patch_chain(latest):
    """Follow the immediate predecessors back to the verified MID/Test0."""
    outputs = []
    path = latest.resolve(strict=True)
    while True:
        report = json.loads(path.read_text())
        case, test = report.get('case'), report.get('test')
        if (type(case) is not int or not 0 <= case < PATCH_CASES
                or type(test) is not int or not 0 <= test < TESTS_PER_CASE):
            raise ValueError('Patch report has an invalid native test index')
        if outputs and outputs[-1][1]['case'] * TESTS_PER_CASE + outputs[-1][1]['test'] != (
                case * TESTS_PER_CASE + test + 1):
            raise ValueError('Patch predecessor chain must be physically consecutive')
        outputs.append((path, report))
        if (case, test) == (0, 0):
            return tuple(reversed(outputs))
        previous = report['provenance']
        path = Path(previous['previousReport']).resolve(strict=True)
        if sha(path) != previous['previousReportSha256']:
            raise ValueError('Patch report predecessor hash mismatch')


def collect(structural, tgm, chain, *, executable=PE):
    if sha(executable) != PE_SHA:
        raise ValueError('The verified Mod Mode CRT table source is required')
    model, profile, base, _, lineage, physics = completed_predecessor(structural, tgm)
    expected_profile_sha = hashlib.sha256(struct.pack(f'<{len(profile)}d', *profile)).hexdigest()
    atan = load_atan_table(executable)
    geometry = geometry_from_tgm(model)
    reference_outer = tuple(tuple(node.outer[:2]) for node in geometry)
    observed, patches = [], []
    tests, completions = [], []
    previous_manifest = None
    mid_step = None
    workspace_ids = {}
    for path, report in chain:
        case, test = report['case'], report['test']
        provenance = report['provenance']
        if (provenance.get('structural_lineage') != lineage or provenance.get('structural_physics') != physics
                or provenance.get('profile_sha256') != expected_profile_sha
                or provenance.get('previousManifestSha256') != previous_manifest):
            raise ValueError('Patch profile or predecessor lineage differs')
        workspace = provenance.get('resident_workspace')
        if workspace is not None:
            library = workspace['libraryPath']
            if library not in workspace_ids:
                workspace_ids[library] = workspace_identity(PatchWorkspaceLibrary(library))
            preflight_parent(path, workspace_ids[library])
        elif report.get('executionEngine') == 'resident':
            raise ValueError('Resident Patch checkpoint is missing workspace identity')
        report, state, controls, previous_manifest = terminal(path, model=model,
            profile_sha=expected_profile_sha, lineage=lineage, physics=physics)
        if test == 0:
            prepare = prepare_fixed_force_patch_source_test if case >= 7 else prepare_patch_source_test
            prepared, settings, sweep = prepare(model, base, structural_records=[profile],
                case=case, test=0, normal=(0., 1., 0.))
            tests, completions = [], []
        if mid_step is None:
            mid_step = sweep['nominal_deflection_step_m']
        if (report.get('midDeflectionStepM', report['nominalDeflectionStepM']) != mid_step
                or report['nominalDeflectionStepM'] != sweep['nominal_deflection_step_m']):
            raise ValueError('Patch plane spacing differs from the verified source sweep')
        test_record, completion = observe(
            model, prepared, settings, sweep, state, controls, report,
            atan2_fn=lambda y, x: atan2_observed(y, x, atan))
        tests.append(test_record)
        completions.append(completion)
        observed.append(dict(case=case,test=test,completion=asdict(completion),
            checkpoint_manifest_sha256=previous_manifest,patch_report_sha256=sha(path),
            header_first16=test_record.header_first16,load_volume=test_record.load_volume,
            plane_height_m=test_record.plane_height))
        if len(tests) == TESTS_PER_CASE:
            reduced = produce_patch_case(tests, reference_outer,
                sections=prepared.assembly_inputs['sections'], deflection_step=mid_step)
            patches.append(SolvedPatch(case, mid_step, tuple(reduced['patch_r16']),
                tuple(reduced['patch_d13_f32']),
                tuple(record.load_volume for record in tests), tuple(completions)))
    return model, profile, observed, patches


def _structure_step_counts(structural, counted_structure, structural_chain):
    final = json.loads(structural.read_text())
    counts = {}
    if counted_structure is not None:
        counted = json.loads(counted_structure.read_text())
        for key in ('status','sourceSha256','structuralSteps','stateDigest','completedTests','structuralReduction'):
            if counted.get(key) != final.get(key):
                raise ValueError(f'Independent structural result differs in {key}')
        reports = (counted,)
    elif structural_chain:
        if structural_chain[-1].resolve() != structural.resolve():
            raise ValueError('Structural segment chain does not end at the Patch ancestor')
        reports = tuple(json.loads(path.read_text()) for path in structural_chain)
        previous_manifest = None
        for report in reports:
            if (report.get('sourceSha256') != final['sourceSha256']
                    or report.get('resumedFromManifestSha256') != previous_manifest):
                raise ValueError('Structural step-count chain has different physical ancestry')
            previous_manifest = sha(Path(report['checkpointDirectory']) / 'manifest.json')
    else:
        reports = (final,)
    for report in reports:
        for event in report.get('trace', ()):
            if (event.get('completion') or {}).get('complete'):
                counts[event['testIndex']] = event['caseSteps']
    ordered = [row.get('steps', counts.get(index)) for index, row in enumerate(final['completedTests'])]
    if (any(type(steps) is not int or steps <= 0 for steps in ordered)
            or sum(ordered) != final['structuralSteps']):
        raise ValueError('Calculated export requires five observed structural completion step counts')
    return final, ordered


def export(structural, tgm, latest, out, *, library=None, counted_structure=None, structural_chain=(),
           executable=PE, allow_singleton_diagnostic=False):
    chain = patch_chain(latest)
    if library is not None and len(chain) != PATCH_CASES * TESTS_PER_CASE:
        raise ValueError('All 110 actual Patch tests are required before calculated export')
    model, profile, observed, patches = collect(structural, tgm, chain, executable=executable)
    if library is not None:
        structure, counts = _structure_step_counts(structural, counted_structure, structural_chain)
        tests = structure['completedTests']
        point = SolvedPoint(tuple(model.axes[axis][0] for axis in AXES),
            tuple(tests[0]['header0_11'][:9]), tuple(profile),
            tuple((tuple(row['ring']['center']),tuple(row['ring']['rotation'])) for row in tests),
            tuple(Completed(steps, row['completion']['combined_error'], row['completion']['threshold'])
                  for steps,row in zip(counts,tests,strict=True)))
        reference = initialize_source(model)
        output = CalculatedTgmEncoder(library, archived_source=tgm).render(tgm.read_bytes(), [point], patches,
            reference_positions=reference['positions'], masses=reference['masses'],
            ring_factors=tuple(_field(node,'RingAndRim')[0] for node in model.nodes),
            allow_singleton_diagnostic=allow_singleton_diagnostic)
    else:
        output = None
    out.mkdir(parents=True, exist_ok=False)
    summary = dict(schema=1,source_only=True,tgm_sha256=model.sha256,
                   structural_report_sha256=sha(structural),completed_patch_tests=len(observed),
                   completed_patch_cases=len(patches),runtime_ready=output is not None and not output.diagnostic_only,
                   tests=observed)
    if counted_structure is not None and output is not None:
        summary['counted_structural_report_sha256'] = sha(counted_structure)
    for patch in patches:
        (out / f'patch-{patch.case:02d}-r.f64le').write_bytes(struct.pack('<16d', *patch.r))
        (out / f'patch-{patch.case:02d}-d.f32le').write_bytes(struct.pack(f'<{len(patch.d)}f', *patch.d))
    if output is not None:
        path = out / ('calculated-diagnostic.tgm' if output.diagnostic_only else 'calculated.tgm')
        path.write_bytes(output.tgm)
        summary.update(calculated_tgm=path.name, calculated_sha256=sha(path),
                       diagnostic_only=output.diagnostic_only,axes=output.axes,
                       standard_properties=output.standard_properties)
        if output.runtime52_f32le is not None:
            (out / 'runtime52.f32le').write_bytes(output.runtime52_f32le)
    (out / 'observations.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--structural', required=True, type=Path)
    parser.add_argument('--tgm', required=True, type=Path)
    parser.add_argument('--patch', required=True, type=Path)
    parser.add_argument('--executable', type=Path, default=PE)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--library', type=Path, help='Encode after all 110 converged Patch inputs are present')
    parser.add_argument('--counted-structure', type=Path, help='Independent identical structural run with all five step counts')
    parser.add_argument('--allow-singleton-diagnostic', action='store_true')
    args = parser.parse_args()
    report = export(args.structural,args.tgm,args.patch,args.out,library=args.library,
        counted_structure=args.counted_structure,executable=args.executable,
        allow_singleton_diagnostic=args.allow_singleton_diagnostic)
    print(json.dumps({key:report[key] for key in ('completed_patch_tests','completed_patch_cases','runtime_ready')}))


if __name__ == '__main__':
    main()
