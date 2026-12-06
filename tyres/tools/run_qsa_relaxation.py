"""Bounded source-only relaxation with JSONL trace and compressed dynamic checkpoints."""
import argparse
from dataclasses import replace
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_relaxation_driver import run_relaxation
from tyres.tools.smoke_qsa_source_step import validate_settings


def write_checkpoint(path,state,*,iteration,source_sha256,settings_sha256,observation_mode,
                     compression_level=None):
    payload=dict(schema_version=1,kind='dynamic_qsa_checkpoint',iteration=iteration,source_sha256=source_sha256,
        settings_sha256=settings_sha256,observation_mode=observation_mode,positions=state.positions,velocities=state.velocities,
        forces=state.forces,masses=state.masses,ramp=state.ramp,step_counter=state.step_counter,damping=state.damping,
        plane_offset=state.plane_offset,patch_force=state.patch_force,width_parameter=state.width_parameter,
        bulk_rotations=tuple(tuple(tuple(record.rotation for record in cell.tetra_records) for cell in group) for group in state.bulk_groups),
        static_coefficients='Reconstruct once from source/settings with matching hashes; checkpoint is not a standalone tyre model')
    temporary=path.with_suffix(path.suffix+'.tmp')
    options = dict(allow_nan=False, separators=(',', ':'))
    if compression_level is None:
        with gzip.open(temporary, 'wt', encoding='utf-8') as stream:
            json.dump(payload, stream, **options)
    else:
        # A buffered write avoids Python-level streaming per JSON token.
        encoded = json.dumps(payload, **options).encode('utf-8')
        with gzip.open(temporary, 'wb', compresslevel=compression_level) as stream:
            stream.write(encoded)
    temporary.replace(path)


def read_checkpoint(path,prepared_state,*,source_sha256,settings_sha256,observation_mode):
    """Restore dynamic state only after binding it to rebuilt static coefficients."""
    with gzip.open(path,'rt',encoding='utf-8') as stream:payload=json.load(stream)
    expected=dict(schema_version=1,kind='dynamic_qsa_checkpoint',source_sha256=source_sha256,
                  settings_sha256=settings_sha256,observation_mode=observation_mode)
    if any(payload.get(k)!=v for k,v in expected.items()):raise ValueError('Checkpoint source/settings/schema/observation mismatch')
    count=len(prepared_state.positions)
    def vectors(key,n,width):
        values=tuple(tuple(row) for row in payload[key])
        if len(values)!=n or any(len(row)!=width or not all(math.isfinite(v) for v in row) for row in values):
            raise ValueError('Invalid checkpoint '+key)
        return values
    p=vectors('positions',count,3);v=vectors('velocities',count,3);f=vectors('forces',count,3)
    if tuple(payload['masses'])!=prepared_state.masses:raise ValueError('Checkpoint masses differ from rebuilt source')
    rotations=payload['bulk_rotations']
    if len(rotations)!=len(prepared_state.bulk_groups):raise ValueError('Checkpoint bulk group count mismatch')
    groups=[]
    for old_group,new_group in zip(prepared_state.bulk_groups,rotations):
        if len(old_group)!=len(new_group):raise ValueError('Checkpoint bulk cell count mismatch')
        cells=[]
        for cell,records in zip(old_group,new_group):
            if len(records)!=len(cell.tetra_records):raise ValueError('Checkpoint tetrahedron count mismatch')
            updated=[]
            for record,rotation in zip(cell.tetra_records,records):
                if len(rotation)!=9 or not all(math.isfinite(x) for x in rotation):raise ValueError('Invalid checkpoint rotation')
                updated.append(replace(record,rotation=tuple(rotation)))
            cells.append(replace(cell,tetra_records=tuple(updated)))
        groups.append(tuple(cells))
    for key in ('ramp','damping','plane_offset','width_parameter'):
        if not math.isfinite(payload[key]):raise ValueError('Nonfinite checkpoint '+key)
    for key in ('iteration','step_counter'):
        if type(payload[key]) is not int or payload[key]<0:raise ValueError('Invalid checkpoint '+key)
    if payload['step_counter']>0xffffffff or not 0<=payload['ramp']<=1:raise ValueError('Invalid checkpoint counter/ramp')
    patch=tuple(payload['patch_force'])
    if len(patch)!=2 or not all(map(math.isfinite,patch)):raise ValueError('Invalid checkpoint patch force')
    state=replace(prepared_state,positions=p,velocities=v,forces=f,bulk_groups=tuple(groups),
        ramp=payload['ramp'],step_counter=payload['step_counter'],damping=payload['damping'],
        plane_offset=payload['plane_offset'],patch_force=patch,width_parameter=payload['width_parameter'])
    return state,payload['iteration']


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('tgm',type=Path);p.add_argument('--settings',type=Path,required=True)
    p.add_argument('--out-dir',type=Path,required=True);p.add_argument('--steps',type=int,required=True)
    p.add_argument('--observation',choices=('integration','recompute'),default='integration')
    p.add_argument('--checkpoint-every',type=int,default=16);p.add_argument('--continue-after-complete',action='store_true')
    p.add_argument('--sse-helper',type=Path,help='Locally built, hash-verified RSQRTSS DLL for inverted-tetra repair')
    p.add_argument('--resume',type=Path,help='Dynamic checkpoint with identical source, settings and observation mode')
    args=p.parse_args()
    if args.steps<0 or args.checkpoint_every<0:p.error('Step counts must be nonnegative')
    if args.out_dir.exists() and any(args.out_dir.iterdir()):p.error('Use an empty output directory to preserve earlier traces/checkpoints')
    raw=args.settings.read_bytes();settings=json.loads(raw);validate_settings(settings)
    args.out_dir.mkdir(parents=True,exist_ok=True)
    settings_hash=hashlib.sha256(raw).hexdigest();model=load_tgm(args.tgm).require_valid();start=time.perf_counter()
    prepared=prepare_source_state(model,settings)
    initial_state=prepared.state;start_iteration=0
    if args.resume is not None:
        initial_state,start_iteration=read_checkpoint(args.resume,initial_state,source_sha256=model.sha256,
            settings_sha256=settings_hash,observation_mode=args.observation)
    assembly_inputs=dict(prepared.assembly_inputs)
    hardware_report=None
    if args.sse_helper is not None:
        from tyres.reconstruction.native_sse import load_rsqrtss
        primitive=load_rsqrtss(args.sse_helper)
        assembly_inputs['rsqrtss']=primitive
        hardware_report=primitive.build_report
    initialization_seconds=time.perf_counter()-start
    (args.out_dir/'settings.json').write_bytes(raw)
    checkpoints=[]
    def checkpoint(iteration,state,row):
        iteration+=start_iteration
        path=args.out_dir/f'checkpoint-{iteration:06d}.json.gz'
        write_checkpoint(path,state,iteration=iteration,source_sha256=model.sha256,settings_sha256=settings_hash,observation_mode=args.observation)
        checkpoints.append(path.name)
    with (args.out_dir/'trace.jsonl').open('w',encoding='utf-8') as stream:
        def trace(row):
            row=dict(row,iteration=row['iteration']+start_iteration)
            stream.write(json.dumps(row,allow_nan=False)+'\n');stream.flush()
            if row['iteration']==1 or row['iteration']%8==0:print(json.dumps(row,allow_nan=False),flush=True)
        result=run_relaxation(initial_state,assembly_inputs=assembly_inputs,gas=prepared.gas,max_steps=args.steps,
            step_factor=settings['step_factor'],time_scale=settings['time_scale_s'],auto_damping=settings['auto_damping'],
            goal_load=settings['goal_load_n'],observation_mode=args.observation,stop_on_convergence=not args.continue_after_complete,
            checkpoint_every=args.checkpoint_every,on_checkpoint=checkpoint,on_trace=trace,noncontact_only=prepared.require_noncontact)
    final_iteration=start_iteration+len(result.trace)
    if not checkpoints or checkpoints[-1]!=f'checkpoint-{final_iteration:06d}.json.gz':checkpoint(len(result.trace),result.state,None)
    report=dict(schema_version=1,status='bounded_offline_relaxation',source=str(args.tgm.resolve()),source_sha256=model.sha256,
        settings_sha256=settings_hash,steps_requested=args.steps,steps_completed=len(result.trace),stop_reason=result.stop_reason,
        start_iteration=start_iteration,final_iteration=final_iteration,resumed_from=str(args.resume) if args.resume else None,
        native_completion_metric_satisfied=result.converged,observation_mode=result.observation_mode,
        force_observation_coordinates='before drift' if args.observation=='integration' else 'after drift, recomputed',
        simulated_time_s=result.simulated_time_s,initialization_seconds=initialization_seconds,wall_seconds=time.perf_counter()-start,
        state_nodes=len(result.state.positions),bulk_cells=sum(map(len,result.state.bulk_groups)),checkpoints=checkpoints,
        link_transition_source='explicit scenario override' if prepared.transition_is_override else 'source-derived transition',
        final_trace=dict(result.trace[-1],iteration=final_iteration) if result.trace else None,source_initialization=True,native_snapshot_inputs=False,
        hardware_primitive_build=hardware_report,
        limitations=['Bounded steps do not imply equilibrium convergence','One-step native parity does not establish multi-step trajectory parity',
                     'Explicit timestep/controls; no automatic calibration in this driver','Dynamic checkpoints require matching static source/settings preparation',
                     ('Inverted-tetrahedron repair uses local host RSQRTSS; native exceptional-branch parity unmeasured'
                      if hardware_report else 'Inverted-tetrahedron repair requires explicit hardware backend')])
    (args.out_dir/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:report[k] for k in ('steps_completed','stop_reason','native_completion_metric_satisfied','wall_seconds')},indent=2))


if __name__=='__main__':main()
