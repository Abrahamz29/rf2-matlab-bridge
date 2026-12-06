"""Standalone post-force C step: carried raw-state and native-fixture parity.

Test-only boundary interception observes the reference caller's locals; production
uses the explicit typed ABI and never calls Python from the native stage.
"""
from __future__ import annotations
from contextlib import contextmanager
import argparse
import ctypes as ct
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import pickle
import struct
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools'),str(ROOT/'tyres/reconstruction')]
from runtime_c_primitives_adapter import (CRuntimePrimitives,Ring,Gas,Body,Coupling,
    Lookup,HeatCapacity,_pack,_unpack,_array)
from runtime_c_force_phase import ForcePhaseResult
import runtime_r1_engine as engine
from runtime_r1_engine_v4 import from_tgm,advance
from runtime_calculated_model import PINNED_R1
from tyres.reconstruction.lookup_query import query_lookup,R1_BOUNDARY_POLICY
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_prescribed_motion import prescribed_hub_motion
from compare_r1_v4_native import compare as compare_native
D=ct.c_double;U8=ct.c_uint8
class Config(ct.Structure):
    _fields_=[('lookup',ct.POINTER(Lookup)),('cp',ct.POINTER(HeatCapacity))]+[(k,D) for k in ('dt','gas_factor')]+[('stiffness',D*6),('damping',D*6),('external_acceleration',D*3)]
class Input(ct.Structure):
    _fields_=[('header',ct.POINTER(U8)),('header_size',ct.c_size_t),('force',ct.POINTER(ForcePhaseResult)),('ring',Ring),('gas',Gas),('hub',ct.POINTER(Body))]+[(k,D) for k in ('carcass_temperature','rotation_squared','sector_gas_temperature','previous_damping_power')]
class Result(ct.Structure):
    _fields_=[('header',U8*0x1408),('ring',Ring),('gas',Gas),('coupling',Coupling)]+[(k,D*3) for k in ('force','torque','local_mass_offset','old_world_offset','new_world_offset')]+[('has_hub',ct.c_int),('ring_integrated',ct.c_int)]
def exact(a,b,label):
    if isinstance(a,(tuple,list,ct.Array)):
        assert len(a)==len(b),label
        for i,(x,y) in enumerate(zip(a,b)):exact(x,y,f'{label}.{i}')
    else:assert struct.pack('<d',a)==struct.pack('<d',b),(label,a,b)
def exact_struct(c,p,label):
    for key,value in _unpack(c).items():exact(value,getattr(p,key),label+'.'+key)

class Checker:
    def __init__(self,dll):
        self.primitives=CRuntimePrimitives(dll);self.lib=self.primitives.lib
        self.call=self.lib.rf2_rt_step_finish;self.call.argtypes=[ct.POINTER(Config),ct.POINTER(Input),ct.POINTER(Result)];self.call.restype=ct.c_int
        self.pack=self.lib.rf2_rt_pack_ring_header;self.pack.argtypes=[ct.POINTER(U8),ct.c_size_t,ct.POINTER(Ring)];self.pack.restype=ct.c_int
        self.gas_reference=engine.update_gas_pressure;self.coupling_reference=engine.ring_body_coupling;self.frame_reference=engine.ring_frame_step
        self.calls=0;self.last=None
    def factory(self,doc):
        self.primitives.prepare_lookup(doc)
        return lambda q:query_lookup(doc,q,boundary_policy=R1_BOUNDARY_POLICY)
    def execute(self,local):
        scene=local['scene'];state=local['state'];force=local['force'];feedback=local['feedback']
        self.primitives.bind_scene(scene)
        config=Config(ct.pointer(self.primitives._lookup),ct.pointer(self.primitives._cp),local['dt'],scene.gas_factor,_array(scene.ring_spring),_array(scene.ring_damper),_array(scene.external_acceleration))
        phase=ForcePhaseResult();phase.active_count=len(force['active']);phase.cache_active_count=force['cache']['active_count'];phase.force=_array(force['force']);phase.tail.torque_after_tail=_array(force['torque'])
        for name,key in (('f88','f88'),('load','12d8'),('damped_load','12e0'),('axial_force','12e8'),('third_force','12f0')):setattr(phase.tail,name,feedback[key])
        header=(U8*0x1408).from_buffer_copy(local['header']);hub=_pack(Body,local['prescribed_hub_motion']) if local['prescribed_hub_motion'] is not None else None
        gas=state.gas
        source=Input(header,len(header),ct.pointer(phase),_pack(Ring,local['prepared'].state),Gas(gas.volume_m3,gas.amount_mol,gas.temperature_k,gas.absolute_pressure_pa),ct.pointer(hub) if hub is not None else None,local['mean'],local['rotation_squared'],local['gas_temperature'],state.damping_power)
        result=Result();code=self.call(ct.byref(config),ct.byref(source),ct.byref(result));assert code==0,code
        self.last=(config,source,result,scene,state,local['prepared'].state,local['prescribed_hub_motion']);self.calls+=1
        return result
    def gas(self,*args,**kwargs):
        local=sys._getframe(1).f_locals
        c=self.execute(local);expected=self.gas_reference(*args,**kwargs)
        for key,source in (('volume','volume_m3'),('amount','amount_mol'),('temperature','temperature_k'),('absolute_pressure','absolute_pressure_pa')):exact(getattr(c.gas,key),getattr(expected.state,source),key)
        return replace(expected,state=replace(expected.state,volume_m3=c.gas.volume,amount_mol=c.gas.amount,temperature_k=c.gas.temperature,absolute_pressure_pa=c.gas.absolute_pressure))
    def coupling(self,*args,**kwargs):
        expected=self.coupling_reference(*args,**kwargs);c=self.last[2].coupling
        exact_struct(c.ring,expected.ring,'coupled_ring')
        if expected.body is not None:exact_struct(c.body,expected.body,'hub')
        exact(c.sector_heat,expected.sector_heat,'heat');exact(c.damping_power,expected.damping_power,'power')
        return replace(expected,ring=replace(expected.ring,**_unpack(c.ring)),body=None if expected.body is None else replace(expected.body,**_unpack(c.body)),sector_heat=tuple(c.sector_heat),damping_power=c.damping_power)
    def frame(self,*args,**kwargs):
        expected=self.frame_reference(*args,**kwargs);c=self.last[2]
        exact_struct(c.ring,expected.state,'ring');exact(c.force,expected.force,'force');exact(c.torque,expected.torque,'torque')
        for name in ('local_mass_offset','old_world_offset','new_world_offset'):
            if getattr(expected,name) is not None:exact(getattr(c,name),getattr(expected,name),name)
        header=bytearray(sys._getframe(1).f_locals['header']);engine._pack_ring(header,expected.state)
        struct.pack_into('<3d',header,0xe20,*expected.force);struct.pack_into('<3d',header,0xf38,*expected.torque)
        assert bytes(c.header)==bytes(header),'full final header'
        return replace(expected,state=replace(expected.state,**_unpack(c.ring)),force=tuple(c.force),torque=tuple(c.torque))
    def variants(self):
        cfg,src,_,scene,state,ring_template,hub_template=self.last
        results=[]
        for name in ('rigid_disabled','thermal_disabled','uncoupled','nonzero_first_moments','signed_zero_moments'):
            config=Config.from_buffer_copy(cfg);source=Input.from_buffer_copy(src)
            header=bytearray(ct.string_at(src.header,src.header_size))
            if name=='rigid_disabled':header[0x13d2]=0
            if name=='thermal_disabled':header[0x13d0]=0
            if name=='uncoupled':source.hub=ct.POINTER(Body)()
            if name in ('nonzero_first_moments','signed_zero_moments'):
                for j in range(8):struct.pack_into('<3d',header,0x420+j*0x60,*((.0001*(j+1),-.00002*(j+1),.00003*j) if name=='nonzero_first_moments' else (0.,-0.,0.)))
                if name=='nonzero_first_moments':config.external_acceleration=_array((.3,-9.81,-.2))
            owned=(U8*0x1408).from_buffer_copy(header);source.header=owned;c=Result()
            code=self.call(ct.byref(config),ct.byref(source),ct.byref(c));assert code==0,(name,code)
            gas=replace(state.gas,volume_m3=source.gas.volume,amount_mol=source.gas.amount,temperature_k=source.sector_gas_temperature,absolute_pressure_pa=source.gas.absolute_pressure)
            g=self.gas_reference(gas,thermal_enabled=bool(header[0x13d0]),cp=scene.cp,gas_factor_1268=config.gas_factor,carcass_temperature=source.carcass_temperature,rotation_squared=source.rotation_squared,contact_normal_load=source.force.contents.tail.load,volume_coefficients=lambda p,t,w:scene.lookup((p,t,w))['coefficients_float64']).state
            for a,b in (('volume','volume_m3'),('amount','amount_mol'),('temperature','temperature_k'),('absolute_pressure','absolute_pressure_pa')):exact(getattr(c.gas,a),getattr(g,b),name+'.gas')
            struct.pack_into('<4d',header,0x12b0,g.volume_m3,g.amount_mol,g.temperature_k,g.absolute_pressure_pa)
            ring=replace(ring_template,**_unpack(source.ring))
            body=engine.CoupledBody(ring.position,ring.velocity,ring.orientation,ring.angular_velocity,tuple(source.force.contents.force),tuple(source.force.contents.tail.torque_after_tail))
            coupling=self.coupling_reference(body,None if not source.hub else replace(hub_template,**_unpack(source.hub.contents)),dt=config.dt,coefficients12=struct.unpack_from('<12f',header,0x1050),stiffness6=tuple(config.stiffness),damping6=tuple(config.damping),sector_heat=tuple(struct.unpack_from('<d',header,0x458+i*0x60)[0] for i in range(8)),previous_damping_power=source.previous_damping_power)
            exact_struct(c.coupling.ring,coupling.ring,name+'.coupling')
            if coupling.body is not None:exact_struct(c.coupling.body,coupling.body,name+'.hub')
            exact(c.coupling.sector_heat,coupling.sector_heat,name+'.heat');exact(c.coupling.damping_power,coupling.damping_power,name+'.power')
            for i,v in enumerate(coupling.sector_heat):struct.pack_into('<d',header,0x458+i*0x60,v)
            frame=self.frame_reference(ring,config.dt,coupling.ring.force,coupling.ring.torque,enabled=bool(header[0x13d2]),mass=struct.unpack_from('<d',header,0xe18)[0],sector_first_moments=tuple(struct.unpack_from('<3d',header,0x420+i*0x60) for i in range(8)),external_acceleration=tuple(config.external_acceleration))
            exact_struct(c.ring,frame.state,name+'.ring');exact(c.force,frame.force,name+'.force');exact(c.torque,frame.torque,name+'.torque')
            engine._pack_ring(header,frame.state);struct.pack_into('<3d',header,0xe20,*frame.force);struct.pack_into('<3d',header,0xf38,*frame.torque)
            assert bytes(c.header)==bytes(header),name+'.header'
            results.append(name)
        for name in ('invalid_dt','invalid_size','invalid_ring'):
            config=Config.from_buffer_copy(cfg);source=Input.from_buffer_copy(src)
            if name=='invalid_dt':config.dt=-1.
            if name=='invalid_size':source.header_size=0
            if name=='invalid_ring':source.ring.position[0]=float('nan')
            c=Result();ct.memset(ct.byref(c),0xa5,ct.sizeof(c));old=bytes(c)
            assert self.call(ct.byref(config),ct.byref(source),ct.byref(c))<0 and bytes(c)==old
            results.append(name+' atomic')
        return results
    @contextmanager
    def installed(self):
        engine.update_gas_pressure=self.gas;engine.ring_body_coupling=self.coupling;engine.ring_frame_step=self.frame
        try:yield
        finally:engine.update_gas_pressure=self.gas_reference;engine.ring_body_coupling=self.coupling_reference;engine.ring_frame_step=self.frame_reference

def build(out):
    out.mkdir(parents=True,exist_ok=True);native=ROOT/'tyres/tools/native';compiler=Path('C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe');dll=out/'rf2_runtime_step_finish.dll'
    sources=[native/('rf2_runtime_'+name+'.c') for name in ('step_finish','core','bristle')]
    command=[str(compiler),'-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-fast-math','-ffp-contract=off','-fno-tree-vectorize','-msse2','-mno-avx','-shared',*map(str,sources),'-o',str(dll)]
    env=os.environ.copy();env['PATH']=str(compiler.parent)+os.pathsep+env.get('PATH','');p=subprocess.run(command,env=env,capture_output=True,text=True)
    if p.returncode:raise RuntimeError(p.stderr)
    tracked=sources+[p.with_suffix('.h') for p in sources]
    (out/'manifest.json').write_text(json.dumps(dict(commands=[command],sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked},artifacts={dll.name:hashlib.sha256(dll.read_bytes()).hexdigest()}),indent=2))
    return dll
def main(out,short=False):
    checker=Checker(build(out));cases=[]
    for name,height,slip,temp,steps in (('cold50',.05,.5,298.15,16),('cold40',.04,0.,298.15,16),('cold45',.045,.25,298.15,16),('warm45',.045,.25,363.15,256)):
        if short:steps=min(steps,2)
        scene,x=from_tgm(PINNED_R1,scenario=R1OperatingPoint(deflection_m=height,slip_ratio=slip,gas_temperature_k=temp),lookup_factory=checker.factory);y=x
        for step in range(1,steps+1):
            hub=prescribed_hub_motion(scene,step,scene.force.dt)
            x,row=advance(scene,x,hub,scene.force.dt)
            with checker.installed():y,other=advance(scene,y,hub,scene.force.dt)
            assert pickle.dumps((x,row))==pickle.dumps((y,other)),(name,step)
        cases.append(dict(name=name,steps=steps,raw_state_and_row_exact=True));print(name,steps,'exact',flush=True)
    native=None;variants=checker.variants()
    if not short:
        with checker.installed():native=compare_native(PINNED_R1,ROOT/'tyres/output/reconstruction/r1-heldout045-slip25-native16-20261205-run1',R1OperatingPoint(deflection_m=.045,slip_ratio=.25))
        assert native['exact_physical_steps']==16
    report=dict(cases=cases,native=native,calls=checker.calls,variants=variants)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(cases=cases,native_exact=native and native['exact_physical_steps'],calls=checker.calls)),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True,type=Path);p.add_argument('--short',action='store_true');a=p.parse_args();main(a.out,a.short)
