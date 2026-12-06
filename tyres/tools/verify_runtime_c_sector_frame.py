"""Carried/native parity and direct-buffer timing for the C sector frame."""
from __future__ import annotations
from dataclasses import replace
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import pickle
import statistics
import struct
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from runtime_c_sector_frame import CSectorFrame,Input,Output
from runtime_r1_engine_v4 import from_tgm,advance
from runtime_r1_engine import _sector as python_sector
from runtime_calculated_model import PINNED_R1
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_prescribed_motion import prescribed_hub_motion
from tyres.reconstruction.runtime_sector_pow import sector_power
from compare_r1_v4_native import compare as compare_native

class CapturingSector(CSectorFrame):
    def frame(self,scene,header,pool,sides,prior_header,gas):
        self.last=(scene,bytes(header),pool,dict(sides),prior_header,gas)
        return super().frame(scene,header,pool,sides,prior_header,gas)


def direct_compare(adapter,args):
    scene,h,p,s,prior,gas=args
    pyh=bytearray(h);ch=bytearray(h)
    py=python_sector(scene,pyh,p,s,prior,gas)
    native=adapter.frame(scene,ch,p,s,prior,gas)
    assert pickle.dumps((bytes(pyh),py))==pickle.dumps((bytes(ch),native))
    return native


def verify(dll,out,*,iterations=200):
    out.mkdir(parents=True,exist_ok=True);start=time.perf_counter()
    adapter=CapturingSector(dll);cases=[]
    for name,height,slip,temp,steps in (
        ('cold50',.05,.5,298.15,16),('cold40',.04,0.,298.15,16),
        ('cold45',.045,.25,298.15,16),('warm45',.045,.25,363.15,256)):
        scene,x=from_tgm(PINNED_R1,scenario=R1OperatingPoint(deflection_m=height,slip_ratio=slip,gas_temperature_k=temp));y=x
        for i in range(1,steps+1):
            hub=prescribed_hub_motion(scene,i,scene.force.dt)
            x,row=advance(scene,x,hub,scene.force.dt)
            with adapter.installed():y,other=advance(scene,y,hub,scene.force.dt)
            assert pickle.dumps((x,row))==pickle.dumps((y,other)),(name,i)
        cases.append(dict(name=name,steps=steps,full_raw_state_and_row_exact=True))
        print(name,steps,'raw carried states/rows exact',flush=True)
    captured=adapter.last
    with adapter.installed():
        native=compare_native(PINNED_R1,ROOT/'tyres/output/reconstruction/r1-heldout045-slip25-native16-20261205-run1',
            R1OperatingPoint(deflection_m=.045,slip_ratio=.25))
    assert native['exact_physical_steps']==16,native['first_failure_step']
    print('native16 physical states exact',flush=True)

    # Actual late warm state, with source-caller flag/schedule variants.
    scene,h,p,s,prior,gas=captured
    variants=[]
    for name,thermal,wear,dt,phase in (
        ('normal',1,1,1/2400,40960),('thermal_off',0,1,1/2400,40960),
        ('wear_off',1,0,1/2400,40960),('no_selected',1,1,0.,0),
        ('multi_sector_wrap',1,1,1/300,7*65536)):
        hh=bytearray(h);pp=bytearray(prior);hh[0x13d0:0x13d2]=bytes((thermal,wear));struct.pack_into('<I',pp,0x3f8,phase)
        varied=replace(scene,force=replace(scene.force,dt=dt))
        value=direct_compare(adapter,(varied,bytes(hh),p,s,bytes(pp),gas))
        variants.append(dict(name=name,selected=value[3]['selected_sectors'],raw_buffers_exact=True))
    power_count=0
    for base in (0.,5e-324,1e-40,.01,1.,7.5,10.,100.,10000.):
        for exponent in (0.,.2,.3,.5,1.,2.,-.25):
            expected=sector_power(base,exponent).value;value=ct.c_double()
            assert adapter.power(base,exponent,ct.byref(value))==0
            assert struct.pack('<d',value.value)==struct.pack('<d',expected),(base,exponent)
            power_count+=1

    # Direct C API must not expose a partly updated output on invalid input.
    params=adapter.bind_scene(scene);params.gas_temperature=gas.temperature_k;params.gas_amount=gas.amount_mol;params.gas_cp=scene.cp.evaluate(gas.temperature_k)
    errors=[]
    for name in ('zero_cp','bad_cell','nan_thickness','overflow_gas_factor'):
        inp=Input.from_buffer_copy(params);hh=bytearray(h);pool=bytearray(p)
        if name=='zero_cp':inp.gas_cp=0.
        elif name=='bad_cell':struct.pack_into('<H',hh,0x400,72)
        elif name=='nan_thickness':struct.pack_into('<d',pool,0x30,float('nan'))
        else:inp.gas_factor=1e308;inp.gas_amount=1e-308
        output=Output();ct.memset(ct.byref(output),0xa5,ct.sizeof(output));before=bytes(output)
        status=adapter.call(ct.byref(inp),bytes(hh),bytes(pool),s['left'],s['right'],prior,ct.byref(output))
        assert status!=0 and bytes(output)==before,name
        errors.append(dict(name=name,status=status,output_unchanged=True))

    # Benchmark a frame that actually selects a sector, with all Python/C
    # boundary copies included. Baseline and C consume identical live input.
    pp=bytearray(prior);struct.pack_into('<I',pp,0x3f8,40960);prior=bytes(pp)
    params=adapter.bind_scene(scene);params.gas_temperature=gas.temperature_k;params.gas_amount=gas.amount_mol;params.gas_cp=scene.cp.evaluate(gas.temperature_k)
    direct_compare(adapter,(scene,h,p,s,prior,gas))
    timings={}
    for name,call in (
        ('python_sector',lambda:python_sector(scene,bytearray(h),p,s,prior,gas)),
        ('c_sector_with_adapter',lambda:adapter.frame(scene,bytearray(h),p,s,prior,gas))):
        values=[]
        for _ in range(5):
            begin=time.perf_counter()
            for _i in range(iterations):call()
            values.append((time.perf_counter()-begin)/iterations)
        timings[name]=dict(median_seconds=statistics.median(values),samples_seconds=values)
    timings['adapter_speedup']=timings['python_sector']['median_seconds']/timings['c_sector_with_adapter']['median_seconds']
    result=dict(dll=str(dll),dll_sha256=hashlib.sha256(Path(dll).read_bytes()).hexdigest(),
        cases=cases,raw_carried_steps=304,native16=native,variants=variants,power_bitwise_cases=power_count,
        invalid_atomic_cases=errors,timings=timings,calls=adapter.calls,sectors=adapter.sectors,
        elapsed_seconds=time.perf_counter()-start,scope='Existing fixed 72x7 source runtime sector stage; no generic tyre-native parity claim')
    (out/'report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(dict(raw_steps=304,native16=native['exact_physical_steps'],timings=timings),indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dll',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--iterations',type=int,default=200);a=p.parse_args()
    verify(a.dll.resolve(),a.out.resolve(),iterations=a.iterations)
