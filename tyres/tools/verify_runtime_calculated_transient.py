"""Full-state R1 parity and explicitly synthetic changed-tyre prototype run."""
from __future__ import annotations
from dataclasses import asdict
import argparse
import json
import math
from pathlib import Path
import pickle
import struct
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from runtime_calculated_transient import (InitializationPolicy,from_calculated_tgm,
    advance,prescribed_hub_motion,R1OperatingPoint,PositiveGasCp,FlatGroundDescriptor)
from runtime_r1_engine_v4 import from_tgm
from runtime_calculated_model import PINNED_R1,admit_finite_payload,_field
from verify_runtime_calculated_model import write_model
from tyres.reconstruction.lookup_query import query_lookup


def verify_factory_and_policy_guards():
    scenario=R1OperatingPoint(deflection_m=.045,slip_ratio=.25)
    policy=InitializationPolicy(scenario.cp_boundary_policy,1.,0,(0.,2.))
    plain,x,_=from_calculated_tgm(PINNED_R1,scenario=scenario,policy=policy)
    seen=[]
    def factory(document):
        seen.append(document['source_sha256'])
        return lambda q:query_lookup(document,q)
    routed,y,report=from_calculated_tgm(PINNED_R1,scenario=scenario,policy=policy,lookup_factory=factory)
    assert seen==[plain.force.model.sha256]
    assert pickle.dumps(x)==pickle.dumps(y)
    x,row=advance(plain,x,prescribed_hub_motion(plain,1,plain.force.dt),plain.force.dt)
    y,other=advance(routed,y,prescribed_hub_motion(routed,1,routed.force.dt),routed.force.dt)
    assert pickle.dumps((x,row))==pickle.dumps((y,other))
    rejected=[]
    try:routed.lookup((-1.,298.15,0.))
    except ValueError:rejected.append('factory_out_of_grid')
    else:raise AssertionError('Factory bypassed in-grid guard')
    try:from_calculated_tgm(PINNED_R1,scenario=scenario,policy=policy,ground=FlatGroundDescriptor(surface_index=1))
    except ValueError:rejected.append('unsupported_surface')
    else:raise AssertionError('Uninitialized surface table admitted')
    cp=PositiveGasCp(((100.,.01),(200.,0.)),(100.,50.),scenario.cp_boundary_policy)
    try:cp.evaluate(500.)
    except ValueError:rejected.append('negative_extrapolated_cp')
    else:raise AssertionError('Nonpositive Cp admitted')
    return dict(factory_initial_and_one_step_exact=True,negative_gates=rejected,
                backend_report=report['lookup_backend'])


def verify(out,*,warm_steps=256,synthetic_steps=32):
    out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();cases=[]
    for name,height,slip,temp,steps in (
        ('cold50',.05,.5,298.15,16),('cold40',.04,0.,298.15,16),
        ('cold45',.045,.25,298.15,16),('warm45',.045,.25,363.15,warm_steps)):
        scenario=R1OperatingPoint(deflection_m=height,slip_ratio=slip,gas_temperature_k=temp)
        policy=InitializationPolicy(scenario.cp_boundary_policy,1.,0,(0.,2.))
        reference,x=from_tgm(PINNED_R1,scenario=scenario)
        scene,y,report=from_calculated_tgm(PINNED_R1,scenario=scenario,policy=policy)
        assert pickle.dumps(x)==pickle.dumps(y),('initial',name)
        assert reference.initial_header==scene.initial_header
        for i in range(1,steps+1):
            x,row=advance(reference,x,prescribed_hub_motion(reference,i,reference.force.dt),reference.force.dt)
            y,other=advance(scene,y,prescribed_hub_motion(scene,i,scene.force.dt),scene.force.dt)
            assert pickle.dumps((x,row))==pickle.dumps((y,other)),(name,i)
        cases.append(dict(name=name,steps=steps,initial_full_state_exact=True,carried_full_states_and_rows_exact=True))
        print(name,steps,'raw carried states/rows exact',flush=True)

    # This is deliberately not labelled as calculated by a structural solve.
    original=admit_finite_payload(PINNED_R1)
    changed=bytearray(original.lookup_bytes)
    stride=192+len(original.model.nodes)*32
    for start_at in range(0,len(changed),stride):
        offset=start_at+12*8
        struct.pack_into('<d',changed,offset,struct.unpack_from('<d',changed,offset)[0]*1.015)
    synthetic=out/'synthetic-changed-finite.tgm'
    write_model(synthetic,PINNED_R1,changed,original.patch_bytes)
    text=synthetic.read_text(encoding='utf-8-sig')
    text=text.replace('MassInertiaMultiplier=(1.0,1.0,1.0,1.0)',
                      'MassInertiaMultiplier=(1.03,1.02,0.99,1.01)',1)
    text=text.replace('DegradationCurveParameters=(345.15,4000)',
                      'DegradationCurveParameters=(344.15,6000)',1)
    text=text.replace('[Realtime]','[Realtime]\nMaxRadiusWithExtension=0.41',1)
    synthetic.write_text(text,encoding='utf-8')
    admitted=admit_finite_payload(synthetic)
    assert admitted.semantic_sha256!=original.semantic_sha256
    scenario=R1OperatingPoint(deflection_m=.045,slip_ratio=.25,gas_temperature_k=363.15)
    policy=InitializationPolicy(scenario.cp_boundary_policy,1.,0) # source patch bounds
    scene,state,changed_report=from_calculated_tgm(synthetic,scenario=scenario,policy=policy)
    reference,old,_=from_calculated_tgm(PINNED_R1,scenario=scenario,policy=policy)
    assert scene.force.model.sha256==admitted.source_sha256
    assert scene.base_ring_mass==1.03*_field(original.model,'QuasiStaticAnalysis','RingMass',1)[0]
    assert state.ring.principal_inertia!=old.ring.principal_inertia
    assert state.ring.inverse_mass!=old.ring.inverse_mass
    assert scene.scenario.thermal_reference_radius_m==.41
    assert scene.scenario.degradation_history_rate==8.888888888888889e-7
    assert struct.unpack_from('<d',state.pool,0xf0)[0]!=struct.unpack_from('<d',old.pool,0xf0)[0]
    assert changed_report['patch_fraction_bounds']==(-1.,2.)
    rows=[];different_force_steps=0
    for i in range(1,synthetic_steps+1):
        state,row=advance(scene,state,prescribed_hub_motion(scene,i,scene.force.dt),scene.force.dt)
        old,refrow=advance(reference,old,prescribed_hub_motion(reference,i,reference.force.dt),reference.force.dt)
        different_force_steps+=row['force']!=refrow['force']
        rows.append(row)
    assert different_force_steps>0
    json.dumps(dict(rows=rows,ring=asdict(state.ring),gas=asdict(state.gas)),allow_nan=False)
    assert all(math.isfinite(x) and x>0 for at in range(0,len(state.pool),0x108)
               for x in struct.unpack_from('<5d',state.pool,at))
    print('synthetic',synthetic_steps,'finite steps; force differs at',different_force_steps,flush=True)
    rejected={}
    try:from_tgm(synthetic,scenario=scenario)
    except ValueError as exc:rejected['unchanged_public_R1_gate']=str(exc)
    else:raise AssertionError('Existing pinned gate changed')
    try:scene.lookup((-1.,scenario.gas_temperature_k,0.))
    except ValueError as exc:rejected['generic_extrapolation']=str(exc)
    else:raise AssertionError('Generic extrapolation inferred')
    try:InitializationPolicy((1.,1.,1.,1.),1.,0)
    except ValueError as exc:rejected['invalid_cp_policy']=str(exc)
    else:raise AssertionError('Invalid Cp admitted')
    result=dict(r1_cases=cases,r1_exact_carried_steps=sum(c['steps'] for c in cases),
        factory_and_policy_checks=verify_factory_and_policy_guards(),
        r1_policy_note='Explicit patch bounds (0,2) reproduce existing sparse R1 implementation; source default is (-1,2).',
        synthetic_fixture=str(synthetic),synthetic_source_sha256=admitted.source_sha256,
        synthetic_report=changed_report,synthetic_steps=synthetic_steps,force_differs_at_steps=different_force_steps,
        synthetic_last_row=rows[-1],negative_gates=rejected,
        actual_new_structural_solve=False,generic_native_parity=False,
        elapsed_seconds=time.perf_counter()-start)
    (out/'report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(dict(r1_steps=result['r1_exact_carried_steps'],synthetic_steps=synthetic_steps,
                         seconds=result['elapsed_seconds']),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--warm-steps',type=int,default=256)
    p.add_argument('--synthetic-steps',type=int,default=32)
    args=p.parse_args()
    if args.warm_steps<1 or args.synthetic_steps<1:p.error('Positive step counts required')
    verify(args.out.resolve(),warm_steps=args.warm_steps,synthetic_steps=args.synthetic_steps)
