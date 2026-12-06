"""Compare resident C R1 series frames to source reconstruction, raw bit for bit."""
from __future__ import annotations
import argparse
import base64
import ctypes as ct
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools'),str(ROOT/'tyres/reconstruction')]
from prepare_r1_mex_series import R1State,ForcePhaseConfig,SectorInput,Node,_state
from runtime_c_primitives_adapter import Ring,Gas,Body,Axis,Lookup,HeatCapacity,_pack,_unpack
from runtime_c_collision_frame import CollisionConfig
from runtime_r1_engine_v4 import from_tgm,advance
from runtime_calculated_model import PINNED_R1
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_prescribed_motion import prescribed_hub_motion
from tyres.reconstruction.runtime_ttool_hub_controller import initial_hub_state,coupled_hub_input,advance_hub_controller
D=ct.c_double;U16=ct.c_uint16;Q=ct.c_uint64
class Model(ct.Structure):
    _fields_=[('lookup',ct.POINTER(Lookup)),('cp',ct.POINTER(HeatCapacity)),('force',ct.POINTER(ForcePhaseConfig)),('sector',ct.POINTER(SectorInput)),('base_ring_mass',D)]
class Case(ct.Structure):
    _fields_=[('initial',ct.POINTER(R1State)),('collision',CollisionConfig),('hub_initial',Body),('controlled_hub_initial',Ring),('stiffness',D*6),('damping',D*6),('external_acceleration',D*3)]+[(k,D) for k in ('camber_deg','longitudinal_velocity','slip_ratio','nominal_radius','goal_load')]+[('steps',ct.c_size_t),('first_sample',ct.c_size_t),('free_rolling',ct.c_int)]
class Sample(ct.Structure):
    _fields_=[(k,D*3) for k in ('force','torque','hub_force','hub_torque','hub_position','hub_angular_velocity','ring_position','ring_velocity','ring_angular_velocity')]+[(k,D) for k in ('absolute_pressure','gas_temperature','gas_volume','carcass_temperature','max_accumulated_wear')]+[('active_count',ct.c_size_t)]
class Error(ct.Structure):
    _fields_=[('case_index',ct.c_size_t),('step',ct.c_size_t)]+[(k,ct.c_int) for k in ('stage','detail','pool_index')]
class Motion(ct.Structure):
    _fields_=[('initial',Body)]+[(k,D) for k in ('dt','spin','sine_camber','cosine_camber')]+[('tilted',ct.c_int)]
class Statistics(ct.Structure):
    _fields_=[(k,D*3) for k in ('mean_force','mean_torque','mean_hub_force','mean_hub_torque')]+[(k,D) for k in ('setup_seconds','physics_seconds','collection_seconds')]+[('steps',ct.c_size_t),('sample_count',ct.c_size_t),('hub_controlled',ct.c_int),('controlled_hub_final',Ring)]
class CaseResult(ct.Structure):
    _fields_=[('trajectory',ct.POINTER(Sample)),('final_state',ct.POINTER(R1State)),('statistics',Statistics)]

def raw(desc):return base64.b64decode(desc['data'],validate=True)
def arr(desc):
    types={'double':D,'single':ct.c_float,'uint8':ct.c_uint8,'uint16':U16,'uint32':ct.c_uint32,'uint64':Q};kind=types[desc['dtype']];data=raw(desc)
    return (kind*(len(data)//ct.sizeof(kind))).from_buffer_copy(data)
def scalar(desc):return arr(desc)[0]
def bind_package(path):
    doc=json.loads(path.read_text());m=doc['model'];owners=[]
    def own(value):owners.append(value);return value
    b=arr(m['lookupBounds']);axes=(Axis*3)()
    for i,desc in enumerate(m['lookupAxes']):
        a=own(arr(desc));axes[i]=Axis(len(a),a,*b[i*4:i*4+4])
    table=own(arr(m['runtime52']));lookup=own(Lookup(axes,len(table)//52,table))
    cpaxis=own(arr(m['cpAxis']));cpvalues=own(arr(m['cpValues']));cp=own(HeatCapacity(len(cpvalues),cpaxis,cpvalues,arr(m['cpBounds'])))
    force=own(ForcePhaseConfig.from_buffer_copy(raw(m['forceConfig'])));sector=own(SectorInput.from_buffer_copy(raw(m['sectorConfig'])))
    model=Model(ct.pointer(lookup),ct.pointer(cp),ct.pointer(force),ct.pointer(sector),scalar(m['baseRingMass']))
    cases=[]
    for d in doc['cases']:
        state=own(R1State.from_buffer_copy(raw(d['state'])));top=own((Node*(len(raw(d['collisionTopology']))//ct.sizeof(Node))).from_buffer_copy(raw(d['collisionTopology'])))
        collision=CollisionConfig(own(arr(d['collisionAngles'])),own(arr(d['collisionSourceToSlot'])),own(arr(d['collisionPoolIds'])),top,len(top),own(arr(d['collisionTriangles'])),scalar(d['bristleDepth']),arr(d['collisionPrimitives']),scalar(d['candidateBegin']),scalar(d['candidateCapacity']),arr(d['queryVector']))
        cases.append(Case(ct.pointer(state),collision,Body.from_buffer_copy(raw(d['hubInitial'])),Ring.from_buffer_copy(raw(d['controlledHubInitial'])),arr(d['stiffness']),arr(d['damping']),arr(d['externalAcceleration']),*arr(d['controls']),scalar(d['steps']),scalar(d['firstSample']),d['freeRolling']))
    return doc,model,cases,owners
def bytes_exact(actual,expected,label):
    actual=bytes(actual);expected=bytes(expected)
    if actual!=expected:
        offset=next((i for i,(a,b) in enumerate(zip(actual,expected)) if a!=b),min(len(actual),len(expected)))
        lo=max(0,(offset//8)*8);hi=min(lo+8,len(actual),len(expected))
        raise AssertionError(dict(field=label,byte_offset=offset,record=offset//0x108 if label=='pool' else None,actual_hex=actual[lo:hi].hex(),expected_hex=expected[lo:hi].hex(),actual_size=len(actual),expected_size=len(expected)))
def exact(a,b,label):
    if isinstance(a,(tuple,list,ct.Array)):
        assert len(a)==len(b),label
        for i,(x,y) in enumerate(zip(a,b)):exact(x,y,f'{label}.{i}')
    else:bytes_exact(struct.pack('<d',a),struct.pack('<d',b),label)
def compare_state(actual,expected):
    ref=_state(expected)
    for key in ('header','pool','left','right','written_logs'):bytes_exact(getattr(actual,key),getattr(ref,key),key)
    for key in ('step','active_count','cache_capacity','removal_scratch'):assert getattr(actual,key)==getattr(ref,key),(key,getattr(actual,key),getattr(ref,key))
    for key,n in (('active',actual.active_count),('cache_permutation',actual.cache_capacity),('cache_allocation',actual.cache_capacity*0x60)):bytes_exact(bytes(getattr(actual,key))[:n*ct.sizeof(getattr(actual,key)._type_)],bytes(getattr(ref,key))[:n*ct.sizeof(getattr(ref,key)._type_)],key)
    for key,v in _unpack(actual.ring).items():exact(v,getattr(expected.ring,key),'ring.'+key)
    for key,other in (('volume','volume_m3'),('amount','amount_mol'),('temperature','temperature_k'),('absolute_pressure','absolute_pressure_pa')):exact(getattr(actual.gas,key),getattr(expected.gas,other),'gas.'+key)
    exact(actual.damping_power,expected.damping_power,'damping_power')
def compare_sample(s,state,row,hub,initial_thickness):
    for key,v in (('force',row['force']),('torque',row['torque']),('hub_force',row['hub_reaction_force']),('hub_torque',row['hub_reaction_torque']),('hub_position',hub.position),('hub_angular_velocity',hub.angular_velocity),('ring_position',state.ring.position),('ring_velocity',state.ring.velocity),('ring_angular_velocity',state.ring.angular_velocity),('absolute_pressure',state.gas.absolute_pressure_pa),('gas_temperature',state.gas.temperature_k),('gas_volume',state.gas.volume_m3),('active_count',len(state.active))):exact(getattr(s,key),v,'sample.'+key)
    weighted=struct.unpack_from('<d',state.header,0x450)[0]
    for i in range(1,8):weighted=weighted+struct.unpack_from('<d',state.header,0x450+i*0x60)[0]
    exact(s.carcass_temperature,weighted*struct.unpack_from('<d',state.header,0x3f0)[0],'sample.carcass')
    wear=max(0.,max(x-struct.unpack_from('<d',state.pool,i*0x108+0x30)[0] for i,x in enumerate(initial_thickness)))
    exact(s.max_accumulated_wear,wear,'sample.wear')
def signatures(lib):
    signatures={
        'rf2_rt_r1_create':[ct.POINTER(Model),ct.POINTER(ct.c_void_p)],'rf2_rt_r1_bind_case':[ct.c_void_p,ct.POINTER(Case)],
        'rf2_rt_r1_step':[ct.c_void_p,ct.POINTER(R1State),ct.POINTER(Body),ct.POINTER(Sample),ct.POINTER(Error)],
        'rf2_rt_r1_series':[ct.c_void_p,ct.POINTER(Case),ct.c_size_t,ct.POINTER(CaseResult),ct.POINTER(Error)],
        'rf2_rt_hub_motion_prepare':[ct.POINTER(Body),D,D,D,D,D,ct.POINTER(Motion)],'rf2_rt_hub_motion_query':[ct.POINTER(Motion),ct.c_size_t,ct.POINTER(Body)],
        'rf2_rt_hub_control_input':[ct.POINTER(Ring),ct.POINTER(Body)],'rf2_rt_hub_control_step':[ct.POINTER(Ring),ct.POINTER(Body),D,D,ct.c_int,ct.POINTER(Ring)]}
    for name,args in signatures.items():getattr(lib,name).argtypes=args;getattr(lib,name).restype=ct.c_int
    lib.rf2_rt_r1_destroy.argtypes=[ct.c_void_p];lib.rf2_rt_r1_destroy.restype=None
def verify(dll,packages,out,mixed_steps,shared_python_hub=False):
    out.mkdir(parents=True,exist_ok=True);lib=ct.CDLL(str(dll.resolve()));signatures(lib);report=dict(dll=str(dll),dll_sha256=hashlib.sha256(dll.read_bytes()).hexdigest(),shared_python_hub=shared_python_hub,cases=[],first_mismatch=None);started=time.perf_counter()
    try:
        for package in packages:
            doc,model,cases,owners=bind_package(package);handle=ct.c_void_p();assert lib.rf2_rt_r1_create(ct.byref(model),ct.byref(handle))==0
            try:
                for ci,case in enumerate(cases):
                    programme=doc['requestProgramme'][ci];values=dict(deflection_m=.045,slip_ratio=.25);values.update({k:v for k,v in programme.items() if k not in ('steps','goal_load_n','free_rolling','hub_rotation_counter')})
                    scene,ref=from_tgm(PINNED_R1,scenario=R1OperatingPoint(**values));actual=R1State.from_buffer_copy(case.initial.contents)
                    compare_state(actual,ref);assert lib.rf2_rt_r1_bind_case(handle,ct.byref(case))==0
                    count=max(case.steps,mixed_steps) if len(cases)>1 else case.steps;case.steps=count
                    controlled=case.goal_load>0 or case.free_rolling;controlled_c=Ring.from_buffer_copy(case.controlled_hub_initial)
                    controlled_py=initial_hub_state(scene.hub_initial,rotation_counter=programme.get('hub_rotation_counter',0)) if controlled else None
                    motion=Motion();assert lib.rf2_rt_hub_motion_prepare(ct.byref(case.hub_initial),scene.force.dt,case.camber_deg,case.longitudinal_velocity,case.slip_ratio,case.nominal_radius,ct.byref(motion))==0
                    thickness=[struct.unpack_from('<d',ref.pool,i*0x108+0x30)[0] for i in range(504)];samples=[]
                    for step in range(1,count+1):
                        report['current']=dict(package=str(package),case=ci,step=step)
                        hub=Body();code=lib.rf2_rt_hub_control_input(ct.byref(controlled_c),ct.byref(hub)) if controlled else lib.rf2_rt_hub_motion_query(ct.byref(motion),step,ct.byref(hub));assert code==0
                        pyhub=coupled_hub_input(controlled_py) if controlled else prescribed_hub_motion(scene,step,scene.force.dt)
                        if shared_python_hub:hub=_pack(Body,pyhub)
                        else:bytes_exact(bytes(hub),bytes(_pack(Body,pyhub)),'hub_input')
                        sample=Sample();error=Error();code=lib.rf2_rt_r1_step(handle,ct.byref(actual),ct.byref(hub),ct.byref(sample),ct.byref(error));assert code==0,dict(code=code,stage=error.stage,detail=error.detail,pool=error.pool_index)
                        ref,row=advance(scene,ref,pyhub,scene.force.dt);compare_state(actual,ref);compare_sample(sample,ref,row,pyhub,thickness);samples.append(bytes(sample))
                        if controlled:
                            reaction=Body.from_buffer_copy(hub);reaction.force=sample.hub_force;reaction.torque=sample.hub_torque
                            assert lib.rf2_rt_hub_control_step(ct.byref(controlled_c),ct.byref(reaction),scene.force.dt,case.goal_load,case.free_rolling,ct.byref(controlled_c))==0
                            controlled_py=advance_hub_controller(controlled_py,reaction_force=row['hub_reaction_force'],reaction_torque=row['hub_reaction_torque'],goal_load_n=case.goal_load,free_rolling=bool(case.free_rolling)).state
                            for key,v in _unpack(controlled_c).items():exact(v,getattr(controlled_py,key),'controlled_hub.'+key)
                        if step%100==0:print(package.stem,ci,step,'raw exact',flush=True)
                    # Check the opaque series loop uses the same hub ordering and samples.
                    if not shared_python_hub:
                        trace=(Sample*count)();final=R1State();result=CaseResult(trace,ct.pointer(final));error=Error()
                        assert lib.rf2_rt_r1_series(handle,ct.byref(case),1,ct.byref(result),ct.byref(error))==0,(error.stage,error.detail)
                        compare_state(final,ref)
                        for i,b in enumerate(samples):bytes_exact(bytes(trace[i]),b,f'series.sample.{i+1}')
                        assert result.statistics.sample_count==count-case.first_sample+1
                        for sample_key,mean_key in (('force','mean_force'),('torque','mean_torque'),('hub_force','mean_hub_force'),('hub_torque','mean_hub_torque')):
                            mean=[0.,0.,0.]
                            for sample in trace[case.first_sample-1:]:
                                for axis in range(3):mean[axis]+=getattr(sample,sample_key)[axis]
                            mean=[x/result.statistics.sample_count for x in mean]
                            exact(getattr(result.statistics,mean_key),mean,'series.'+mean_key)
                        if controlled:
                            for key,v in _unpack(result.statistics.controlled_hub_final).items():exact(v,getattr(controlled_py,key),'series.controlled_hub.'+key)
                    report['cases'].append(dict(package=str(package),case=ci,steps=count,controlled_hub=bool(controlled),raw_frames_exact=True,all_sample_bits_exact=True,series_trace_and_final_exact=not shared_python_hub,header_sha256=hashlib.sha256(bytes(actual.header)).hexdigest(),pool_sha256=hashlib.sha256(bytes(actual.pool)).hexdigest()))
                    print(package.stem,ci,count,'raw frames exact'+(' (shared hub control)' if shared_python_hub else '; series samples/final/means exact'),flush=True)
            finally:lib.rf2_rt_r1_destroy(handle)
    except Exception as e:
        report['first_mismatch']=dict(context=report.get('current'),exception=repr(e));raise
    finally:
        report['elapsed_seconds']=time.perf_counter()-started;(out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(cases=len(report['cases']),steps=sum(x['steps'] for x in report['cases']),elapsed=report['elapsed_seconds'])),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--dll',required=True,type=Path);p.add_argument('--package',required=True,type=Path,action='append');p.add_argument('--out',required=True,type=Path);p.add_argument('--mixed-steps',type=int,default=16);p.add_argument('--shared-python-hub',action='store_true');a=p.parse_args();verify(a.dll,a.package,a.out,a.mixed_steps,a.shared_python_hub)
