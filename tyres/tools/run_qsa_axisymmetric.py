"""Prepare TGM once and run bounded axisymmetric QSA; no native parity claim."""
import argparse,gzip,hashlib,json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_axisymmetric_driver import run_axisymmetric
from tyres.tools.smoke_qsa_source_step import validate_settings
from tyres.tools.qsa_axisymmetric_checkpoint import save_axisymmetric_checkpoint,load_axisymmetric_checkpoint

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm',type=Path);parser.add_argument('--settings',type=Path,required=True)
    parser.add_argument('--out-dir',type=Path,required=True);parser.add_argument('--steps',type=int,default=128)
    parser.add_argument('--resume',type=Path)
    parser.add_argument('--sse-helper',type=Path)
    parser.add_argument('--checkpoint-every',type=int,default=128)
    args=parser.parse_args()
    if args.steps<0:parser.error('Nonnegative step limit required')
    if args.checkpoint_every<0:parser.error('Nonnegative checkpoint interval required')
    if args.out_dir.exists() and any(args.out_dir.iterdir()):parser.error('Empty output directory required')
    raw=args.settings.read_bytes();settings=json.loads(raw);validate_settings(settings)
    model=load_tgm(args.tgm).require_valid();start=time.perf_counter()
    prepared=prepare_source_state(model,settings,axisymmetric=True)
    digest=hashlib.sha256(raw).hexdigest();helper_hash=None;inputs=dict(prepared.assembly_inputs)
    if args.sse_helper:
        from tyres.reconstruction.native_sse import load_rsqrtss
        primitive=load_rsqrtss(args.sse_helper);inputs['rsqrtss']=primitive
        helper_hash=primitive.build_report['output_sha256']
    state=prepared.state;contact=prepared.plane_magnitudes;start_iteration=0
    if args.resume:
        state,contact,start_iteration=load_axisymmetric_checkpoint(args.resume,state,source_sha256=model.sha256,settings_sha256=digest,helper_sha256=helper_hash)
    args.out_dir.mkdir(parents=True,exist_ok=True)
    def checkpoint(iteration,current,plane):
        save_axisymmetric_checkpoint(args.out_dir/f'checkpoint-{start_iteration+iteration:06d}.json.gz',
            current,plane,iteration=start_iteration+iteration,source_sha256=model.sha256,
            settings_sha256=digest,helper_sha256=helper_hash)
    with (args.out_dir/'trace.jsonl').open('w',encoding='utf-8') as stream:
        def record(row):
            row=dict(row,iteration=row['iteration']+start_iteration)
            stream.write(json.dumps(row,allow_nan=False)+'\n');stream.flush()
            if row['iteration']%16==0:print(json.dumps(row),flush=True)
        result=run_axisymmetric(state,assembly_inputs=inputs,gas=prepared.gas,
            plane_magnitudes=contact,max_steps=args.steps,step_factor=settings['step_factor'],
            time_scale=settings['time_scale_s'],auto_damping=settings['auto_damping'],goal_load=settings['goal_load_n'],
            noncontact_only=prepared.require_noncontact,on_trace=record,
            checkpoint_every=args.checkpoint_every,on_checkpoint=checkpoint)
    save_axisymmetric_checkpoint(args.out_dir/'final-state.json.gz',result.state,result.plane_magnitudes,iteration=start_iteration+len(result.trace)-1,
        source_sha256=model.sha256,settings_sha256=digest,helper_sha256=helper_hash)
    report=dict(schema_version=1,status='bounded_axisymmetric_source_reconstruction',source=str(args.tgm.resolve()),
        source_sha256=model.sha256,settings_sha256=digest,settings=settings,steps_completed=len(result.trace)-1,
        start_iteration=start_iteration,final_iteration=start_iteration+len(result.trace)-1,helper_sha256=helper_hash,stop_reason=result.stop_reason,wall_seconds=time.perf_counter()-start,initial=result.trace[0],final=result.trace[-1],
        allocated_nodes=len(result.state.positions),active_nodes=len(prepared.assembly_inputs['outer_geometry'])*prepared.assembly_inputs['layers'],
        limitations=['No native axisymmetric parity validation','Integration forces are measured before drift; no UI recompute',
        'Explicit calibrated timestep injected; automated tests and lookup generation not executed'])
    (args.out_dir/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(report),flush=True)
if __name__=='__main__':main()
