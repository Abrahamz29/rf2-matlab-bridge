"""Finite admission, semantic re-encoding and real carried-runtime checks."""
from __future__ import annotations
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import pickle
import re
import struct
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from runtime_calculated_model import (PINNED_R1,admit_finite_payload,prepare_calculated_model,from_equivalent_r1)
from tgm_container_writer import lookup_section,patch_section,PatchCase
from runtime_r1_engine_v4 import from_tgm,advance
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_prescribed_motion import prescribed_hub_motion

def write_model(path,original,lookup,patches,*,bom=False):
    text=original.read_text(encoding='utf-8-sig')
    prefix=text[:text.index('[LookupV2]')]
    admitted=admit_finite_payload(original)
    nodes=len(admitted.model.nodes);counts=tuple(len(admitted.model.axes[k]) for k in ('GaugePressure','CarcassTemperature','RotationSquared'))
    step=float(re.search(r'^DeflectionStepSize=(.+)$',text,re.M)[1].split('//')[0])
    # Native writer rewraps exact decoded payload bytes; declarations retained.
    text='// Re-encoded finite validation artifact; no new solve claimed.\n'+prefix+lookup_section(lookup,nodes=nodes,axis_counts=counts)+patch_section(
        [PatchCase(name,r,d) for name,r,d in patches],nodes=nodes,deflection_step=step)
    if bom:text=text.replace('\n','\r\n')
    path.write_bytes((b'\xef\xbb\xbf' if bom else b'')+text.encode())

def verify(out):
    out.mkdir(parents=True,exist_ok=False)
    original=admit_finite_payload(PINNED_R1);equivalent=out/'equivalent-r1.tgm'
    write_model(equivalent,PINNED_R1,original.lookup_bytes,original.patch_bytes,bom=True)
    altered=out/'altered-finite-lookup.tgm';lookup=bytearray(original.lookup_bytes)
    old=struct.unpack_from('<d',lookup,0)[0];struct.pack_into('<d',lookup,0,old*1.01)
    write_model(altered,PINNED_R1,lookup,original.patch_bytes)
    a,b,c=(prepare_calculated_model(p) for p in (PINNED_R1,equivalent,altered))
    assert a.payload.source_sha256!=b.payload.source_sha256
    assert a.payload.semantic_sha256==b.payload.semantic_sha256
    assert a.payload.semantic_sha256!=c.payload.semantic_sha256
    assert a.material_allocation==b.material_allocation==c.material_allocation
    assert all(a.material_header(i)==b.material_header(i) for i in range(9))
    am=a.brush_material_inputs(initializer_wear_scale=1.)
    bm=b.brush_material_inputs(initializer_wear_scale=1.)
    assert am['friction_source']['curve_blocks']==bm['friction_source']['curve_blocks']
    assert am['source_wear']['abrasion_table']==bm['source_wear']['abrasion_table']
    assert am['source_wear']['source_sha256']!=bm['source_wear']['source_sha256']
    assert pickle.dumps(a.lookup_document['table'])==pickle.dumps(b.lookup_document['table'])
    assert a.lookup_document['table'][0][0]!=c.lookup_document['table'][0][0]
    query=(a.payload.model.axes['GaugePressure'][0],a.payload.model.axes['CarcassTemperature'][0],a.payload.model.axes['RotationSquared'][0])
    assert a.lookup(*query)['runtime52']!=c.lookup(*query)['runtime52']
    patch=dict(material_index=4,depth=.01,state_code=1,tangent1=(0.,0.,1.),angular_direction=(0.,0.,0.),
        absolute_pressure_pa=251325.,carcass_temperature_k=298.15,angular_velocity=(-60.,0.,0.))
    assert pickle.dumps(a.patch_load(**patch))==pickle.dumps(b.patch_load(**patch))
    rejected={}
    try:from_equivalent_r1(altered)
    except ValueError as exc:rejected['changed_finite_physics_full_runtime']=str(exc)
    else:raise AssertionError('Changed physics admitted to R1 runtime')
    try:a.lookup(-1.,298.15,0.)
    except ValueError as exc:rejected['generic_extrapolation']=str(exc)
    else:raise AssertionError('Generic R1 extrapolation inferred')
    # Checksum-valid NaN must be rejected even though its byte integrity holds.
    nonfinite=out/'nonfinite-checksum-valid.tgm';bad=bytearray(original.lookup_bytes);struct.pack_into('<d',bad,0,float('nan'))
    write_model(nonfinite,PINNED_R1,bad,original.patch_bytes)
    try:admit_finite_payload(nonfinite)
    except ValueError as exc:rejected['nonfinite_payload']=str(exc)
    else:raise AssertionError('Nonfinite container admitted')
    bad_checksum=out/'invalid-checksum.tgm'
    text=equivalent.read_text(encoding='utf-8-sig');text=re.sub(r'^Checksum=[^\n]+','Checksum=0',text,count=1,flags=re.M)
    bad_checksum.write_text(text,encoding='utf-8')
    try:admit_finite_payload(bad_checksum)
    except ValueError as exc:rejected['bad_checksum']=str(exc)
    else:raise AssertionError('Invalid checksum admitted')
    changed_source=out/'changed-source.tgm'
    changed_source.write_text(equivalent.read_text(encoding='utf-8-sig').replace('MassInertiaMultiplier=(1.0,1.0,1.0,1.0)',
        'MassInertiaMultiplier=(1.1,1.0,1.0,1.0)',1),encoding='utf-8')
    assert admit_finite_payload(changed_source).semantic_sha256!=original.semantic_sha256
    try:from_equivalent_r1(changed_source)
    except ValueError as exc:rejected['changed_source_full_runtime']=str(exc)
    else:raise AssertionError('Changed source admitted')
    cases=[]
    for name,temp,steps in (('cold',298.15,16),('warm',363.15,32)):
        point=R1OperatingPoint(deflection_m=.045,slip_ratio=.25,gas_temperature_k=temp)
        scene,x=from_tgm(PINNED_R1,scenario=point)
        rewritten,y,identity=from_equivalent_r1(equivalent,scenario=point)
        assert pickle.dumps(x)==pickle.dumps(y)
        assert rewritten.force.model.sha256==b.payload.source_sha256
        for i in range(1,steps+1):
            x,row=advance(scene,x,prescribed_hub_motion(scene,i,scene.force.dt),scene.force.dt)
            y,other=advance(rewritten,y,prescribed_hub_motion(rewritten,i,rewritten.force.dt),rewritten.force.dt)
            assert pickle.dumps((x,row))==pickle.dumps((y,other)),(name,i)
        cases.append(dict(case=name,steps=steps,full_carried_state_and_row_bitwise_exact=True))
        print(name,steps,'raw states/rows exact',flush=True)
    report=dict(original=a.report(),rewritten=b.report(),altered_prepared_only=c.report(),identity_adapter=identity,
        carried_cases=cases,negative_cases=rejected,patch_half_load_n=a.patch_load(**patch)['half_load'],
        actual_new_structural_solve=False,notes=['Altered finite lookup is a controlled synthetic payload perturbation, not a converged structural result.',
            'Existing pinned R1 initializer unchanged. Equivalent file uses explicit validated-reference identity route.',
            'New generic material preparation is not Sport225 or arbitrary-tyre native runtime parity.'])
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',required=True,type=Path)
    verify(p.parse_args().out.resolve())
