"""Standalone C heat/wear parity in actual source and captured-hub native runs."""
from __future__ import annotations
import argparse
import ctypes as ct
from collections import Counter
from dataclasses import asdict, is_dataclass
import hashlib
import json
import os
from pathlib import Path
import pickle
import random
import re
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from runtime_c_heat_wear import CHeatWear, MATERIAL_KEYS, State, TransferResult, PostInput, PostResult
from tyres.reconstruction.runtime_heat_wear import DepthState,transfer_depth_heat,remove_depth_material
from tyres.reconstruction.runtime_thermal_contact import pre_bristle_thermal,post_bristle_thermal
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyre_test_runtime import run
from compare_r1_v4_native import compare as native_compare

def exact(a,b,label):
    if is_dataclass(a): a=asdict(a);b=asdict(b)
    if isinstance(a,dict):
        assert a.keys()==b.keys(),label
        return sum(exact(a[k],b[k],label+'.'+k) for k in a)
    if isinstance(a,(tuple,list)):
        assert len(a)==len(b),label
        return sum(exact(x,y,f'{label}[{i}]') for i,(x,y) in enumerate(zip(a,b)))
    if isinstance(a,(int,float)):
        assert isinstance(b,(int,float)) and struct.pack('<d',a)==struct.pack('<d',b),(label,a,b)
        return 1
    assert a==b,(label,a,b)
    return 0

class CheckedHeatWear(CHeatWear):
    def __init__(self,dll):
        super().__init__(dll);self.phase='synthetic';self.checks=Counter();self.branches=Counter()
    def transfer_depth_heat(self,*args,**kwargs):
        actual=super().transfer_depth_heat(*args,**kwargs)
        self.checks[self.phase+'_depth_scalars']+=exact(actual,transfer_depth_heat(*args,**kwargs),'depth')
        return actual
    def remove_depth_material(self,*args,**kwargs):
        actual=super().remove_depth_material(*args,**kwargs)
        self.checks[self.phase+'_wear_scalars']+=exact(actual,remove_depth_material(*args,**kwargs),'wear')
        return actual
    def pre_bristle_thermal(self,*args,**kwargs):
        actual=super().pre_bristle_thermal(*args,**kwargs)
        self.checks[self.phase+'_pre_scalars']+=exact(actual,pre_bristle_thermal(*args,**kwargs),'pre')
        self.branches[self.phase+'_pre_'+('heat' if kwargs['thermal_enabled'] else 'disabled')]+=1
        self.branches[self.phase+'_load_'+('positive' if kwargs['effective_load_before_area']>0 else 'nonpositive')]+=1
        return actual
    def post_bristle_thermal(self,*args,**kwargs):
        actual=super().post_bristle_thermal(*args,**kwargs)
        self.checks[self.phase+'_post_scalars']+=exact(actual,post_bristle_thermal(*args,**kwargs),'post')
        self.branches[self.phase+'_post_'+(','.join(name for name,_ in actual.stages) or 'unchanged')]+=1
        return actual

def build(compiler,out):
    native=ROOT/'tyres/tools/native';source=native/'rf2_runtime_heat_wear.c'
    dll=out/'rf2_runtime_heat_wear.dll'
    flags=['-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-fast-math',
           '-ffp-contract=off','-fno-tree-vectorize','-msse2','-mno-avx']
    command=[str(compiler),*flags,'-shared',str(source),'-o',str(dll)]
    env=os.environ.copy();env['PATH']=str(compiler.parent)+os.pathsep+env.get('PATH','')
    result=subprocess.run(command,env=env,capture_output=True,text=True)
    if result.returncode: raise RuntimeError(result.stdout+result.stderr)
    assembly=subprocess.run([str(compiler.with_name('objdump.exe')),'-d',str(dll)],
        env=env,check=True,capture_output=True,text=True).stdout
    assert not re.search(r'\bv(?:f|fn)m(?:add|sub)[a-z0-9]+\b',assembly)
    sources=[source,source.with_suffix('.h'),native/'rf2_runtime_core.h']
    manifest=dict(schema=1,sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        artifacts={dll.name:hashlib.sha256(dll.read_bytes()).hexdigest()},
        compilers={str(compiler):hashlib.sha256(compiler.read_bytes()).hexdigest()},commands=[command])
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return dll

def synthetic(adapter):
    rng=random.Random(23680)
    material={key:.02 for key in MATERIAL_KEYS}
    material.update({'50':.000001,'68':.01,'70':100.,'88':.003})
    for i in range(256):
        state=DepthState(tuple(rng.uniform(290,420) for _ in range(5)),.01,100.,tuple(rng.uniform(.1,10) for _ in range(4)))
        adapter.transfer_depth_heat(state,rng.uniform(0,.01),material_178=.1,material_1a0=.2,material_1a8=.3,material_1b0=.4)
        adapter.remove_depth_material(state,rng.uniform(-.002,.02),**{'material_'+k:material[k] for k in ('80','88','90','180','188','190','198')})
        adapter.pre_bristle_thermal(state,thermal_enabled=bool(i%2),dt=1/2400,remaining_time_28=.002,
            normal_power_force=rng.uniform(-10,100),local_1898=.1,effective_load_before_area=float(i%3-1),
            temperature_1780=298.15,local_1650=.2,local_17e0=.3,material=material,
            runtime={'7e0':.3,'7e8':.4,'7f0':.5})
        adapter.post_bristle_thermal(state,thermal_enabled=bool(i%2),wear_enabled=bool(i%3),dt=1/2400,
            sliding_power_unscaled=(-1.,0.,1.,200.)[i%4],sliding_energy_multiplier=.8,damping_power=12.,
            log_coordinate=(-3.5,-.5,0.,.5,15.25,30.5,32.5)[i%7],abrasion_origin_a48=0.,abrasion_scale_a50=1.,
            abrasion_table=tuple(1.+j*.001 for j in range(32)),wear_grip_table=tuple(1.-j*.001 for j in range(32)),material=material)
    # Removal cap ties, zero thickness, negative signed input and reciprocal refresh.
    for amount in (-.01,-0.,0.,.01,1.):
        adapter.remove_depth_material(DepthState((300.,310.,320.,330.,340.),.01,100.,(1.,2.,3.,4.)),amount,
            material_80=2.,material_88=.02,material_90=3.,material_180=1.,material_188=.1,material_190=.2,material_198=2.)
    rejected=0
    for dt in (float('nan'),float('inf')):
        try: CHeatWear.transfer_depth_heat(adapter,state,dt,material_178=1.,material_1a0=1.,material_1a8=1.,material_1b0=1.)
        except ValueError: rejected+=1
        else: raise AssertionError('Nonfinite input admitted')
    # C ABI failures leave the caller-owned output bytes untouched.
    bad_state=State((ct.c_double*5)(300.,300.,300.,300.,300.),.01,100.,(ct.c_double*4)(1.,1.,1.,1.))
    target=TransferResult();ct.memset(ct.byref(target),0x5a,ct.sizeof(target));before=bytes(target)
    assert adapter.lib.rf2_rt_depth_transfer(ct.byref(bad_state),float('nan'),(ct.c_double*4)(1.,1.,1.,1.),ct.byref(target))!=0
    assert bytes(target)==before
    invalid=PostInput();invalid.state=bad_state;invalid.sliding_power=1.;invalid.energy_multiplier=1.
    invalid.log_coordinate=2147483648.;invalid.abrasion_scale=1.
    target=PostResult();ct.memset(ct.byref(target),0x5a,ct.sizeof(target));before=bytes(target)
    assert adapter.lib.rf2_rt_post_bristle_thermal(ct.byref(invalid),ct.byref(target))!=0
    assert bytes(target)==before
    rejected+=2
    return rejected

def verify(compiler,out):
    out.mkdir(parents=True,exist_ok=False)
    adapter=CheckedHeatWear(build(compiler,out));rejected=synthetic(adapter)
    tgm=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
    adapter.phase='native'
    with adapter.installed():
        native=native_compare(tgm,ROOT/'tyres/output/reconstruction/r1-heldout045-slip25-native16-20261205-run1',
                              R1OperatingPoint(deflection_m=.045,slip_ratio=.25))
    assert native['exact_physical_steps']==16
    print('native cold16: exact physical state',flush=True)
    adapter.phase='live_source';cases=[]
    for name,depth,slip,temp,steps in [('cold50',.05,.5,298.15,16),('cold40',.04,0.,298.15,16),
                                     ('cold45',.045,.25,298.15,16),('warm45',.045,.25,363.15,256)]:
        request=dict(model=str(tgm),programme=dict(steps=steps,deflection_m=depth,slip_ratio=slip,gas_temperature_k=temp))
        states=[]
        def remember(state,row): states.append(hashlib.sha256(pickle.dumps((state,row),protocol=5)).hexdigest())
        reference=run(request,observer=remember);index=0
        def check(state,row):
            nonlocal index
            assert hashlib.sha256(pickle.dumps((state,row),protocol=5)).hexdigest()==states[index],(name,index+1)
            index+=1
        with adapter.installed(): actual=run(request,observer=check)
        assert index==steps
        assert pickle.dumps(actual['result'])==pickle.dumps(reference['result'])
        assert pickle.dumps(actual['final_state'])==pickle.dumps(reference['final_state'])
        cases.append(dict(case=name,steps=steps,raw_carried_state_exact=True))
        print(name,steps,'raw carried states exact',flush=True)
    report=dict(cases=cases,scalar_checks=dict(adapter.checks),c_calls=adapter.calls,branches=dict(adapter.branches),
        native_cold16_captured_hub_physical_steps_exact=16,negative_cases_rejected=rejected,
        dll_sha256=adapter.sha256,source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (Path(__file__),Path(__file__).with_name('runtime_c_heat_wear.py'))},
        scope='Prepared C pre/post bristle thermal phases and sector depth transfer only. No existing backend edited. No new warm/native claim.')
    (out/'native-cold16.json').write_text(json.dumps(native,indent=2)+'\n')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args();verify(args.compiler.resolve(),args.out.resolve())
