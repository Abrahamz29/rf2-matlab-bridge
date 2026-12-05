"""Verify native C prepared bristle dispatch against Python and real R1 replay.

Upstream material/load preparation and contact thermal phases remain Python.
The real replay receives C-produced state/forces after bitwise comparison.
"""
from __future__ import annotations
import argparse
from collections import Counter
import ctypes as ct
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from tyres.reconstruction.runtime_bristle_dispatch import BristleState,dispatch_bristle
from tyres.reconstruction.runtime_bristle_sliding import transition_load,PreparedLoadUpdate
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction import runtime_first_bristle
from compare_native_first_bristle import compare as native_compare
D=ct.c_double;F=ct.c_float;P=ct.POINTER(D)
class State(ct.Structure):
    _fields_=[('code',ct.c_int),('anchor',D*3),('history_velocity',D*2),('micro_history',F)]
class Common(ct.Structure):
    _fields_=[(s,D*3) for s in ('point','center','tangent0','normal','tangent1')]+[(s,D*2) for s in ('velocity','spring','damping','inverse_spring')]+[(s,D) for s in ('normal_load','static_coefficient','kinetic_coefficient')]
class Activation(ct.Structure):
    _fields_=[(s,D) for s in ('normal_velocity','penetration','dt','static_curve','material_slope','material_intercept','adhesion_scale','relaxation')]
class Update(ct.Structure):
    _fields_=[('target',D),('halfway_history',D),('updated_history',D),('stored_history',F),('effective_load',D)]
class Result(ct.Structure):
    _fields_=[('state',State),('branch',ct.c_int),('world_force',D*3),('world_torque',D*3)]+[(s,D) for s in ('damping_power','sliding_power','effective_load','history')]+[('tangent_force',D*2),('clamped',ct.c_int)]
BRANCHES=('activation','nonpositive_load_state_clear','stick','stick_to_slide','slide','slide_to_stick')
def arr(v):return (D*len(v))(*v)
def f32(v):return struct.unpack('<f',struct.pack('<f',v))[0]
def exact(a,b,label):
    if len(a)!=len(b):raise AssertionError(label+' shape')
    mismatch=[(i,x,y) for i,(x,y) in enumerate(zip(a,b)) if struct.pack('<d',x)!=struct.pack('<d',y)]
    if mismatch:raise AssertionError(f'{label}: {mismatch[:3]}')
    return len(a)
def main(compiler,out):
    out.mkdir(parents=True,exist_ok=False);source=ROOT/'tyres/tools/native/rf2_runtime_bristle.c';dll=out/'rf2_runtime_bristle.dll'
    command=[str(compiler),'-O2','-Wall','-Wextra','-Werror','-fno-fast-math','-ffp-contract=off','-fno-tree-vectorize','-msse2','-mno-avx','-shared',str(source),'-o',str(dll)]
    env=os.environ.copy();env['PATH']=str(compiler.parent)+os.pathsep+env.get('PATH','')
    run=subprocess.run(command,env=env,capture_output=True,text=True)
    if run.returncode:raise RuntimeError(run.stderr)
    assembly=subprocess.run([str(compiler.parent/'objdump.exe'),'-d',str(dll)],env=env,check=True,capture_output=True,text=True).stdout
    assert 'rsqrtss' in assembly
    assert not any(op in assembly for op in ('vfmadd','vfmsub','vfnmadd','vfnmsub'))
    lib=ct.CDLL(str(dll));lib.rf2_bristle_dispatch.argtypes=[ct.POINTER(State),ct.POINTER(Common),D,D,ct.POINTER(Activation),ct.POINTER(Update),ct.POINTER(Result)]
    lib.rf2_bristle_transition_load.argtypes=[D,F,D,D,D,D,D,D,ct.POINTER(Update)]
    rsqrt=load_rsqrtss(ROOT/'tyres/output/reconstruction/native/rf2_rsqrtss.dll')
    counts=Counter();scalar_count=0;native_counts=Counter();is_native=False
    def checked(state,**kw):
        nonlocal scalar_count
        py=dispatch_bristle(state,**kw);common=kw['common'];activation=kw['activation_parameters'];trans=None
        for name,value in py.stages:
            if name=='transition_history':trans=Update(value.target,value.halfway_history,value.updated_history,value.stored_history_float32,value.effective_load)
        c=Common(*(arr(common[k]) for k in ('contact_point','ring_center','tangent0','normal','tangent1','tangent_velocity','spring','damping','inverse_spring')),
                 common['normal_load'],common['static_coefficient'],common['kinetic_coefficient'])
        a=None
        if state.code==0:a=Activation(*(activation[k] for k in ('normal_velocity','penetration','dt','static_curve_value','material_1c0','material_1b8','static_adhesion_scale','static_relaxation')))
        s=State(state.code,arr(state.anchor),arr(state.history_velocity),state.micro_history_float32);r=Result()
        code=lib.rf2_bristle_dispatch(ct.byref(s),ct.byref(c),kw['prepared_history'],kw['effective_load'],ct.byref(a) if a else None,ct.byref(trans) if trans else None,ct.byref(r))
        if code:raise AssertionError((py.branch,code))
        assert BRANCHES[r.branch]==py.branch and r.state.code==py.state.code
        actual=[*r.state.anchor,*r.state.history_velocity,r.state.micro_history,*r.world_force,*r.world_torque,r.damping_power,r.sliding_power,r.effective_load,r.history]
        expected=[*py.state.anchor,*py.state.history_velocity,py.state.micro_history_float32,*py.world_force,*py.world_torque,py.damping_power,py.sliding_power_unscaled,py.effective_load,py.history_before_float32_store]
        scalar_count+=exact(actual,expected,py.branch);counts[py.branch]+=1
        if is_native:native_counts[py.branch]+=1
        return replace(py,state=BristleState(r.state.code,tuple(r.state.anchor),tuple(r.state.history_velocity),r.state.micro_history),
                       world_force=tuple(r.world_force),world_torque=tuple(r.world_torque),damping_power=r.damping_power,
                       sliding_power_unscaled=r.sliding_power,effective_load=r.effective_load,history_before_float32_store=r.history)
    rng=random.Random(9202);transition_count=0
    for i in range(256):
        vals=dict(current_history=rng.uniform(-2,3),stored_history=f32(rng.uniform(-2,3)),material_input=rng.uniform(-2,3),material_slope=rng.random(),material_intercept=rng.random(),adhesion_scale=rng.random(),relaxation=rng.random(),normal_load=rng.uniform(0,40))
        py=transition_load(**vals);u=Update()
        assert lib.rf2_bristle_transition_load(*vals.values(),ct.byref(u))==0
        transition_count+=exact([u.target,u.halfway_history,u.updated_history,u.stored_history,u.effective_load],[py.target,py.halfway_history,py.updated_history,py.stored_history_float32,py.effective_load],'history transition')
    def provider(**v):
        v.pop('from_state');v.pop('to_state')
        return transition_load(**v,material_input=0.,material_slope=0.,material_intercept=0.,adhesion_scale=1.,relaxation=1.)
    base=dict(contact_point=(0.,0.,0.),ring_center=(0.,0.,-1.),tangent0=(1.,0.,0.),normal=(0.,0.,1.),tangent1=(0.,1.,0.),tangent_velocity=(0.,0.),spring=(100.,100.),damping=(1.,1.),inverse_spring=(.01,.01),normal_load=20.,static_coefficient=1.,kinetic_coefficient=.5)
    act=dict(normal_velocity=0.,penetration=0.,dt=.1,static_curve_value=0.,material_1c0=0.,material_1b8=0.,static_adhesion_scale=1.,static_relaxation=1.)
    # Carried full activation -> stick -> slide -> slide -> re-stick chain.
    state=BristleState(0,(9.,9.,9.),(0.,0.),0.)
    for point,velocity in [((0.,0.,0.),(0.,0.)),((-.1,0.,0.),(0.,0.)),((-1.,0.,0.),(1.,0.)),((-1.,0.,0.),(1.,0.)),((-1.,0.,0.),(-1.,0.))]:
        state=checked(state,common=dict(base,contact_point=point,tangent_velocity=velocity),prepared_history=0.,effective_load=20.,activation_parameters=act,transition_provider=provider,rsqrtss=rsqrt).state
    # Seeded states exercise activation time fraction/clamping, both re-stick
    # clamp paths and load clearing; these are synthetic, not native evidence.
    for i in range(512):
        common=dict(base,tangent_velocity=(rng.uniform(-5,5),rng.uniform(-5,5)),normal_load=rng.uniform(0,40),spring=(100.,200.),inverse_spring=(.01,.005))
        state=BristleState(i%3,(rng.uniform(-1,1),rng.uniform(-1,1),0.),(rng.uniform(-5,5),rng.uniform(-5,5)),f32(rng.random()))
        activation=dict(act,normal_velocity=-1.,penetration=rng.uniform(-.1,.1),static_curve_value=.2,material_1c0=.3,material_1b8=.1,static_relaxation=.7)
        checked(state,common=common,prepared_history=.2,effective_load=0. if i%11==0 else common['normal_load'],activation_parameters=activation,transition_provider=provider,rsqrtss=rsqrt)
    native_transition_count=0
    def checked_transition(**vals):
        nonlocal native_transition_count
        py=transition_load(**vals);u=Update()
        keys=('current_history','stored_history','material_input','material_slope','material_intercept','adhesion_scale','relaxation','normal_load')
        assert lib.rf2_bristle_transition_load(*(vals[k] for k in keys),ct.byref(u))==0
        native_transition_count+=exact([u.target,u.halfway_history,u.updated_history,u.stored_history,u.effective_load],[py.target,py.halfway_history,py.updated_history,py.stored_history_float32,py.effective_load],'real transition')
        return PreparedLoadUpdate(u.target,u.halfway_history,u.updated_history,u.stored_history,u.effective_load)
    fixture=ROOT/'tyres/output/reconstruction';source_tgm=Path(json.loads((fixture/'r1-runtime52.json').read_text())['source'])
    old=runtime_first_bristle.dispatch_bristle;old_transition=runtime_first_bristle.transition_load
    runtime_first_bristle.dispatch_bristle=checked;runtime_first_bristle.transition_load=checked_transition;is_native=True
    try:
        replay=native_compare(source_tgm,fixture/'r1-runtime52.json',fixture/'r1-native-bristle0-before-20261122/qsa-snapshot.json',fixture/'r1-native-bristle0-after-20261122/qsa-snapshot.json',fixture/'native/rf2_rsqrtss.dll')
    finally:runtime_first_bristle.dispatch_bristle=old;runtime_first_bristle.transition_load=old_transition;is_native=False
    assert replay['state_matches']==replay['compared_bristles']
    for key in ('maximum_anchor_error','maximum_history_velocity_error','maximum_micro_history_error'):assert replay[key]==0.
    # Verify both C dispatches within the existing ordered thermal/wear caller.
    # This fixture is synthetic; it checks composition rather than native data.
    from tyres.tools.test_runtime_two_bristles import TwoBristleTests
    from tyres.reconstruction.runtime_two_bristles import replay_two_bristles
    composed=TwoBristleTests().inputs();composed['bristle_inputs']['rsqrtss']=rsqrt
    reference=replay_two_bristles(**composed)
    runtime_first_bristle.dispatch_bristle=checked;runtime_first_bristle.transition_load=checked_transition
    try:actual=replay_two_bristles(**composed)
    finally:runtime_first_bristle.dispatch_bristle=old;runtime_first_bristle.transition_load=old_transition
    assert actual==reference and actual['status']=='two_bristles_complete'
    assert set(counts)==set(BRANCHES)
    # Unsupported code and missing required transition fail explicitly.
    c=Common(*(arr(base[k]) for k in ('contact_point','ring_center','tangent0','normal','tangent1','tangent_velocity','spring','damping','inverse_spring')),20.,1.,.5)
    bad=State(3,arr((0.,0.,0.)),arr((0.,0.)),0.);r=Result()
    assert lib.rf2_bristle_dispatch(ct.byref(bad),ct.byref(c),0.,20.,None,None,ct.byref(r))==-1
    bad.code=1;bad.anchor[0]=10.
    assert lib.rf2_bristle_dispatch(ct.byref(bad),ct.byref(c),0.,20.,None,None,ct.byref(r))==-1
    report=dict(all_exact=True,dispatch_exact_scalars=scalar_count,transition_exact_scalars=transition_count,native_transition_exact_scalars=native_transition_count,
        two_bristle_thermal_composition_exact=True,branches=dict(counts),native_fixture_branches=dict(native_counts),
        native_compared_bristles=replay['compared_bristles'],native_state_matches=replay['state_matches'],native_artifacts=replay['artifacts'],
        native_maximum_errors={k:replay[k] for k in ('maximum_anchor_error','maximum_history_velocity_error','maximum_micro_history_error')},
        source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (source,source.with_suffix('.h'),source.parent/'rf2_runtime_core.h')},
        compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),compiler_command=command,dll_sha256=hashlib.sha256(dll.read_bytes()).hexdigest(),hardware_rsqrtss=True,fma_in_disassembly=False,
        scope='prepared per-bristle dispatcher and history-transition primitive; upstream material/initial-load production and two-bristle thermal ordering remain outside this C dispatcher')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--compiler',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();main(a.compiler.resolve(),a.out.resolve())
