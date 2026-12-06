"""Verify standalone C geometry/normal-load kernels in real source callers."""
from __future__ import annotations
import argparse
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

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'tyres/tools')]
from runtime_c_contact_geometry import CContactGeometry
from tyres.reconstruction.runtime_contact_geometry import prepare_contact_geometry
from tyres.reconstruction.runtime_contact_load import normal_contact_load
from tyre_test_runtime import run
from compare_native_first_bristle import compare as native_bristle_compare
from compare_r1_v4_native import compare as native_step_compare
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint

def _flatten(value):
    if is_dataclass(value):
        value = asdict(value)
    if isinstance(value,dict):
        return [v for part in value.values() for v in _flatten(part)]
    if isinstance(value,(tuple,list)):
        return [v for part in value for v in _flatten(part)]
    return [value]

def exact(actual, expected, label):
    a,b = _flatten(actual),_flatten(expected)
    assert len(a)==len(b), label
    for i,(x,y) in enumerate(zip(a,b)):
        assert struct.pack('<d',x)==struct.pack('<d',y), (label,i,x,y)
    return len(a)

class CheckedContact(CContactGeometry):
    def __init__(self,dll):
        super().__init__(dll)
        self.phase = 'synthetic'
        self.checked = Counter()
    def geometry(self,**kwargs):
        expected = prepare_contact_geometry(**kwargs)
        actual = super().geometry(**kwargs)
        self.checked[self.phase+'_geometry_scalars'] += exact(actual,expected,'geometry')
        return actual
    def normal_load(self,**kwargs):
        expected = normal_contact_load(**kwargs)
        actual = super().normal_load(**kwargs)
        self.checked[self.phase+'_normal_scalars'] += exact(actual,expected,'normal load')
        return actual

def build(compiler,out):
    native = ROOT/'tyres/tools/native'
    source = native/'rf2_runtime_contact_geometry.c'
    dll = out/'rf2_runtime_contact_geometry.dll'
    flags = ['-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-fast-math',
             '-ffp-contract=off','-fno-tree-vectorize','-msse2','-mno-avx']
    command = [str(compiler),*flags,'-shared',str(source),'-o',str(dll)]
    env = os.environ.copy()
    env['PATH'] = str(compiler.parent)+os.pathsep+env.get('PATH','')
    subprocess.run(command,env=env,check=True,capture_output=True,text=True)
    assembly = subprocess.run([str(compiler.with_name('objdump.exe')),'-d',str(dll)],
        env=env,check=True,capture_output=True,text=True).stdout
    assert not re.search(r'\bv(?:f|fn)m(?:add|sub)[a-z0-9]+\b',assembly)
    sources = [source,source.with_suffix('.h'),native/'rf2_runtime_core.h']
    manifest = dict(schema=1,sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        artifacts={dll.name:hashlib.sha256(dll.read_bytes()).hexdigest()},
        compilers={str(compiler):hashlib.sha256(compiler.read_bytes()).hexdigest()},commands=[command])
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return dll

def verify(compiler,out):
    out.mkdir(parents=True,exist_ok=False)
    dll = build(compiler,out)
    adapter = CheckedContact(dll)
    rng = random.Random(9207)
    base = dict(axis_a=(1.,0.,0.),axis_b=(0.,1.,0.),axis_c=(0.,0.,1.),
        ring_center=(0.,2.,0.),normal=(0.,1.,0.),plane_constant=0.,
        geometry_pairs=((-1.,0.),(-.5,.5),(1.,0.)),profile_float4=(.25,4.,0.,0.),
        material_thickness_68=.1,remaining_thickness_30=.1)
    for overrides in ({},dict(axis_a=(0.,1.,0.)),
        dict(profile_float4=(.1,4.,.5,2.),material_thickness_68=.5,remaining_thickness_30=.25),
        dict(ring_center=(2.**54,0.,0.),normal=(1e-16,1.,0.),plane_constant=1.,
             profile_float4=(-2.**54,0.,0.,0.)),
        dict(axis_a=(-0.,1.,-0.),normal=(0.,1.,-0.))):
        adapter.geometry(**dict(base,**overrides))
    for i in range(256):
        v = lambda:tuple(rng.uniform(-2.,2.) for _ in range(3))
        geometry = dict(axis_a=v(),axis_b=v(),axis_c=v(),ring_center=v(),normal=v(),
            plane_constant=rng.uniform(-2,2),geometry_pairs=tuple((rng.uniform(-1,1),rng.uniform(-1,1)) for _ in range(3)),
            profile_float4=tuple(rng.uniform(-1,1) for _ in range(4)),
            material_thickness_68=rng.uniform(0,.1),remaining_thickness_30=rng.uniform(0,.1))
        result = adapter.geometry(**geometry)
        adapter.normal_load(projected_point=result.projected_points[i%3],ring_center=geometry['ring_center'],
            angular_velocity=v(),linear_velocity=v(),tangent0=result.tangent0,normal=result.normal,tangent1=result.tangent1,
            patch_half_load=rng.uniform(-20,20),runtime_1260=rng.uniform(-2,2),material_220=rng.uniform(0,20),state_code=i%3)
    for speed in (-2.,-1.,-0.,0.,1.,2.):
        for state in (0,1,2):
            adapter.normal_load(projected_point=(0.,0.,0.),ring_center=(0.,0.,0.),
                angular_velocity=(0.,0.,0.),linear_velocity=(0.,speed,0.),
                tangent0=(1.,0.,0.),normal=(0.,1.,0.),tangent1=(0.,0.,1.),
                patch_half_load=-0.,runtime_1260=2.,material_220=2.,state_code=state)
    rejected = 0
    for overrides in (dict(profile_float4=(1e300,0.,0.,0.)),
                      dict(normal=(float('nan'),0.,1.)),dict(geometry_pairs=((0.,1.),))):
        try:
            CContactGeometry.geometry(adapter,**dict(base,**overrides))
        except ValueError:
            rejected += 1
        else:
            raise AssertionError('Invalid geometry accepted')
    fixture = ROOT/'tyres/output/reconstruction'
    tgm = ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
    adapter.phase = 'native'
    with adapter.installed():
        replay = native_bristle_compare(tgm,fixture/'r1-runtime52.json',
            fixture/'r1-native-bristle0-before-20261122/qsa-snapshot.json',
            fixture/'r1-native-bristle0-after-20261122/qsa-snapshot.json',
            fixture/'native/rf2_rsqrtss.dll')
        native = native_step_compare(tgm,fixture/'r1-heldout045-slip25-native16-20261205-run1',
                                    R1OperatingPoint(deflection_m=.045,slip_ratio=.25))
    assert replay['state_matches']==replay['compared_bristles']==29
    assert all(replay[k]==0. for k in ('maximum_anchor_error','maximum_history_velocity_error','maximum_micro_history_error'))
    assert native['exact_physical_steps']==16
    adapter.phase = 'live_source'
    cases = []
    for name,depth,slip,temp,steps in [('cold50',.05,.5,298.15,16),('cold40',.04,0.,298.15,16),
                                     ('cold45',.045,.25,298.15,16),('warm45',.045,.25,363.15,256)]:
        request = dict(model=str(tgm),programme=dict(steps=steps,deflection_m=depth,slip_ratio=slip,gas_temperature_k=temp))
        states = []
        def remember(state,row):
            states.append(hashlib.sha256(pickle.dumps((state,row),protocol=5)).hexdigest())
        reference = run(request,observer=remember)
        index = 0
        def check(state,row):
            nonlocal index
            assert hashlib.sha256(pickle.dumps((state,row),protocol=5)).hexdigest()==states[index],(name,index+1)
            index += 1
        with adapter.installed():
            actual = run(request,observer=check)
        assert index==steps
        assert pickle.dumps(actual['result'])==pickle.dumps(reference['result'])
        assert pickle.dumps(actual['final_state'])==pickle.dumps(reference['final_state'])
        cases.append(dict(case=name,steps=steps,raw_carried_state_exact=True))
        print(name,steps,'raw carried states exact',flush=True)
    report = dict(cases=cases,scalar_checks=dict(adapter.checked),c_calls=adapter.calls,
        native_first_bristle_states_exact=29,native_cold16_captured_hub_physical_steps_exact=16,
        native_first_bristle_artifacts=replay['artifacts'],negative_cases_rejected=rejected,
        dll_sha256=adapter.sha256,source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__),Path(__file__).with_name('runtime_c_contact_geometry.py'))},
        scope='C prepared contact geometry and projected-point normal load only. Source paired geometry and all downstream physics preserved. No existing backend was edited or enabled by this test.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args = parser.parse_args()
    verify(args.compiler.resolve(),args.out.resolve())
