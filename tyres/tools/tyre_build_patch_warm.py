"""Genuine fresh-source Patch successors with native terminal-position history.

No native-seeded entries/certificates or unconverged predecessors are admitted.
Each bounded call computes one next test and retains its own resumable state.
"""
import argparse
from dataclasses import asdict, replace
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.tools.tyre_build_backend import NATIVE, sha
from tyres.tools.tyre_build_patch_start import completed_predecessor, advance_prepared
from tyres.tools.tyre_build_cli import write_report
from tyres.tools.tyre_build_provenance import matches_singleton_patch_sources, singleton_patch_checkpoint_provenance
from tyres.tools.patch_contact_checkpoint_v6 import load, save
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_patch_warm_start_v1 import (
    PatchPositionCache, patch_auto_id, select_patch_start_positions)


def source_map(warm):
    tools = ['tyre_build_patch_start.py', 'patch_contact_checkpoint_v6.py']
    reconstruction = ['qsa_patch_source_setup.py', 'qsa_patch_structural_grid.py',
        'qsa_patch_plane_prepare.py', 'qsa_patch_warm_start_v1.py', 'qsa_fast_patch_block_v7.py']
    if warm:
        tools.append('tyre_build_patch_warm.py')
        reconstruction += ['qsa_patch_source_setup_v2.py', 'qsa_patch_force_defaults_v2.py']
    return {**{name:sha(ROOT/'tyres/tools'/name) for name in tools},
            **{name:sha(ROOT/'tyres/reconstruction'/name) for name in reconstruction}}


def terminal(path, *, model, profile_sha, lineage, physics):
    path = Path(path).resolve()
    report = json.loads(path.read_text())
    kind = report.get('kind')
    case, test, steps = report.get('case'), report.get('test'), report.get('patchSteps')
    if (kind not in ('fresh_structure_first_patch', 'fresh_patch_warm') or
            report.get('sourceOnly') is not True or report.get('nativeSolvedInputUsed') is not False or
            report.get('complete') is not True or report.get('stopped') != 'converged_block' or
            type(case) is not int or case not in range(11) or type(test) is not int or test not in range(10) or
            type(steps) is not int or not 1 <= steps <= 60000 or steps % 100):
        raise ValueError('A genuinely converged source-only Patch predecessor is required')
    provenance = report['provenance']
    if (provenance.get('origin') != 'fresh_tgm_source' or provenance.get('tgm_sha256') != model.sha256 or
            provenance.get('structural_lineage') != lineage or provenance.get('structural_physics') != physics or
            provenance.get('profile_sha256') != profile_sha or
            not matches_singleton_patch_sources(provenance.get('source_files'), source_map(kind == 'fresh_patch_warm')) or
            provenance.get('block_binary_sha256') != sha(NATIVE/'rf2_qsa_fast_block_v4.dll') or
            provenance.get('block_manifest_sha256') != sha(NATIVE/'rf2_qsa_fast_block_v4.build.json') or
            provenance.get('case') != case or provenance.get('test') != test or
            provenance.get('getters_per_block') != 2):
        raise ValueError('Patch predecessor source/physics/lineage changed')
    folder = Path(report['stateCheckpoint'])
    manifest = json.loads((folder/'manifest.json').read_text())
    if (manifest.get('schema') != 1 or manifest.get('provenance') != provenance or
            manifest.get('state_sha256') != sha(folder/'state.json.gz') or
            manifest.get('control_sha256') != sha(folder/'control.json')):
        raise ValueError('Patch predecessor checkpoint integrity mismatch')
    state = json.loads(gzip.decompress((folder/'state.json.gz').read_bytes()))
    controls = json.loads((folder/'control.json').read_text())
    if (state.get('schema_version') != 1 or state.get('kind') != 'dynamic_qsa_checkpoint' or
            state.get('observation_mode') != 'patch_contact' or state.get('source_sha256') != model.sha256 or
            state.get('iteration') != steps or state.get('step_counter') != steps-1 or controls.get('steps') != steps or
            controls.get('adaptive_history') != report['adaptiveHistory'] or
            len(state['positions']) != len(state['masses']) or len(controls['contact']) != len(state['positions']) or
            any(type(state[k]) not in (int,float) or not math.isfinite(state[k]) or not 0 <= state[k] <= 1 for k in ('ramp','damping'))):
        raise ValueError('Patch terminal controller/state mismatch')
    expected_settings_sha = hashlib.sha256(json.dumps(provenance,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    if state.get('settings_sha256') != expected_settings_sha:
        raise ValueError('Patch terminal numerical settings identity differs')
    metric = completion_metric(state['forces'],total_mass=native_total_mass(state['masses']),
        full_state_count=len(state['positions']),axisymmetric=False)
    if not metric.complete or report.get('completion') != asdict(metric):
        raise ValueError('Patch claimed completion does not match terminal forces')
    return report, state, controls, sha(folder/'manifest.json')


def prepare_successor(*, structural_result, tgm, previous_report):
    model, profile, base, _, lineage, physics = completed_predecessor(structural_result,tgm)
    profile_bytes = struct.pack(f'<{len(profile)}d',*profile)
    profile_sha = hashlib.sha256(profile_bytes).hexdigest()
    previous_report = Path(previous_report).resolve()
    previous, state, controls, previous_manifest = terminal(previous_report,
        model=model,profile_sha=profile_sha,lineage=lineage,physics=physics)
    case,test = previous['case'],previous['test']
    next_case,next_test = (case+1,0) if test==9 else (case,test+1)
    if next_case>10:
        raise ValueError('Patch10/Test9 has no successor')
    base = {**base,'ramp':state['ramp'],'damping':state['damping']}
    history = AdaptiveHistory(**controls['adaptive_history'])
    setup = prepare_fixed_force_patch_source_test if next_case>=7 else prepare_patch_source_test
    prepared,settings,sweep = setup(model,base,structural_records=[profile],
        case=next_case,test=next_test,normal=(0.,1.,0.))
    previous_positions = previous_auto = previous_previous_sha = None
    if next_test>=2:
        ancestor_path = Path(previous['provenance']['previousReport'])
        if sha(ancestor_path) != previous['provenance']['previousReportSha256']:
            raise ValueError('Previous-position cache report identity differs')
        ancestor,ancestor_state,_,ancestor_manifest = terminal(ancestor_path,
            model=model,profile_sha=profile_sha,lineage=lineage,physics=physics)
        if (ancestor['case'],ancestor['test']) != (case,test-1) or ancestor_manifest != previous['provenance']['previousManifestSha256']:
            raise ValueError('Previous-position cache is not the true preceding test')
        previous_positions = tuple(map(tuple,ancestor_state['positions']))
        previous_auto = patch_auto_id(case,test-1,structural_test_count=5)
        previous_previous_sha = sha(ancestor_path)
    cache = PatchPositionCache(patch_auto_id(case,test,structural_test_count=5),
        tuple(map(tuple,state['positions'])),previous_auto,previous_positions)
    selected = select_patch_start_positions(case=next_case,test=next_test,
        structural_test_count=5,fresh_positions=prepared.state.positions,cache=cache)
    initial = replace(prepared.state,positions=selected.positions)
    provenance = dict(tgm_sha256=model.sha256,origin='fresh_tgm_source',
        structural_lineage=lineage,structural_physics=physics,profile_sha256=profile_sha,
        source_files=source_map(True),block_binary_sha256=sha(NATIVE/'rf2_qsa_fast_block_v4.dll'),
        block_manifest_sha256=sha(NATIVE/'rf2_qsa_fast_block_v4.build.json'),
        case=next_case,test=next_test,getters_per_block=2,
        previousReport=str(previous_report),previousReportSha256=sha(previous_report),
        previousManifestSha256=previous_manifest,previousPreviousReportSha256=previous_previous_sha,
        selectedPositionsSha256=selected.proof['selected_sha256'],positionBranch=selected.branch)
    mid_step = previous.get('midDeflectionStepM',previous['nominalDeflectionStepM'])
    return prepared,settings,sweep,initial,history,provenance,selected.proof,mid_step


def run_successor(*, structural_result,tgm,previous_report,out,max_steps=10000,max_seconds=120.,resume=None):
    started = monotonic()
    prepared,settings,sweep,state,history,provenance,position_proof,mid_step = prepare_successor(
        structural_result=structural_result,tgm=tgm,previous_report=previous_report)
    contact,steps = prepared.plane_magnitudes,0
    if resume is not None:
        expected = singleton_patch_checkpoint_provenance(resume, provenance)
        state,contact,history,steps = load(Path(resume),prepared.state,expected_provenance=expected)
    inherited_counter = history.counter
    out = Path(out);out.mkdir(parents=True,exist_ok=False)
    write_report(out/'entry.json',dict(provenance=provenance,settings=settings,history=asdict(history),positionSelection=position_proof))
    progress = advance_prepared(prepared,settings,state,contact,history,
        initial_steps=steps,max_steps=max_steps,max_seconds=max_seconds)
    checkpoint = out/'state.checkpoint';save(checkpoint,progress,provenance=provenance)
    result = dict(kind='fresh_patch_warm',runtimeReady=False,case=provenance['case'],test=provenance['test'],
        patchSteps=progress.steps,invocationSteps=progress.steps-steps,complete=progress.stopped=='converged_block',
        stopped=progress.stopped,completion=None if progress.completion is None else asdict(progress.completion),
        sourceOnly=True,nativeSolvedInputUsed=False,provenance=provenance,stateCheckpoint=str(checkpoint.resolve()),
        positionSelection=position_proof,inheritedAdaptiveCounter=inherited_counter,adaptiveHistory=asdict(progress.history),
        nominalDeflectionStepM=sweep['nominal_deflection_step_m'],midDeflectionStepM=mid_step,
        planeOffsetM=settings['plane_offset'],getterCalls=progress.getter_calls,elapsedSeconds=monotonic()-started,
        validationScope='Actual source-only predecessor and native warm position rule; full native result comparison pending')
    write_report(out/'result.json',result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--structural-result',type=Path,required=True)
    parser.add_argument('--tgm',type=Path,required=True)
    parser.add_argument('--previous-report',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--resume',type=Path)
    parser.add_argument('--max-steps',type=int,default=10000)
    parser.add_argument('--max-seconds',type=float,default=120.)
    args = parser.parse_args()
    result = run_successor(structural_result=args.structural_result,tgm=args.tgm,
        previous_report=args.previous_report,out=args.out,resume=args.resume,
        max_steps=args.max_steps,max_seconds=args.max_seconds)
    print(json.dumps({k:result[k] for k in ('case','test','patchSteps','complete','elapsedSeconds')}))
