"""Bounded first-five-test Auto-QSA runner with explicit globals and resume."""
import argparse,gzip,hashlib,json,sys
from dataclasses import asdict,is_dataclass
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.run_qsa_relaxation import write_checkpoint,read_checkpoint

def json_default(value):
    if is_dataclass(value):return asdict(value)
    raise TypeError(type(value).__name__)

def save_pipeline(directory,pipeline,*,config_hash,helper_hash,observer_source_sha256=None,observer_backend_sha256=None):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=False)
    path=directory/'state.json.gz'
    write_checkpoint(path,pipeline.state,iteration=pipeline.frames,source_sha256=pipeline.model.sha256,
        settings_sha256=config_hash,observation_mode='automated_structural')
    metadata=dict(schema_version=1,source_sha256=pipeline.model.sha256,config_sha256=config_hash,helper_sha256=helper_hash,
        observer_source_sha256=observer_source_sha256,observer_backend_sha256=observer_backend_sha256,
        state_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),frames=pipeline.frames,case_index=pipeline.case_index,
        initialized=pipeline.initialized,symmetric=pipeline.symmetric,display_counter=pipeline.display_counter,
        adaptive_history=asdict(pipeline.history),current_settings=pipeline.current_settings,
        contact=pipeline.contact,completed=pipeline.completed,reduction=pipeline.reduction)
    metadata['bulk_kernel_sha256']=None if pipeline.bulk_force_kernel is None else pipeline.bulk_force_kernel.build_report['output_sha256']
    metadata['stage_kernel_sha256']=None if pipeline.stage_kernel is None else pipeline.stage_kernel.build_report['output_sha256']
    temporary=directory/'metadata.json.tmp'
    temporary.write_text(json.dumps(metadata,default=json_default,allow_nan=False),encoding='utf-8')
    temporary.replace(directory/'metadata.json')

def restore_pipeline(directory,pipeline,*,config_hash,helper_hash,observer_source_sha256=None,observer_backend_sha256=None):
    import math
    directory=Path(directory);d=json.loads((directory/'metadata.json').read_text());path=directory/'state.json.gz'
    for key,value in dict(schema_version=1,source_sha256=pipeline.model.sha256,config_sha256=config_hash,helper_sha256=helper_hash,
        observer_source_sha256=observer_source_sha256,observer_backend_sha256=observer_backend_sha256,
        state_sha256=hashlib.sha256(path.read_bytes()).hexdigest()).items():
        if d.get(key)!=value:raise ValueError('Pipeline checkpoint mismatch: '+key)
    case=d['case_index'];completed=d['completed']
    if type(case) is not int or not 0<=case<=5 or len(completed)!=case or any(x['test_index']!=i or not x['completion']['complete'] for i,x in enumerate(completed)):
        raise ValueError('Invalid completion gates in checkpoint')
    if type(d['initialized']) is not bool or type(d['symmetric']) is not bool or (case==5 and d['initialized']):
        raise ValueError('Invalid pipeline stage flags')
    if type(d['display_counter']) is not int or not 0<=d['display_counter']<=0xffffffff:
        raise ValueError('Invalid display counter')
    h=d['adaptive_history']
    if any(type(h[key]) is not int or not 0<=h[key]<=0xffffffff for key in ('counter','stagnant_samples')):
        raise ValueError('Invalid adaptive counters')
    if not all(math.isfinite(h[key]) for key in ('previous_mean','previous_previous_mean','reference_mean')):
        raise ValueError('Nonfinite adaptive history')
    prepared=pipeline.prepare(pipeline.model,d['current_settings'],axisymmetric=d['symmetric'])
    state,frames=read_checkpoint(path,prepared.state,source_sha256=pipeline.model.sha256,settings_sha256=config_hash,observation_mode='automated_structural')
    contact=tuple(d['contact'])
    if frames!=d['frames'] or len(contact)!=len(state.positions) or not all(map(math.isfinite,contact)):raise ValueError('Invalid frame/contact checkpoint')
    pipeline.prepared=prepared;pipeline.state=state;pipeline.contact=contact;pipeline.frames=frames
    pipeline.case_index=case;pipeline.initialized=d['initialized'];pipeline.symmetric=d['symmetric']
    pipeline.history=AdaptiveHistory(**d['adaptive_history']);pipeline.display_counter=d['display_counter']
    pipeline.current_settings=d['current_settings'];pipeline.completed=completed;pipeline.reduction=d['reduction']
    if pipeline.rsqrtss is not None:pipeline.prepared.assembly_inputs['rsqrtss']=pipeline.rsqrtss
    if pipeline.bulk_force_kernel is not None:pipeline.prepared.assembly_inputs['bulk_force_kernel']=pipeline.bulk_force_kernel
    if pipeline.stage_kernel is not None and not pipeline.symmetric:pipeline.prepared.assembly_inputs['stage_kernel']=pipeline.stage_kernel

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('tgm',type=Path);p.add_argument('--config',type=Path,required=True)
    p.add_argument('--frames',type=int,required=True);p.add_argument('--out-dir',type=Path,required=True)
    p.add_argument('--resume',type=Path);p.add_argument('--sse-helper',type=Path);p.add_argument('--bulk-helper',type=Path);p.add_argument('--stage-helper',type=Path)
    p.add_argument('--crt-atan-source',type=Path,help='Exact-hash ModMode PE for bounded CRT ring observer')
    args=p.parse_args()
    if args.frames<1:p.error('Positive bounded frame count required')
    if args.out_dir.exists() and any(args.out_dir.iterdir()):p.error('Fresh output directory required')
    raw=args.config.read_bytes();config=json.loads(raw);digest=hashlib.sha256(raw).hexdigest()
    # No zero-history defaults: unknown native globals must be explicitly supplied.
    for key in ('settings','condition','adaptive_history','display_counter','rounding_policy','initialization_provenance'):
        if key not in config:p.error('Explicit config field required: '+key)
    model=load_tgm(args.tgm).require_valid();source=initialize_source(model,temperature=config['condition']['temperature']);mass=0.
    for value in source['masses']:mass+=value
    helper=None;helper_hash=None
    if args.sse_helper:
        from tyres.reconstruction.native_sse import load_rsqrtss
        helper=load_rsqrtss(args.sse_helper);helper_hash=helper.build_report['output_sha256']
    bulk=None
    if args.bulk_helper:
        from tyres.reconstruction.native_bulk import NativeHexForce
        bulk=NativeHexForce(args.bulk_helper)
    stage=None
    if args.stage_helper:
        from tyres.reconstruction.native_qsa_stages import NativeQsaStages
        stage=NativeQsaStages(args.stage_helper)
    atan2_fn=sin_cos_fn=None;observer_source_sha256=observer_backend_sha256=None
    if args.crt_atan_source:
        from tyres.reconstruction.qsa_native_crt_atan import atan2_observed,load_atan_table
        from tyres.reconstruction.qsa_native_crt_trig import sin_cos
        table=load_atan_table(args.crt_atan_source)
        observer_source_sha256=table.pe_sha256
        observer_code=Path(__file__).resolve().parents[1]/'reconstruction'
        observer_backend_sha256=hashlib.sha256(
            (observer_code/'qsa_native_crt_atan.py').read_bytes()+
            (observer_code/'qsa_native_crt_trig.py').read_bytes()).hexdigest()
        atan2_fn=lambda y,x:atan2_observed(y,x,table)
        sin_cos_fn=sin_cos
    pipeline=StructuralPipeline(model,config['settings'],total_mass=mass,condition=config['condition'],
        adaptive_history=AdaptiveHistory(**config['adaptive_history']),display_counter=config['display_counter'],
        rounding_policy=config['rounding_policy'],rsqrtss=helper,bulk_force_kernel=bulk,stage_kernel=stage,
        atan2_fn=atan2_fn,sin_cos_fn=sin_cos_fn)
    if args.resume:restore_pipeline(args.resume,pipeline,config_hash=digest,helper_hash=helper_hash,
                                    observer_source_sha256=observer_source_sha256,
                                    observer_backend_sha256=observer_backend_sha256)
    args.out_dir.mkdir(parents=True,exist_ok=True)
    with (args.out_dir/'frames.jsonl').open('w',encoding='utf-8') as stream:
        for _ in range(args.frames):
            if pipeline.done:break
            event=pipeline.advance();stream.write(json.dumps(event,default=json_default,allow_nan=False)+'\n');stream.flush()
            save_pipeline(args.out_dir/f'checkpoint-{pipeline.frames:06d}',pipeline,config_hash=digest,
                          helper_hash=helper_hash,observer_source_sha256=observer_source_sha256,
                          observer_backend_sha256=observer_backend_sha256)
            print(json.dumps({'frame':pipeline.frames,'event':event['event'],'test':event['test_index'],'completion':event.get('completion')}),flush=True)
    report=dict(source_sha256=model.sha256,config_sha256=digest,completed_tests=pipeline.completed,done=pipeline.done,
        reduction=pipeline.reduction,frames=pipeline.frames,initialization_provenance=config['initialization_provenance'],
        limitations=['First five structural tests only; no patch suite or TGM generation','Native multiframe/multitest parity not established',
        'Explicit global/controller initialization is caller-supplied',
        'Full LookupV2 record still needs Patch-volume values and independent native endpoint parity'])
    report['bulk_kernel_build']=None if bulk is None else bulk.build_report
    report['observer_source_sha256']=observer_source_sha256
    report['observer_backend_sha256']=observer_backend_sha256
    report['observer_backend_note']='Optional source-hashed CRT observer matches retained Sport225 states; ordinary small-ratio and non-NaN corner branches are source-reconstructed, while subnormal/underflow falls back to Python'
    report['stage_kernel_build']=None if stage is None else stage.build_report
    report['stage_backend_note']='Optional exact-tested full-state link/pressure backend; source/config/SSE bindings unchanged on resume'
    report['bulk_backend_note']='Explicit --bulk-helper may change only exact-tested force evaluation backend on resume; source/settings/SSE identities remain bound'
    (args.out_dir/'report.json').write_text(json.dumps(report,default=json_default,indent=2,allow_nan=False),encoding='utf-8')
if __name__=='__main__':main()
