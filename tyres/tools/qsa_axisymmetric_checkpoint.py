"""Axisymmetric checkpoint adds carried contact slots to the shared dynamic schema."""
import gzip,json,math
from pathlib import Path
from tyres.tools.run_qsa_relaxation import write_checkpoint,read_checkpoint

def save_axisymmetric_checkpoint(path,state,contact,*,iteration,source_sha256,settings_sha256,helper_sha256=None):
    contact=tuple(contact)
    if len(contact)!=len(state.positions) or not all(map(math.isfinite,contact)):raise ValueError('Finite complete contact array required')
    path=Path(path);temporary=path.with_suffix(path.suffix+'.axisym-tmp')
    write_checkpoint(temporary,state,iteration=iteration,source_sha256=source_sha256,
        settings_sha256=settings_sha256,observation_mode='axisymmetric_integration')
    with gzip.open(temporary,'rt',encoding='utf-8') as stream:payload=json.load(stream)
    payload.update(axisymmetric_contact_magnitudes=contact,axisymmetric_schema_version=1,helper_sha256=helper_sha256)
    with gzip.open(temporary,'wt',encoding='utf-8') as stream:json.dump(payload,stream,allow_nan=False,separators=(',',':'))
    temporary.replace(path)

def load_axisymmetric_checkpoint(path,prepared_state,*,source_sha256,settings_sha256,helper_sha256=None):
    with gzip.open(path,'rt',encoding='utf-8') as stream:payload=json.load(stream)
    if payload.get('axisymmetric_schema_version')!=1:raise ValueError('Missing axisymmetric checkpoint schema')
    if payload.get('helper_sha256')!=helper_sha256:raise ValueError('Checkpoint RSQRTSS helper mismatch')
    contact=tuple(payload.get('axisymmetric_contact_magnitudes',()))
    if len(contact)!=len(prepared_state.positions) or not all(map(math.isfinite,contact)):raise ValueError('Invalid carried contact array')
    state,iteration=read_checkpoint(path,prepared_state,source_sha256=source_sha256,
        settings_sha256=settings_sha256,observation_mode='axisymmetric_integration')
    return state,contact,iteration
