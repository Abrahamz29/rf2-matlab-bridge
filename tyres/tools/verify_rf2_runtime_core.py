"""Build and compare C runtime primitives with Python and retained real R1 inputs.

This verifies isolated primitives, not a C tyreTest or independent tyre forces.
All native fixture inputs remain explicitly labelled as captured inputs.
"""
from __future__ import annotations
import argparse
import ctypes as ct
from dataclasses import asdict
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'tyres/reconstruction'), str(ROOT/'tyres/tools')]
from lookup_runtime import Axis, interpolate_runtime52, interpolate_coefficients
from runtime_rigid_ring import RigidRingState, impulse_step, drift_step, rigid_ring_step
from runtime_ring_coupling import ring_body_coupling
from capture_rigid_ring_phase import decode_epoch
from compare_native_rigid_ring import compare as native_rigid_compare
from compare_native_gas_pressure import compare as native_gas_compare
from analyze_r1_linked_wear_motion import load
from compare_r1_linked_ring_coupling import body, triples

D = ct.c_double
F = ct.c_float
P = ct.POINTER(D)
class CAxis(ct.Structure):
    _fields_ = [('count',ct.c_size_t),('values',P)]+[(s,F) for s in ('low_scale','low_min','high_scale','high_max')]
class Lookup(ct.Structure):
    _fields_ = [('axes',CAxis*3),('rows',ct.c_size_t),('runtime52',ct.POINTER(F))]
class Ring(ct.Structure):
    _fields_ = [(name,D*size) for name,size in [('position',3),('velocity',3),('orientation',9),('momentum',3),('angular_velocity',3)]] + [('inverse_mass',D)] + [(name,D*size) for name,size in [('principal_inertia',3),('inverse_principal_inertia',3),('inverse_world_inertia',6)]] + [('rotation_counter',ct.c_uint32)]
class Body(ct.Structure):
    _fields_ = [(name,D*size) for name,size in [('position',3),('velocity',3),('orientation',9),('angular_velocity',3),('force',3),('torque',3)]]
class Coupling(ct.Structure):
    _fields_ = [('ring',Body),('body',Body),('sector_heat',D*8),('damping_power',D)] + [(name,D*3) for name in ('local_force','local_torque','world_force','world_torque','rotation_vector')]
class Gas(ct.Structure):
    _fields_ = [(name,D) for name in ('volume','amount','temperature','absolute_pressure')]
class Cv(ct.Structure):
    _fields_ = [('count',ct.c_size_t),('axis_pairs',P),('values',P),('boundary',D*4)]
def array(v): return (D*len(v))(*v)
def pack(cls, obj):
    return cls(**{name: (typ(*getattr(obj,name)) if issubclass(typ,ct.Array) else getattr(obj,name)) for name,typ in cls._fields_})
def values(obj):
    result=[]
    for name,typ in obj._fields_:
        value=getattr(obj,name)
        if issubclass(typ,ct.Structure):result.extend(values(value))
        elif issubclass(typ,ct.Array):result.extend(value)
        else:result.append(value)
    return result
def flat(obj):
    if isinstance(obj,dict):return [v for x in obj.values() for v in flat(x)]
    if isinstance(obj,(tuple,list)):return [v for x in obj for v in flat(x)]
    return [obj]
def exact(a,b,label):
    if len(a)!=len(b):raise AssertionError(label+' shape')
    errors=[(i,x,y) for i,(x,y) in enumerate(zip(a,b)) if struct.pack('<d',x)!=struct.pack('<d',y)]
    if errors:raise AssertionError(f'{label}: {errors[:4]}')
    return len(a)
def prepare_lookup(doc,axes):
    keep=[array(a.values) for a in axes]
    records=(F*(len(doc['table'])*52))(*(v for row in doc['table'] for v in row))
    ax=(CAxis*3)(*(CAxis(len(a.values),p,a.low_scale,a.low_min,a.high_scale,a.high_max) for a,p in zip(axes,keep)))
    return Lookup(ax,len(doc['table']),records),(keep,records)
def main(compiler,out):
    out.mkdir(parents=True,exist_ok=False)
    native=ROOT/'tyres/tools/native';dll=out/'rf2_runtime_core.dll'
    cmd=[str(compiler),'-O2','-Wall','-Wextra','-Werror','-fno-fast-math','-ffp-contract=off','-fno-tree-vectorize','-msse2','-mno-avx','-shared',str(native/'rf2_runtime_core.c'),'-o',str(dll)]
    env=os.environ.copy();env['PATH']=str(compiler.parent)+os.pathsep+env.get('PATH','')
    run=subprocess.run(cmd,env=env,capture_output=True,text=True)
    if run.returncode:raise RuntimeError(run.stderr)
    assembly=subprocess.run([str(compiler.parent/'objdump.exe'),'-d',str(dll)],env=env,check=True,capture_output=True,text=True).stdout
    if any(op in assembly for op in ('vfmadd','vfmsub','vfnmadd','vfnmsub')):raise AssertionError('FMA instruction found')
    lib=ct.CDLL(str(dll));lp=ct.POINTER(Lookup);rp=ct.POINTER(Ring)
    lib.rf2_rt_lookup_validate.argtypes=[lp]
    lib.rf2_rt_lookup_query.argtypes=[lp,P,ct.POINTER(F),P]
    for name in ('rf2_rt_ring_impulse','rf2_rt_ring_step'):getattr(lib,name).argtypes=[rp,D,P,P,rp]
    lib.rf2_rt_ring_drift.argtypes=[rp,D,rp]
    lib.rf2_rt_ring_couple.argtypes=[ct.POINTER(Body),ct.POINTER(Body),D,ct.POINTER(F),P,P,P,D,ct.POINTER(Coupling)]
    lib.rf2_rt_gas_update.argtypes=[ct.POINTER(Gas),ct.c_int,ct.POINTER(Cv),D,lp,D,D,D,ct.POINTER(Gas)]
    fixture=ROOT/'tyres/output/reconstruction';doc=json.loads((fixture/'r1-runtime52.json').read_text())
    axes=[Axis(tuple(doc['axes'][n])) for n in ('GaugePressure','CarcassTemperature','RotationSquared')]
    lookup,keep=prepare_lookup(doc,axes);assert lib.rf2_rt_lookup_validate(ct.byref(lookup))==0
    queries=list(itertools.product(*(a.values for a in axes)))
    rng=random.Random(9201)
    queries.extend(tuple(rng.uniform(a.values[0],a.values[-1]) for a in axes) for _ in range(64))
    queries.extend([(-1.,200.,-1.),(400000.,500.,80000.)])
    count=0
    for q in queries:
        row=(F*52)();co=(D*4)();assert lib.rf2_rt_lookup_query(ct.byref(lookup),array(q),row,co)==0
        count+=exact(list(row),interpolate_runtime52(doc['table'],axes,q),'lookup52')
        count+=exact(list(co),interpolate_coefficients(doc['table'],axes,q),'volume coefficients')
        only=(D*4)();assert lib.rf2_rt_lookup_query(ct.byref(lookup),array(q),None,only)==0
        exact(list(only),list(co),'coefficients-only query')
    report={'lookup_queries':len(queries),'lookup_exact_scalars':count}
    assert lib.rf2_rt_lookup_query(ct.byref(lookup),array((float('nan'),298.,0.)),(F*52)(),(D*4)())==-1
    assert lib.rf2_rt_lookup_query(ct.byref(lookup),array(queries[0]),None,None)==-1
    singleton_axes=[Axis((a.values[0],)) for a in axes]
    one,keep_one=prepare_lookup({'table':[doc['table'][0]]},singleton_axes)
    row=(F*52)();co=(D*4)();assert lib.rf2_rt_lookup_validate(ct.byref(one))==0
    assert lib.rf2_rt_lookup_query(ct.byref(one),array(queries[-1]),row,co)==0
    exact(list(row),doc['table'][0],'singleton lookup')
    bad_axes=[Axis((0.,1.)),axes[1],axes[2]]
    bad,bad_keep=prepare_lookup(doc,bad_axes)
    assert lib.rf2_rt_lookup_validate(ct.byref(bad))==-1
    # Validate fixture hashes/identities before the fresh byte decoding.
    folder=fixture/'r1-native-rigid-phase-20261123';native=native_rigid_compare(folder)
    ring_records={}
    for phase in ('impulse_enter','impulse_leave','drift_enter','drift_leave'):
        ring_records[phase]=decode_epoch(json.loads((folder/(phase+'-ranges.json')).read_text()),(folder/(phase+'.bin')).read_bytes())
    dt=native['dt'];count=0
    for phase,fn in [('impulse',impulse_step),('drift',drift_step)]:
        entry=ring_records[phase+'_enter'];s=RigidRingState(**{k:tuple(v) if isinstance(v,list) else v for k,v in entry['state'].items()});cs=pack(Ring,s);result=Ring()
        if phase=='impulse':
            py=fn(s,dt,entry['force'],entry['torque']);code=lib.rf2_rt_ring_impulse(ct.byref(cs),dt,array(entry['force']),array(entry['torque']),ct.byref(result))
        else:py=fn(s,dt);code=lib.rf2_rt_ring_drift(ct.byref(cs),dt,ct.byref(result))
        assert code==0;count+=exact(values(result),flat(asdict(py)),phase+' Python')
        exact(values(result),flat(ring_records[phase+'_leave']['state']),phase+' native')
    # Carry source and C state independently through 256 steps and periodic repair.
    s=RigidRingState(**{k:tuple(v) if isinstance(v,list) else v for k,v in ring_records['impulse_enter']['state'].items()});cs=pack(Ring,s)
    for i in range(256):
        f=(10.*rng.random(),-20.*rng.random(),5.*rng.random());t=(.1,.2,-.3)
        s=rigid_ring_step(s,dt,f,t);result=Ring();assert lib.rf2_rt_ring_step(ct.byref(cs),dt,array(f),array(t),ct.byref(result))==0
        count+=exact(values(result),flat(asdict(s)),f'ring step {i}');cs=result
    report.update(ring_exact_scalars=count,ring_native_phase_hashes=native['raw_sha256'])
    # Real R1 ring/body coupling entry. Native bytes are declared primitive inputs.
    folder=fixture/'r1-linked-ring-wear-20261205-run1';manifest=json.loads((folder/'manifest.json').read_text());before=json.loads((folder/'before.json').read_text())
    _,a=load(folder,1,'coupling_enter',manifest['runtime'],manifest['thread'])
    ring=body(a['ring_body']);hub=body(a['coupled_body']);k=struct.unpack('<12f',a['ring_coefficients']);sd=struct.unpack('<12d',a['coupling_coefficients'])
    heat=tuple(triples(a['sector_moments'],0x58+i*0x60,1)[0] for i in range(8))
    dt=before['realtime_controller']['single_step_dt'];py=ring_body_coupling(ring,hub,dt=dt,coefficients12=k,stiffness6=sd[:6],damping6=sd[6:],sector_heat=heat,previous_damping_power=0.)
    result=Coupling();cr=pack(Body,ring);cb=pack(Body,hub)
    assert lib.rf2_rt_ring_couple(ct.byref(cr),ct.byref(cb),dt,(F*12)(*k),array(sd[:6]),array(sd[6:]),array(heat),0.,ct.byref(result))==0
    report['coupling_exact_scalars']=exact(values(result),flat(asdict(py)),'coupling')
    assert lib.rf2_rt_ring_couple(ct.byref(cr),None,dt,None,None,None,array(heat),42.,ct.byref(result))==0
    exact(values(result.ring),values(cr),'null body ring no-op')
    exact(list(result.sector_heat),list(heat),'null body heat no-op');assert result.damping_power==42.
    # Real pressure update with source table and captured preconditions.
    bp=fixture/'r1-native-gas-before-20261123/qsa-snapshot.json';ap=fixture/'r1-native-gas-after-20261123/qsa-snapshot.json'
    gas_ref=native_gas_compare(bp,ap,fixture/'r1-runtime52.json');before=json.loads(bp.read_text());rb=before['runtime_contacts'];sb=rb['sector_thermal_inputs']
    axes=[Axis(tuple(row[0] for row in a['records']),*a['boundary_policy']) for a in sb['volume_lookup']['axes']]
    lookup,keep2=prepare_lookup(doc,axes);cvaxis=array([v for row in sb['gas_cp_axis'] for v in row]);cvvalues=array(sb['gas_cp_values']);cv=Cv(len(cvvalues),cvaxis,cvvalues,array(sb['gas_cp_boundary_policy']))
    inputs=gas_ref['inputs'];gs=Gas(inputs['volume_m3'],inputs['amount_mol'],inputs['temperature_k'],inputs['absolute_pressure_pa']);result=Gas()
    q=gas_ref['coefficients_seen'][0];fields=sb['runtime_fields']
    assert lib.rf2_rt_gas_update(ct.byref(gs),1,ct.byref(cv),fields['0x1268'],ct.byref(lookup),q['carcass_temperature'],q['rotation_squared'],gas_ref['captured_intermediate_normal_load'],ct.byref(result))==0
    report['gas_exact_scalars']=exact(values(result),list(gas_ref['result']['state'].values()),'gas')
    report['gas_native_errors']=gas_ref['errors']
    assert lib.rf2_rt_gas_update(ct.byref(gs),0,None,fields['0x1268'],None,q['carcass_temperature'],q['rotation_squared'],0.,ct.byref(result))==0
    exact(values(result),values(gs),'thermal disabled no-op')
    invalid=Gas(-1.,1.,298.,101325.)
    assert lib.rf2_rt_gas_update(ct.byref(invalid),0,None,1.,None,298.,0.,0.,ct.byref(result))==-1
    report.update(all_exact=True,scope='isolated lookup, ring integration/coupling and gas primitives; no C contact/brush/thermal runtime',compiler_command=cmd,
        compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),fma_in_disassembly=False,
        source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'tyres/tools/native').glob('rf2_runtime_core.*')},dll_sha256=hashlib.sha256(dll.read_bytes()).hexdigest())
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--compiler',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();main(a.compiler.resolve(),a.out.resolve())
