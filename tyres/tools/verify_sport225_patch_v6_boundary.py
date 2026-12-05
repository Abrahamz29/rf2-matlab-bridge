"""Independent per-step Fast comparison across the genuine V5 30k boundary.

No target process is used. The existing FastQsaBackend supplies the reference
force/relax/getter path; V6 uses the unchanged C4 resident block DLL.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.qsa_automated import adaptive_update
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_patch_block_v6 import FastPatchBlockV6
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.audit_sport225_patch_singleton_equivalence import _digest
from tyres.tools.patch_contact_checkpoint_v6 import load
from tyres.tools.solve_patch_contact_bounded import _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs
from tyres.tools.solve_patch_contact_fast_block_v6_bounded import v6_provenance


def verify(*, tgm: Path, grid: Path, entry: Path, migration: Path) -> dict:
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure','CarcassTemperature','RotationSquared'))
    records,_ = _records(grid, counts=tuple(map(len,axes)),
                          nodes=len(geometry_from_tgm(model)))
    base,_ = _raw_inputs(entry/'controls.json',entry/'history.json')
    prepared,settings,_ = prepare_fixed_force_patch_source_test(model,base,
        structural_records=records,case=7,test=0,normal=(0.,1.,0.))
    provenance=v6_provenance(tgm=tgm,grid=grid,entry=entry,case=7,test=0,
        plane_offset_m=settings['plane_offset'],migration=migration)
    state,contact,history,steps=load(migration/'checkpoint',prepared.state,
                                     expected_provenance=provenance)
    if steps!=30000:
        raise ValueError('Genuine migrated 30k boundary required')
    native=ROOT/'tyres/output/reconstruction/native'
    def backend():
        inputs={**prepared.assembly_inputs,
            'stage_kernel':NativeQsaStages(native/'rf2_qsa_stages.dll'),
            'bulk_batch_kernel':NativeBulkBatch(native/'rf2_bulk_batch.dll')}
        fast=FastQsaBackend(native/'rf2_qsa_fast.dll',
                            state=state,assembly_inputs=inputs)
        return fast,inputs
    c_fast,c_inputs=backend()
    p_fast,p_inputs=backend()
    block=FastPatchBlockV6(fast=c_fast,
                            block_dll=native/'rf2_qsa_fast_block_v4.dll')
    c_state,c_contact,c_history,c_steps=state,contact,history,steps
    p_state,p_contact,p_history,p_steps=state,contact,history,steps
    total_mass=native_total_mass(state.masses)
    rows=[]
    targets=(30032,30033,30050,30100,30150,30200)
    for target in targets:
        while c_steps<target:
            limit=min(target,c_steps+100)
            progress=block.advance(c_state,c_contact,c_history,
                assembly_inputs=c_inputs,gas=prepared.gas,
                step_factor=settings['step_factor'],
                time_scale_s=settings['time_scale_s'],
                goal_load_n=settings['goal_load_n'],steps_done=c_steps,
                step_limit=limit,getters_per_block=2)
            c_state,c_contact,c_history,c_steps=(progress.state,
                progress.contact,progress.history,progress.steps)
            if c_steps<limit and progress.stopped!='converged_block':
                raise ValueError('C block did not reach requested segment')
        p_getters=0
        while p_steps<target:
            result=p_fast.step(p_state,assembly_inputs=p_inputs,
                gas=prepared.gas,step_factor=settings['step_factor'],
                time_scale=settings['time_scale_s'],auto_damping=True,
                goal_load=settings['goal_load_n'],capture_stages=False)
            p_state=result.state
            p_contact=result.assembly.plane_magnitudes
            p_steps+=1
            metric=completion_metric(p_state.forces,total_mass=total_mass,
                full_state_count=len(p_state.positions),axisymmetric=False)
            adaptive=adaptive_update(p_history,mean_force=metric.mean_force_norm,
                ramp=p_state.ramp,user_dt_multiplier=settings['step_factor'],
                round_to_int=round)
            p_history=adaptive.history
            p_state=replace(p_state,ramp=adaptive.ramp)
            if p_steps%100==0 and not metric.complete:
                for _ in range(2):
                    p_state,_,p_contact=p_fast.observe(p_state,
                        assembly_inputs=p_inputs,gas=prepared.gas)
                    p_getters+=1
        digests={name:(_digest(left),_digest(right)) for name,left,right in
            (('state',c_state,p_state),('contact',c_contact,p_contact),
             ('history',c_history,p_history))}
        exact={name:a==b for name,(a,b) in digests.items()}
        if not all(exact.values()):
            raise ValueError(f'V6/Fast divergence at {target}: {exact}')
        rows.append({'steps':target,'state_exact':exact['state'],
            'contact_exact':exact['contact'],'history_exact':exact['history'],
            'c_state_sha256':digests['state'][0],
            'c_contact_sha256':digests['contact'][0],
            'c_history_sha256':digests['history'][0],
            'last_reference_getters':p_getters})
    # One unaligned resident call crosses the 30100 display/getter boundary.
    # A separate C backend avoids sharing mutable packed tetra rotations.
    u_fast,u_inputs=backend()
    u_block=FastPatchBlockV6(fast=u_fast,
                             block_dll=native/'rf2_qsa_fast_block_v4.dll')
    first=u_block.advance(state,contact,history,assembly_inputs=u_inputs,
        gas=prepared.gas,step_factor=settings['step_factor'],
        time_scale_s=settings['time_scale_s'],goal_load_n=settings['goal_load_n'],
        steps_done=30000,step_limit=30050,getters_per_block=2)
    second=u_block.advance(first.state,first.contact,first.history,
        assembly_inputs=u_inputs,gas=prepared.gas,
        step_factor=settings['step_factor'],
        time_scale_s=settings['time_scale_s'],goal_load_n=settings['goal_load_n'],
        steps_done=30050,step_limit=30150,getters_per_block=2)
    expected=next(row for row in rows if row['steps']==second.steps)
    unaligned={'start_steps':30050,'requested_end_steps':30150,
        'actual_end_steps':second.steps,'stopped':second.stopped,
        'state_exact':_digest(second.state)==expected['c_state_sha256'],
        'contact_exact':_digest(second.contact)==expected['c_contact_sha256'],
        'history_exact':_digest(second.history)==expected['c_history_sha256'],
        'getter_calls':second.getter_calls}
    if not all(unaligned[key] for key in
               ('state_exact','contact_exact','history_exact')):
        raise ValueError(f'Unaligned V6 boundary diverged: {unaligned}')
    return {'kind':'sport225_patch_v6_boundary_fast_reference',
        'parent_migration_manifest_sha256':sha(migration/'manifest.json'),
        'verifier_sha256':sha(Path(__file__)),
        'v6_wrapper_sha256':sha(ROOT/'tyres/reconstruction/qsa_fast_patch_block_v6.py'),
        'cases':rows,'unaligned_30050_to_30150':unaligned,
        'all_exact':all(row['state_exact'] and
            row['contact_exact'] and row['history_exact'] for row in rows),
        'scope':'30k migrated checkpoint; independent per-step FastQsaBackend reference, full state/contact/adaptive-history binary64 digests'}


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('tgm','grid','entry','migration','out'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():
        raise FileExistsError('Fresh V6 verification report required')
    result=verify(tgm=a.tgm.resolve(),grid=a.grid.resolve(),
        entry=a.entry.resolve(),migration=a.migration.resolve())
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'all_exact':result['all_exact'],
                      'steps':[row['steps'] for row in result['cases']]}))


if __name__=='__main__':main()
