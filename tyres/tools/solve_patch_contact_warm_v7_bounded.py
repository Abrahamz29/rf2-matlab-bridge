"""Bounded native-order warm Patch solve with unchanged resident C4 physics."""
from __future__ import annotations

import argparse
from dataclasses import replace
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_patch_block_v7 import FastPatchBlockV7
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_patch_warm_start_v1 import (
    PatchPositionCache, patch_auto_id, positions_sha256,
    select_patch_start_positions,
)
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint_v6 import load, save
from tyres.tools.solve_patch_contact_bounded import _provenance, _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs

BACKEND = 'fast_block_v7_warm'
NATIVE = ROOT / 'tyres/output/reconstruction/native'
SOURCE_PATHS = (
    'tyres/reconstruction/qsa_patch_warm_start_v1.py',
    'tyres/reconstruction/qsa_patch_source_setup.py',
    'tyres/reconstruction/qsa_patch_source_setup_v2.py',
    'tyres/reconstruction/qsa_patch_force_defaults_v2.py',
    'tyres/reconstruction/qsa_fast_backend.py',
    'tyres/reconstruction/qsa_fast_patch_block_v7.py',
    'tyres/tools/patch_contact_checkpoint_v6.py',
    'tyres/tools/solve_patch_contact_warm_v7_bounded.py',
    'tyres/tools/prepare_sport_patch_next_warm_v7.py',
    'tyres/tools/build_rf2_qsa_fast_block_v4.py',
    'tyres/tools/native/rf2_qsa_fast_block_v4.c',
    'tyres/tools/native/rf2_qsa_fast_block_v3.c',
    'tyres/tools/native/rf2_qsa_fast.c',
    'tyres/tools/native/rf2_bulk_batch.c',
    'tyres/tools/native/rf2_bulk.c',
    'tyres/tools/native/rf2_qsa_stages.c',
)
BINARIES = ('rf2_qsa_fast.dll', 'rf2_qsa_fast_block_v4.dll',
            'rf2_bulk_batch.dll', 'rf2_qsa_stages.dll')


def _read_bounded(path: Path, limit: int = 65536) -> dict:
    path = Path(path)
    if not path.resolve().is_relative_to(ROOT) or path.stat().st_size > limit:
        raise ValueError(f'Untrusted path/size: {path}')
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f'Object required: {path}')
    return value


def _terminal(*, report_path: Path, checkpoint: Path,
              case: int, test: int, expected_report_sha: str,
              expected_manifest_sha: str):
    if (sha(report_path) != expected_report_sha or
            sha(checkpoint / 'manifest.json') != expected_manifest_sha):
        raise ValueError('Predecessor report/checkpoint identity differs')
    report = _read_bounded(report_path, 200000)
    manifest = _read_bounded(checkpoint / 'manifest.json', 100000)
    if ((report.get('case'), report.get('test')) != (case,test) or
            report.get('complete') is not True or
            report.get('stopped') != 'converged_block' or
            report.get('steps',0) % 100 or
            report.get('provenance') != manifest.get('provenance')):
        raise ValueError('Real completed predecessor required')
    state_path = checkpoint / 'state.json.gz'
    control_path = checkpoint / 'control.json'
    if (state_path.stat().st_size > 30000000 or
            control_path.stat().st_size > 1000000 or
            manifest.get('state_sha256') != sha(state_path) or
            manifest.get('control_sha256') != sha(control_path)):
        raise ValueError('Predecessor state digest differs')
    with gzip.open(state_path, 'rt') as stream:
        state = json.load(stream)
    control = json.loads(control_path.read_text())
    positions = tuple(tuple(row) for row in state['positions'])
    if (len(positions) == 0 or state.get('step_counter') != report['steps'] - 1 or
            state.get('iteration') != report['steps'] or
            control.get('steps') != report['steps']):
        raise ValueError('Predecessor terminal state differs')
    positions_sha256(positions)  # finite binary64 and XYZ shape
    return report, positions, state, control


def _entry(*, tgm: Path, grid: Path, entry: Path, case: int,
           test: int, fresh_positions, plane_offset_m: float):
    entry = Path(entry)
    meta = _read_bounded(entry / 'manifest.json')
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
        ('GaugePressure','CarcassTemperature','RotationSquared'))
    structural_count = 5 * len(axes[0]) * len(axes[1]) * len(axes[2])
    controls, history, position_file = (entry/name for name in
        ('controls.json','history.json','positions.f64le'))
    previous_case_test = ((case-1,9) if test == 0 else (case,test-1))
    derivation = meta.get('entry_derivation')
    if derivation == 'real_legacy_predecessor':
        if (case,test) != (0,1):
            raise ValueError('Legacy seed is only Case0/Test1')
        previous_case_test = (0,0)
    elif derivation == 'certified_equivalence_v7_warm':
        if (case,test) != (7,0):
            raise ValueError('Certified singleton jump only Case7/Test0')
        previous_case_test = (1,9)
    elif derivation != 'real_v7_warm_predecessor':
        raise ValueError('Unknown V7 entry derivation')
    producer = ('tyres/tools/prepare_sport_patch_certified_case7_warm_v7.py'
                if derivation == 'certified_equivalence_v7_warm' else
                'tyres/tools/prepare_sport_patch_next_warm_v7.py')
    if meta.get('handoff_producer_path', producer) != producer:
        raise ValueError('V7 handoff producer path differs')
    if (meta.get('schema') != 1 or
            (meta.get('next_case'),meta.get('next_test')) != (case,test) or
            (meta.get('previous_case'),meta.get('previous_test')) != previous_case_test or
            meta.get('structural_test_count') != structural_count or
            meta.get('next_plane_offset_m') != plane_offset_m or
            meta.get('tgm_sha256') != sha(tgm) or
            meta.get('grid_sha256') != sha(grid) or
            meta.get('controls_sha256') != sha(controls) or
            meta.get('history_sha256') != sha(history) or
            meta.get('positions_sha256') != sha(position_file) or
            meta.get('selected_positions_sha256') != sha(position_file) or
            meta.get('handoff_producer_sha256') != sha(ROOT/producer) or
            meta.get('selector_producer_sha256') != sha(ROOT /
                'tyres/reconstruction/qsa_patch_warm_start_v1.py') or
            meta.get('position_count') != len(fresh_positions)):
        raise ValueError('V7 entry input identity differs')
    if not isinstance(meta.get('input_origin'), dict) or set(meta['input_origin']) != {
            'grid_origin','controls_origin','history_origin'} or any(
            x not in ('source','native','source_native_seeded')
            for x in meta['input_origin'].values()):
        raise ValueError('Explicit V7 ancestry required')
    prev_report_path = Path(meta['previous_report'])
    prev_checkpoint = Path(meta['previous_checkpoint'])
    prior, latest, prior_state, prior_control = _terminal(report_path=prev_report_path,
        checkpoint=prev_checkpoint, case=previous_case_test[0],
        test=previous_case_test[1],
        expected_report_sha=meta['previous_report_sha256'],
        expected_manifest_sha=meta['previous_checkpoint_manifest_sha256'])
    for relative,digest in prior['provenance']['source_files'].items():
        if sha(ROOT/relative) != digest:
            raise ValueError('Predecessor source changed')
    for name,digest in prior['provenance'].get('binary_sha256',{}).items():
        if sha(NATIVE/name) != digest:
            raise ValueError('Predecessor binary changed')
    base_controls = json.loads(controls.read_text())
    if 'controls' in base_controls:
        base_controls = base_controls['controls']
    certified_jump = derivation == 'certified_equivalence_v7_warm'
    if (meta.get('previous_backend') != prior.get('backend') or
            meta.get('previous_steps') != prior.get('steps') or
            meta.get('inherited_ramp') != prior_state.get('ramp') or
            meta.get('inherited_damping') != prior_state.get('damping') or
            base_controls.get('ramp') != prior_state.get('ramp') or
            base_controls.get('damping') != prior_state.get('damping') or
            meta['input_origin'] != {key:prior['provenance'][key] for key in
                ('grid_origin','controls_origin','history_origin')}):
        raise ValueError('Previous physical controls/ancestry differ')
    incoming_history = json.loads(history.read_text())
    if not certified_jump and (
            meta.get('inherited_adaptive_counter') !=
                prior_control.get('adaptive_history',{}).get('counter') or
            incoming_history != prior_control.get('adaptive_history')):
        raise ValueError('Previous adaptive history differs')
    if derivation == 'real_legacy_predecessor':
        old_entry = Path(meta['legacy_seed_entry'])
        old_meta = _read_bounded(old_entry/'manifest.json')
        if (meta.get('previous_entry') is not None or
                sha(old_entry/'manifest.json') !=
                    meta.get('legacy_seed_entry_manifest_sha256') or
                old_meta.get('previous_report_sha256') !=
                    meta['previous_report_sha256'] or
                old_meta.get('previous_checkpoint_manifest_sha256') !=
                    meta['previous_checkpoint_manifest_sha256'] or
                controls.read_bytes() != (old_entry/'controls.json').read_bytes() or
                history.read_bytes() != (old_entry/'history.json').read_bytes()):
            raise ValueError('Legacy Case0/Test0 seed changed')
    else:
        if prior.get('backend') != BACKEND:
            raise ValueError('V7 successor needs genuine V7 predecessor')
        old_entry = Path(meta['previous_entry'])
        if sha(old_entry/'manifest.json') != meta.get('previous_entry_manifest_sha256'):
            raise ValueError('Previous entry digest differs')
        old_controls = json.loads((old_entry/'controls.json').read_text())
        if 'controls' in old_controls:
            old_controls = old_controls['controls']
        for value in (old_controls,base_controls):
            if not isinstance(value,dict):
                raise ValueError('V7 controls object required')
        if ({k:v for k,v in base_controls.items() if k not in ('ramp','damping')}
                != {k:v for k,v in old_controls.items()
                    if k not in ('ramp','damping')}):
            raise ValueError('V7 controls changed beyond inherited ramp/damping')
    if certified_jump:
        cert = Path(meta['certificate_path'])
        if (meta.get('certification_sha256') != sha(cert) or
                meta.get('handoff_producer_path') !=
                    'tyres/tools/prepare_sport_patch_certified_case7_warm_v7.py'):
            raise ValueError('New warm singleton certificate identity required')
        try:
            from tyres.tools.validate_sport_patch_warm_singleton_cert_v7 import (
                validate_certificate)
        except ImportError as exc:
            raise ValueError('Versioned warm certificate validator unavailable') from exc
        certified = validate_certificate(cert,tgm=tgm,grid=grid,
            parent_report=prev_report_path,parent_checkpoint=prev_checkpoint)
        if (type(certified) is not dict or
                certified.get('derived_case6_exit_counter') !=
                    meta.get('inherited_adaptive_counter') or
                certified.get('derived_case6_exit_history') != incoming_history):
            raise ValueError('Certified warm cycle/history differs')
    previous_positions = None
    previous_auto_id = None
    if test >= 2:
        pp_case, pp_test = case, test-2
        _, previous_positions, _, _ = _terminal(
            report_path=Path(meta['previous_previous_report']),
            checkpoint=Path(meta['previous_previous_checkpoint']),
            case=pp_case, test=pp_test,
            expected_report_sha=meta['previous_previous_report_sha256'],
            expected_manifest_sha=meta['previous_previous_checkpoint_manifest_sha256'])
        previous_auto_id = patch_auto_id(pp_case, pp_test,
            structural_test_count=meta['structural_test_count'])
    cache = PatchPositionCache(
        latest_auto_id=patch_auto_id(*previous_case_test,
            structural_test_count=meta['structural_test_count']),
        latest_positions=latest,
        previous_auto_id=previous_auto_id,
        previous_positions=previous_positions)
    selected = select_patch_start_positions(case=case,test=test,
        structural_test_count=meta['structural_test_count'],
        fresh_positions=fresh_positions,cache=cache)
    packed = b''.join(struct.pack('<ddd',*row) for row in selected.positions)
    if (position_file.stat().st_size != len(packed) or
            position_file.read_bytes() != packed or
            meta.get('selector_proof') != selected.proof or
            meta.get('position_branch') != selected.branch):
        raise ValueError('V7 warm-start position/proof differs')
    return meta, selected


def v7_provenance(*,tgm:Path,grid:Path,entry:Path,case:int,test:int,
                  plane_offset_m:float, fresh_positions=None)->dict:
    if fresh_positions is None:
        model = load_tgm(tgm).require_valid()
        axes = tuple(model.axes[key] for key in
            ('GaugePressure','CarcassTemperature','RotationSquared'))
        records,_ = _records(grid,counts=tuple(map(len,axes)),
            nodes=len(geometry_from_tgm(model)))
        base,_ = _raw_inputs(Path(entry)/'controls.json',
                             Path(entry)/'history.json')
        setup = (prepare_patch_source_test if case <= 6 else
                 prepare_fixed_force_patch_source_test)
        prepared,settings,_ = setup(model,base,structural_records=records,
            case=case,test=test,normal=(0.,1.,0.))
        if settings['plane_offset'] != plane_offset_m:
            raise ValueError('V7 plane offset differs from fresh reset')
        fresh_positions = prepared.state.positions
    meta, selected = _entry(tgm=tgm,grid=grid,entry=entry,case=case,
        test=test,fresh_positions=fresh_positions,plane_offset_m=plane_offset_m)
    origins = meta['input_origin']
    base = _provenance(tgm,grid,Path(entry)/'controls.json',
        Path(entry)/'history.json',
        grid_origin=origins['grid_origin'],
        controls_origin=origins['controls_origin'],
        history_origin=origins['history_origin'],
        case=case,test=test,plane_offset_m=plane_offset_m,
        backend='python',getters_per_block=2)
    return {**base,'backend':BACKEND,
        'source_files':{**base['source_files'],
            **{name:sha(ROOT/name) for name in SOURCE_PATHS},
            **({meta['handoff_producer_path']:sha(ROOT/meta['handoff_producer_path'])}
                if meta.get('handoff_producer_path') else {}),
            **({'tyres/tools/validate_sport_patch_warm_singleton_cert_v7.py':
                sha(ROOT/'tyres/tools/validate_sport_patch_warm_singleton_cert_v7.py')}
                if meta['entry_derivation']=='certified_equivalence_v7_warm' else {})},
        'binary_sha256':{name:sha(NATIVE/name) for name in BINARIES},
        'fast_build_sha256':sha(NATIVE/'rf2_qsa_fast.build.json'),
        'block_build_sha256':sha(NATIVE/'rf2_qsa_fast_block_v4.build.json'),
        'entry_manifest_sha256':sha(Path(entry)/'manifest.json'),
        'entry_derivation':meta['entry_derivation'],
        'selected_positions_sha256':selected.proof['selected_sha256'],
        'position_branch':selected.branch,
        'previous_report_sha256':meta['previous_report_sha256'],
        'previous_checkpoint_manifest_sha256':
            meta['previous_checkpoint_manifest_sha256'],
        'certification_sha256':meta.get('certification_sha256')}


def solve(*,tgm:Path,grid:Path,entry:Path,case:int,test:int,
          resume:Path|None,step_limit:int,deadline_seconds:float,
          checkpoint:Path)->dict:
    if (type(case) is not int or case not in range(11) or
            type(test) is not int or test not in range(10) or
            not 0 < deadline_seconds <= 600 or
            type(step_limit) is not int or not 1 <= step_limit <= 60000):
        raise ValueError('Bounded V7 Patch case/test/limit required')
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
        ('GaugePressure','CarcassTemperature','RotationSquared'))
    records,grid_kind = _records(grid,counts=tuple(map(len,axes)),
        nodes=len(geometry_from_tgm(model)))
    base,initial_history = _raw_inputs(Path(entry)/'controls.json',
        Path(entry)/'history.json')
    setup = (prepare_patch_source_test if case <= 6 else
             prepare_fixed_force_patch_source_test)
    prepared,settings,sweep = setup(model,base,
        structural_records=records,case=case,test=test,normal=(0.,1.,0.))
    provenance = v7_provenance(tgm=tgm,grid=grid,entry=entry,case=case,
        test=test,plane_offset_m=settings['plane_offset'],
        fresh_positions=prepared.state.positions)
    if resume is None:
        selected = _entry(tgm=tgm,grid=grid,entry=entry,case=case,
            test=test,fresh_positions=prepared.state.positions,
            plane_offset_m=settings['plane_offset'])[1]
        state = replace(prepared.state,positions=selected.positions)
        contact,history,steps = (prepared.plane_magnitudes,initial_history,0)
    else:
        state,contact,history,steps = load(resume,prepared.state,
            expected_provenance=provenance)
    if step_limit <= steps:
        raise ValueError('Step limit must advance V7 state')
    inputs = {**prepared.assembly_inputs,
        'stage_kernel':NativeQsaStages(NATIVE/'rf2_qsa_stages.dll'),
        'bulk_batch_kernel':NativeBulkBatch(NATIVE/'rf2_bulk_batch.dll')}
    fast = FastQsaBackend(NATIVE/'rf2_qsa_fast.dll',
        state=state,assembly_inputs=inputs)
    block = FastPatchBlockV7(fast=fast,
        block_dll=NATIVE/'rf2_qsa_fast_block_v4.dll')
    began=monotonic(); initial_steps=steps; getter_calls=0
    completion=None; stopped='step_limit'
    while steps < step_limit:
        if steps > initial_steps and monotonic()-began >= deadline_seconds:
            stopped='wall_time_limit';break
        progress=block.advance(state,contact,history,
            assembly_inputs=inputs,gas=prepared.gas,
            step_factor=settings['step_factor'],
            time_scale_s=settings['time_scale_s'],
            goal_load_n=settings['goal_load_n'],steps_done=steps,
            step_limit=min(steps+100,step_limit),getters_per_block=2)
        state,contact,history,steps=(progress.state,progress.contact,
                                     progress.history,progress.steps)
        getter_calls += progress.getter_calls
        if progress.completion is not None: completion=progress.completion
        if progress.stopped == 'converged_block':
            stopped=progress.stopped;break
    if steps <= initial_steps:
        raise ValueError('V7 deadline before first block')
    final=replace(progress,completion=completion,stopped=stopped,
                  getter_calls=getter_calls)
    save(checkpoint,final,provenance=provenance)
    return {'case':case,'test':test,'steps':steps,'grid_kind':grid_kind,
        'backend':BACKEND,'getters_per_block':2,
        'getter_calls_this_segment':getter_calls,
        'stopped':stopped,'completion_checked':completion is not None,
        'complete':bool(completion and completion.complete),
        'combined_error_n':completion.combined_error if completion else None,
        'threshold_n':completion.threshold if completion else None,
        'plane_offset_m':settings['plane_offset'],
        'nominal_deflection_step_m':sweep['nominal_deflection_step_m'],
        'initial_patch_force_n':list(prepared.state.patch_force),
        'position_branch':provenance['position_branch'],
        'provenance':provenance,
        'source_only':all(provenance[k]=='source' for k in
            ('grid_origin','controls_origin','history_origin'))}


def main()->None:
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('tgm','grid','entry','checkpoint','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--resume',type=Path)
    p.add_argument('--case',type=int,required=True)
    p.add_argument('--test',type=int,required=True)
    p.add_argument('--step-limit',type=int,required=True)
    p.add_argument('--deadline-seconds',type=float,default=300.)
    a=p.parse_args()
    if a.out.exists() or a.checkpoint.exists():
        p.error('Fresh output/checkpoint paths required')
    result=solve(tgm=a.tgm,grid=a.grid,entry=a.entry,case=a.case,
        test=a.test,resume=a.resume,step_limit=a.step_limit,
        deadline_seconds=a.deadline_seconds,checkpoint=a.checkpoint)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:result[k] for k in
        ('case','test','steps','stopped','complete','source_only')},indent=2))


if __name__=='__main__':main()
