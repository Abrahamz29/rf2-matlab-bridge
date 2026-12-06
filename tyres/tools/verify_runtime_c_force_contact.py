"""Isolated contact-kernel ABI, build and live-source parity; no production hooks."""
from __future__ import annotations
import argparse
from collections import Counter
from dataclasses import replace
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools'),str(ROOT/'tyres/reconstruction')]
from runtime_c_bristle_adapter import State as Bristle,Result as Dispatch,BRANCHES
from runtime_c_heat_wear import State as Depth,MATERIAL_KEYS
from runtime_c_contact_geometry import GeometryResult
from runtime_c_patch_load import Controls
from tyres.reconstruction.runtime_logspeed import load_native_table
from tyres.reconstruction.runtime_bristle_dispatch import BristleState
from tyres.reconstruction.runtime_heat_wear import DepthState
from tyres.reconstruction.runtime_source_friction import source_adhesion_material
from tyres.reconstruction.runtime_contact_geometry import prepare_contact_geometry,profile_from_runtime52
from tyres.reconstruction import runtime_force_phase
from runtime_r1_engine_v4 import from_tgm,advance
from runtime_calculated_model import PINNED_R1
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_prescribed_motion import prescribed_hub_motion
from compare_r1_v4_native import compare as compare_native
D=ct.c_double;F=ct.c_float;I=ct.c_int;V=D*3
FRICTION_KEYS=('730','7d8','7f8','818','820','828','830','880','888','890','8e0','8e8','8f0','940','948','950')
class Shared(ct.Structure):
    _fields_=[('curves',(D*9)*4),('wlf',D*4),('rates',D*2),('pressure',D*3),('pressure_coefficients',F*28),('log_table',F*64),('degradation',D*32),('surfaces',(D*3)*7),('friction',D*16),('thermal',D*3),('abrasion_origin',D),('abrasion_scale',D),('abrasion',D*32),('wear_grip',D*32)]
class Material(ct.Structure):
    _fields_=[('spring_affine',(D*4)*4),('spring_denominators',D*5),('adhesion',D*4),('inverse_area',D),('normal_damper',D),('thermal',D*19),('patch_table',ct.POINTER(F))]
class Context(ct.Structure):
    _fields_=[('dt',D),('ring_center',V),('omega',V),('linear_velocity',V)]+[(k,D) for k in ('gauge_pressure','carcass_temperature','rotation_squared','runtime1260')]+[('previous_f88',ct.c_uint32),('thermal_enabled',I),('wear_enabled',I),('patch_controls',Controls),('patch_indices',I*5),('patch_weights',F*5)]
class Terrain(ct.Structure):
    _fields_=[('origin_xz',D*2),('barycentric',D*4),('vertex_rgba',(ct.c_uint8*4)*3),('terrain',F*6),('surface_index',I)]
class State(ct.Structure):
    _fields_=[('states',Bristle*2),('depth',Depth),('remaining_time',D),('wear_grip',D),('degradation_coordinate',D),('packed_states',ct.c_uint8),('active_index',I),('incoming_j1_scratch',I)]
class BristleOutput(ct.Structure):
    _fields_=[(k,I) for k in ('status','has_normal','has_dispatch','has_log','history_count')]+[(k,D) for k in ('log_coordinate','diagnostic12d8','diagnostic12e0','auxiliary_normal')]+[('dispatch',Dispatch)]
class Output(ct.Structure):
    _fields_=[('state',State),('bristles',BristleOutput*2)]+[(k,D) for k in ('normal_power','damping_power','sliding_power','abrasion_rate')]+[(k,I) for k in ('removed','has_scratch','outgoing_j1_scratch')]

def array(values,kind=D):
    values=tuple(values);return (kind*len(values))(*values)
def fill_geometry(g):
    out=GeometryResult()
    for key,ctype in out._fields_:
        value=getattr(g,'profile_float32' if key=='profile' else key)
        if issubclass(ctype,ct.Array):
            if issubclass(ctype._type_,ct.Array):value=ctype(*(ctype._type_(*row) for row in value))
            else:value=ctype(*value)
        setattr(out,key,value)
    return out
def exact(a,b,label):
    if isinstance(a,(tuple,list,ct.Array)):
        assert len(a)==len(b),label
        return sum(exact(x,y,f'{label}.{i}') for i,(x,y) in enumerate(zip(a,b)))
    assert struct.pack('<d',a)==struct.pack('<d',b),(label,a,b)
    return 1
def prepare(contact,k):
    m=contact['material_index'];pre=k['pre'];thermal=pre['thermal_inputs'];ti=contact['thermal_state']
    geometry=k.get('prepared_geometry')
    if geometry is None:
        geometry=prepare_contact_geometry(axis_a=pre['axis_a'],axis_b=pre['axis_b'],axis_c=pre['axis_c'],ring_center=pre['ring_center'],normal=contact['normal'],plane_constant=contact['plane_constant'],geometry_cell=contact['geometry_cell'],profile_float4=profile_from_runtime52(k['lookup']['reconstructed'],m),material_thickness_68=contact['material_thickness_68'],remaining_thickness_30=contact['remaining_thickness_30'])
    state=State((Bristle*2)(*(Bristle((contact['packed_states']>>(2*j))&3,array(contact['anchors'][j]),array(contact['history_velocity'][j]),contact['micro_history_b8'][j]) for j in range(2))),Depth(array(ti['temperatures']),ti['thickness_30'],ti['reciprocal_38'],array(ti['coefficients_40_58'])),ti['remaining_time_28'],contact['wear_grip_f8'],contact['degradation_coordinate_f0'],contact['packed_states'],contact['active_index'],-1 if k.get('removal_prior_state1') is None else k['removal_prior_state1'])
    s=Shared();mat=Material();c=Context();t=Terrain();c.dt=k['dt']
    if contact['packed_states']==0 and geometry.positive_depth_count==0:return s,mat,c,t,fill_geometry(geometry),state
    tm={key.removeprefix('0x'):v for key,v in thermal['materials'][m].items()}
    tr={key.removeprefix('0x'):v for key,v in thermal['runtime_fields'].items()}
    if k.get('source_thermal') is not None:
        tm.update({key.removeprefix('0x'):v for key,v in k['source_thermal']['materials'][m+1]['fields'].items()})
        tr.update({key.removeprefix('0x'):v for key,v in k['source_thermal']['runtime_fields'].items()})
    wear=k.get('source_wear') or thermal
    if k.get('source_wear') is not None:tr.update({key.removeprefix('0x'):v for key,v in wear['runtime_fields'].items()})
    fs=k['friction_source'];p=k['pressure'];cache=k['cache'];areas=k['areas'];wlf=fs['log_speed_kwargs']
    s.curves=((D*9)*4)(*(array(fs['curve_blocks'][key]) for key in ('838','898','8f8','958')))
    s.wlf=array(wlf[key] for key in ('temperature_mix','reference_temperature','shift_numerator','shift_denominator'))
    s.rates=array(areas['source_constants']['rates'][key] for key in ('748','750'))
    s.pressure=array(p['runtime_'+key] for key in ('7c8','7cc','7d0'))
    s.pressure_coefficients=array((v for row in p['coefficients'] for v in row),F);s.log_table=array(wlf.get('table') or load_native_table(),F)
    s.degradation=array(cache['degradation_table']);s.surfaces=((D*3)*7)(*(array(row) for row in cache['surface_triples']))
    s.friction=array(k['runtime_friction'][key] for key in FRICTION_KEYS);s.thermal=array(tr[key] for key in ('7e0','7e8','7f0'))
    s.abrasion_origin=tr['a48'];s.abrasion_scale=tr['a50'];s.abrasion=array(wear['abrasion_table']);s.wear_grip=array(wear['wear_grip_table'])
    desc=areas['descriptors'][m];sc=desc['spring_constants']
    mat.spring_affine=((D*4)*4)(*(array(sc['affine_'+key]) for key in ('f90','fb0','fe0','1000')))
    mat.spring_denominators=array(sc[key] for key in ('runtime_fd0','runtime_fd8','material_1d8','material_1e0','material_1e8'))
    adhesion=source_adhesion_material(fs,material_area=desc['trace']['area'],static_diffusive_adhesion=fs['source']['StaticDiffusiveAdhesion'],sliding_diffusive_adhesion=fs['source']['SlidingDiffusiveAdhesion'])['fields']
    mat.adhesion=array(adhesion[key] for key in ('1b8','1c0','1c8','1d0'));mat.inverse_area=1./desc['trace']['area'];mat.normal_damper=k['normal_source']['materials'][m]['material_220'];mat.thermal=array(tm[key] for key in MATERIAL_KEYS)
    mat.patch_table=array(pre['patch_lookup']['material_tables'][m],F)
    c.ring_center=array(pre['ring_center']);c.omega=array(k['omega']);c.linear_velocity=array(k['normal_inputs']['linear_velocity'])
    c.gauge_pressure=k['spring']['absolute_pressure']-101325.;c.carcass_temperature=k['temperature'];c.rotation_squared=k['r2'];c.runtime1260=k['normal_source']['runtime_1260'];c.previous_f88=k['spring']['previous_or_next_f88']
    c.thermal_enabled=thermal['thermal_enabled'];c.wear_enabled=thermal['wear_enabled'];c.patch_controls=Controls(*(k['runtime_patch'][key] for key in ('11b8','11c0','11c8','11d0')))
    c.patch_indices=array((row['index'] for row in k['weights']['weights']),I);c.patch_weights=array((row['weight'] for row in k['weights']['weights']),F)
    associations=k.get('cache_associations') or {r['pool_index']:r for r in cache['contact_associations']};idx=associations[contact['pool_index']]['resolved_cache_index']
    record=cache['records'].get(idx,cache['records'].get(str(idx)))
    t.origin_xz=array(record['origin_xz']);t.barycentric=array(record['barycentric_coefficients']);t.vertex_rgba=((ct.c_uint8*4)*3)(*(array(row,ct.c_uint8) for row in record['vertex_rgba']))
    t.terrain=array((record['terrain_fields']['0x'+key] for key in ('10','14','18','1c','20','28')),F);t.surface_index=record['surface_index_58']
    return s,mat,c,t,fill_geometry(geometry),state

class Checker:
    def __init__(self,dll):
        self.lib=ct.CDLL(str(dll));self.call=self.lib.rf2_rt_force_contact
        self.call.argtypes=[ct.POINTER(x) for x in (Shared,Material,Context,Terrain,GeometryResult,State,Output)];self.call.restype=I
        self.counts=Counter();self.reference=runtime_force_phase.replay_prepared_contact;self.sliding_fixture=None
    def check(self,contact,**kwargs):
        expected=self.reference(contact,**kwargs);args=prepare(contact,kwargs);r=Output()
        code=self.call(*(ct.byref(x) for x in args),ct.byref(r));assert code==0,(code,contact['pool_index'])
        exact(r.state.packed_states,expected['packed_states'],'packed');exact(r.removed,expected['removed'],'removed')
        exact(r.state.remaining_time,expected['remaining_time_28'],'timer');exact(r.state.wear_grip,expected['wear_grip'],'grip')
        depth=expected['thermal_state'];exact(r.state.depth.temperatures,depth.temperatures,'temperature');exact(r.state.depth.thickness,depth.thickness_30,'thickness');exact(r.state.depth.reciprocal,depth.reciprocal_38,'reciprocal');exact(r.state.depth.coefficients,depth.coefficients_40_58,'coupling')
        for j in range(2):
            a=r.state.states[j];b=expected['states'][j];exact(a.code,b.code,'code');exact(a.anchor,b.anchor,'anchor');exact(a.history_velocity,b.history_velocity,'history_velocity');exact(a.micro_history,b.micro_history_float32,'micro')
            row=expected['bristles'][j]['replay'];b=r.bristles[j];self.counts[row['status']]+=1
            exact(b.has_dispatch,row['dispatch'] is not None,'dispatch flag');exact(b.has_normal,'normal' in row.get('stages',{}),'normal flag')
            if b.has_normal:
                n=row['stages']['normal'];exact(b.diagnostic12d8,n['diagnostic_12d8'],'normal12d8');exact(b.diagnostic12e0,n['diagnostic_12e0'],'normal12e0')
            if b.has_dispatch:
                d=row['dispatch'];assert BRANCHES[b.dispatch.branch]==d.branch
                for key in ('world_force','world_torque','damping_power','effective_load'):exact(getattr(b.dispatch,key),getattr(d,key),key)
                exact(b.dispatch.history,d.history_before_float32_store,'history')
                exact(b.dispatch.sliding_power,d.sliding_power_unscaled,'sliding_power');h=row['stages']['initial_history']
                exact(b.auxiliary_normal,h.auxiliary_normal,'aux');exact(b.history_count,h.increments_f88,'count');exact(b.log_coordinate,row['stages']['log_speed'].coordinate,'log')
        for key,field in (('normal_power_13d8','normal_power'),('damping_power_13e0','damping_power'),('sliding_power_13e8','sliding_power'),('abrasion_rate_13f0','abrasion_rate')):exact(getattr(r,field),expected.get('diagnostics',{}).get(key,0.),key)
        self.counts['contacts']+=1
        if any(row['replay']['status']=='slide' for row in expected['bristles']):self.sliding_fixture=(contact,kwargs)
        # Feed actual C dynamic output into the carried run after bit checks.
        # Detailed stage evidence remains the checked Python trace.
        actual=dict(expected)
        actual['states']=tuple(BristleState(a.code,tuple(a.anchor),tuple(a.history_velocity),a.micro_history) for a in r.state.states)
        actual['thermal_state']=DepthState(tuple(r.state.depth.temperatures),r.state.depth.thickness,r.state.depth.reciprocal,tuple(r.state.depth.coefficients))
        actual.update(packed_states=r.state.packed_states,remaining_time_28=r.state.remaining_time,wear_grip=r.state.wear_grip,removed=bool(r.removed))
        for j,row in enumerate(actual['bristles']):
            d=row['replay']['dispatch'];b=r.bristles[j]
            if d is not None:row['replay']['dispatch']=replace(d,state=actual['states'][j],world_force=tuple(b.dispatch.world_force),world_torque=tuple(b.dispatch.world_torque),damping_power=b.dispatch.damping_power,sliding_power_unscaled=b.dispatch.sliding_power,effective_load=b.dispatch.effective_load,history_before_float32_store=b.dispatch.history)
        return actual

    def variants(self):
        contact,kwargs=self.sliding_fixture;results=[]
        reversed_contact=dict(contact,history_velocity=tuple(tuple(-v for v in row) for row in contact['history_velocity']))
        result=self.check(reversed_contact,**kwargs)
        assert any(row['replay']['status']=='slide_to_stick' for row in result['bristles'])
        results.append('synthetic reversed stored slip velocity: slide_to_stick')
        for name,thermal,wear in (('thermal_off',False,True),('wear_off',True,False),('both_off',False,False)):
            pre=dict(kwargs['pre']);pre['thermal_inputs']=dict(pre['thermal_inputs'],thermal_enabled=thermal,wear_enabled=wear)
            self.check(contact,**dict(kwargs,pre=pre));results.append(name)
        args=prepare(contact,kwargs)
        for name,alter in (('negative_dt',lambda:setattr(args[2],'dt',-1.)),('invalid_packed_state',lambda:setattr(args[5],'packed_states',255))):
            args=prepare(contact,kwargs);alter();out=Output();ct.memset(ct.byref(out),0xa5,ct.sizeof(out));old=bytes(out)
            code=self.call(*(ct.byref(x) for x in args),ct.byref(out));assert code<0 and bytes(out)==old
            results.append(name+' atomic rejection')
        return results

def build(out):
    out.mkdir(parents=True,exist_ok=True);native=ROOT/'tyres/tools/native';compiler=Path('C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe');dll=out/'rf2_runtime_force_contact.dll'
    names=('force_contact','bristle','contact_geometry','patch_load','friction_prepare','heat_wear')
    sources=[native/('rf2_runtime_'+name+'.c') for name in names]
    command=[str(compiler),'-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-fast-math','-ffp-contract=off','-fno-tree-vectorize','-msse2','-mno-avx','-shared',*map(str,sources),'-o',str(dll)]
    env=os.environ.copy();env['PATH']=str(compiler.parent)+os.pathsep+env.get('PATH','');p=subprocess.run(command,env=env,capture_output=True,text=True)
    if p.returncode:raise RuntimeError(p.stderr)
    (out/'manifest.json').write_text(json.dumps(dict(commands=[command],sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},artifacts={dll.name:hashlib.sha256(dll.read_bytes()).hexdigest()}),indent=2))
    return dll

def main(out,short=False):
    checker=Checker(build(out));runtime_force_phase.replay_prepared_contact=checker.check
    cases=[]
    try:
        for name,height,slip,temp,steps in (('cold50',.05,.5,298.15,16),('cold40',.04,0.,298.15,16),('cold45',.045,.25,298.15,16),('warm45',.045,.25,363.15,256)):
            if short:steps=min(steps,2)
            scene,state=from_tgm(PINNED_R1,scenario=R1OperatingPoint(deflection_m=height,slip_ratio=slip,gas_temperature_k=temp))
            for step in range(1,steps+1):state,row=advance(scene,state,prescribed_hub_motion(scene,step,scene.force.dt),scene.force.dt)
            cases.append(dict(name=name,steps=steps));print(name,steps,'exact',flush=True)
        native=None;variants=[]
        if not short:
            variants=checker.variants()
            native=compare_native(PINNED_R1,ROOT/'tyres/output/reconstruction/r1-heldout045-slip25-native16-20261205-run1',R1OperatingPoint(deflection_m=.045,slip_ratio=.25))
            assert native['exact_physical_steps']==16
        report=dict(cases=cases,checks=dict(checker.counts),variants=variants,native=native,c_output_carried=True)
        (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(checks=dict(checker.counts),variants=variants,native_exact_steps=native and native['exact_physical_steps'])),flush=True)
    finally:runtime_force_phase.replay_prepared_contact=checker.reference
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--short',action='store_true');a=p.parse_args();main(a.out,a.short)
