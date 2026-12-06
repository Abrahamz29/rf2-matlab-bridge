"""True sector holdouts on two regular full-grid structural load paths."""
from pathlib import Path
import os
import sys
import json
import hashlib
import ctypes as ct
from time import perf_counter
from dataclasses import asdict,replace
from math import comb
for env_name in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[env_name]='1'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools'),str(ROOT/'tyres/output/python-mat-v5')]
import numpy as np
from tyres.tools import tyre_build_grid as grid
from tyres.tools.tyre_build_backend import source_controls,NATIVE
from tyres.tools.tyre_build_structure_mesh import load_source_preparation
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_patch_resident import ResidentPatch,PatchWorkspaceLibrary
from tyres.reconstruction.native_structural_schedule import NativeStructuralSchedule
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.reconstruction.qsa_observers import observe_ring
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.qsa_compliance import RingObservation,initial_compliance,compliance_from_tests,invert_compliance
BASE=ROOT/'tyres/output/target43-current-3e3534b'
CORE=Path(os.environ.get('RF2_SECTOR_CORE',BASE/'core/rf2_native_core.dll'))
REF=Path(os.environ.get('RF2_SECTOR_REF',BASE/'jobs/tpb85b911c_3c57_4fd1_ad93_3a49b844920f/structure.json'))
ALT=Path(os.environ.get('RF2_SECTOR_ALT_REF',ROOT/'tyres/output/laufzeitanalyse-20261206/cold-structure/production/r1-full-binder-34864-reference-91000.json'))
load=lambda p:json.loads(Path(p).read_bytes())
def save(p,d):Path(p).write_text(json.dumps(d,indent=2,allow_nan=False),encoding='utf-8')

def source_file(ref):
    source=Path(ref['sourceTgm'])
    if not source.is_file():
        root=Path(os.environ['RF2_SECTOR_SOURCE_DIR'])
        source=root/source.name
    if hashlib.sha256(source.read_bytes()).hexdigest()!=ref['sourceSha256']:
        raise ValueError(f'TGM does not match the structural report: {source}')
    return source

def obtain(ordinal,ref,core=CORE):
    model,conditions=grid.source_grid(source_file(ref))
    prep=load_source_preparation(core);base,mass=source_controls(model);base['time_scale_s']=ref['calibration']['timeScaleSeconds']
    if ordinal<len(ref['trace']):
        tr=ref['trace'][ordinal];assert tr['autoTest']==ordinal
        ctrl=dict(ramp=tr['ramp'],damping=tr['damping']);ad=AdaptiveHistory(**tr['adaptiveHistory']);display=tr['displayCounter']-1
    else:
        # A regular source-only run can stop right after its third terminal state.
        assert ordinal==len(ref['completedTests'])==3 and ref['currentTestSteps']==ref['completedTests'][-1]['steps']
        z=ref['stateDigest'];ctrl=dict(ramp=z['ramp'],damping=z['damping'])
        ad=AdaptiveHistory(**z['adaptiveHistory']);display=ref['displayCounter']
    p=StructuralPipeline(model,dict(base,**ctrl),total_mass=mass,condition=conditions[ordinal//5],
        prepare=prep.cache(2),adaptive_history=ad,display_counter=display,rounding_policy='nearest_even')
    p.case_index=ordinal%5;p.advance()
    _,fast=prep.bind(p,NativeBulkBatch(NATIVE/'rf2_bulk_batch.dll'))
    opts=dict(fast=fast,state=p.state,contact=p.contact,history=p.history,steps=0,gas=p.prepared.gas,
              step_factor=base['step_factor'],time_scale_s=base['time_scale_s'],goal_load_n=p.current_settings['goal_load_n'],getters_per_block=2)
    return p,opts

def weights(S,subsample):
    assert S%2==0
    half=S//2;k=min(half,max(4,(half+subsample-1)//subsample))
    selected=np.floor(np.arange(k)*half/k).astype(int)
    ids=np.zeros((S,4),int);values=np.zeros((S,4))
    for s in range(S):
        x=s//2
        extended=np.r_[selected-half,selected,selected+half]
        start=np.searchsorted(extended,x,side='right')-2;xs=extended[start:start+4]
        ids[s]=2*(xs%half)+(s%2)
        for i in range(4):values[s,i]=np.prod([(x-xs[j])/(xs[i]-xs[j]) for j in range(4) if j!=i])
    return ids,values,np.sort(np.r_[2*selected,2*selected+1])

def local(u,c,s):
    f=u.copy();f[:,:,1]=u[:,:,1]*c+u[:,:,2]*s;f[:,:,2]=u[:,:,2]*c-u[:,:,1]*s;return f
def restore(f,c,s):
    u=f.copy();u[:,:,1]=f[:,:,1]*c-f[:,:,2]*s;u[:,:,2]=f[:,:,2]*c+f[:,:,1]*s;return u
def measure(ordinal,ref,samples,tag):
    pipeline,opts=obtain(ordinal,ref)
    with ResidentPatch(PatchWorkspaceLibrary(CORE),**opts) as a:
        a.set_worker_count(6)
        S=a.config.S;N=a.config.N;L=a.config.L;c=np.cos(np.arange(S)*2*np.pi/S)[:,None];s=np.sin(np.arange(S)*2*np.pi/S)[:,None]
        variants={k:weights(S,k) for k in (2,4,8)}
        schedule=NativeStructuralSchedule(CORE);t=perf_counter();series=[]
        for start,end in samples:
            if a.steps<start:schedule.workspace(a,max_steps=start-a.steps)
            assert a.steps==start
            data=lambda:np.ctypeslib.as_array(a.view.forces,shape=(a.view.count*3,)).copy().reshape(S,L*N,3)
            f0=data();schedule.workspace(a,max_steps=end-start);f1=data()
            delta=local(f1-f0,c,s)
            records={}
            for sub,(ix,w,chosen) in variants.items():
                gap=restore(np.einsum('sj,sjnc->snc',w,delta[ix])-delta,c,s)
                leave=np.ones(S,bool);leave[chosen]=False
                err=np.linalg.norm(gap[leave].reshape(-1,3),axis=1);tru=np.linalg.norm(f1[leave].reshape(-1,3),axis=1)
                missed=np.flatnonzero(leave.reshape(-1,2)[:,0])
                ne=np.linalg.norm(gap.reshape(S//2,-1,3),axis=2).max(axis=1)[missed]
                nf=np.linalg.norm(f1.reshape(S//2,-1,3),axis=2).max(axis=1)[missed]
                bad=int(np.count_nonzero(ne>.1*a.config.threshold+.0001*nf));total=len(missed)
                def required(probability):
                    if not bad:return None
                    return next(h for h in range(1,total+1) if comb(total-bad,h)/comb(total,h)<=1-probability)
                records[str(sub)]=dict(sectors=len(chosen),total=S,rmsErrorFraction=float(np.linalg.norm(err)/np.linalg.norm(tru)),
                    nonsampledPairs=total,exceedingPairs=bad,withoutReplacementHoldouts95=required(.95),withoutReplacementHoldouts99=required(.99),
                    maximumNodeErrorN=float(err.max()),maximumNodeForceN=float(tru.max()),rmsChangeFraction=float(np.linalg.norm(err)/np.linalg.norm((f1-f0)[leave])))
            series.append(dict(start=start,end=end,ramp=float(a.view.control[0]),thresholdN=float(a.config.threshold),variants=records))
        return dict(case=ordinal,source=ref['sourceTgm'],shape=[S,L,N],nativeSteps=a.steps,seconds=perf_counter()-t,series=series)

if __name__=='__main__':
    r=load(REF)
    samples=[(1,8),(33,48),(65,80),(129,154),(257,278),(513,536),(961,984)]
    rows=[measure(i,r,samples,'regular') for i in (3,4)]
    if ALT.is_file():rows.append(measure(3,load(ALT),samples,'regular'))
    save(HERE/'holdouts.json',rows)
    print([(x['case'],x['shape'],[round(z['variants']['4']['rmsErrorFraction'],4) for z in x['series']]) for x in rows])
