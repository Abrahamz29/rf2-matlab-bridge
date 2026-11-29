"""Read-only diagnosis of saved R1 Fy frames124..127; no integration or edits.

Recomputed stages evaluate stored POST-step p/v, whereas saved forces belong to
PRE-step p/v. Cached-vs-refreshed rotations compare the same fixed p/v snapshot.
"""
import argparse,gzip,hashlib,json,math,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_force_assembly import assemble_forces
from tyres.reconstruction.native_bulk import NativeHexForce
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.tools.run_qsa_relaxation import read_checkpoint

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def norm(v):return math.sqrt(v[0]*v[0]+v[1]*v[1]+v[2]*v[2])
def summary(vectors):
    lengths=[norm(v) for v in vectors];n=len(lengths)
    return dict(maximum=max(lengths,default=0.),mean=sum(lengths)/n if n else 0.,rms=math.sqrt(sum(x*x for x in lengths)/n) if n else 0.,net=[sum(v[c] for v in vectors) for c in range(3)])
def difference(a,b):return tuple(tuple(x-y for x,y in zip(u,v)) for u,v in zip(a,b))
def identity(i,N,L):return dict(index=i,section=i//(L*N),layer=(i//N)%L,profile=i%N)
def spatial(forces,N,L,S):
    top=sorted(range(len(forces)),key=lambda i:norm(forces[i]),reverse=True)[:12]
    return dict(summary=summary(forces),hotspots=[dict(**identity(i,N,L),force=forces[i],norm=norm(forces[i])) for i in top],
        by_layer=[dict(layer=l,**summary([v for i,v in enumerate(forces) if (i//N)%L==l])) for l in range(L)],
        by_profile=[dict(profile=n,**summary(forces[n::N])) for n in range(N)],
        by_section=[dict(section=s,**summary(forces[s*L*N:(s+1)*L*N])) for s in range(S)])

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    root=Path('tyres/output/reconstruction')
    runs={124:root/'r1-auto-frames123-130-compiled',125:root/'r1-auto-frame125-compiled-stages',126:root/'r1-auto-frames126-127-compiled-stages/frame126-run',127:root/'r1-auto-frames126-127-compiled-stages/frame127-run'}
    checkpoint=lambda f:runs[f]/f'checkpoint-{f:06d}'
    meta=json.loads((checkpoint(124)/'metadata.json').read_text());settings=meta['current_settings'];model=load_tgm('tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm').require_valid()
    prepared=prepare_source_state(model,settings,axisymmetric=False);inputs={**prepared.assembly_inputs,'bulk_force_kernel':NativeHexForce(root/'native/rf2_bulk.dll'),'stage_kernel':NativeQsaStages(root/'native/rf2_qsa_stages.dll'),'rsqrtss':load_rsqrtss(root/'native/rf2_sse.dll')}
    N=len(inputs['outer_geometry']);L=inputs['layers'];S=inputs['sections'];base_dt=settings['step_factor']*settings['time_scale_s']
    prior_ramp=1.;physical_time=0.;time_by_frame={};samples=[];resets=[];start_step=0
    # Fresh Fy checkpoint122 has ramp1. All prior Fy blocks123..127 are retained.
    initial=root/'r1-auto-frames115-122-compiled/checkpoint-000122/state.json.gz';start=json.loads(gzip.decompress(initial.read_bytes()));prior_ramp=start['ramp']
    for f in (123,124,125,126,127):
        run=runs[124 if f==123 else f];events=[json.loads(x) for x in (run/'frames.jsonl').read_text().splitlines()];event=next(e for e in events if e['frame']==f-1)
        for j,o in enumerate(event['adaptive']):
            step=start_step+j+1;advanced=min(prior_ramp+.0002,1.);physical_time+=base_dt*advanced
            if o['sampled']:samples.append(dict(step=step,frame=f,mean=o['mean_force'],ramp=o['ramp']))
            if o['divergence_reset'] or o['stagnation_cap']:resets.append(dict(step=step,divergence_reset=o['divergence_reset'],stagnation_cap=o['stagnation_cap'],ramp_after=o['ramp']))
            prior_ramp=o['ramp']
        start_step+=len(event['adaptive']);time_by_frame[f]=physical_time
    report=dict(scope='Read-only diagnostic: no integration, parameter changes or stored-state writes',source_sha256=model.sha256,inputs={},settings=settings,dimensions=dict(profiles=N,layers=L,sections=S),time=dict(base_dt_seconds=base_dt,physical_time_by_frame=time_by_frame,controller_events=resets,all_sampled_means=samples),frames=[])
    previous=None
    for frame in runs:
        folder=checkpoint(frame);m=json.loads((folder/'metadata.json').read_text());assert m['current_settings']==settings;assert sha(folder/'state.json.gz')==m['state_sha256'];assert m['source_sha256']==model.sha256
        state,iteration=read_checkpoint(folder/'state.json.gz',prepared.state,source_sha256=model.sha256,settings_sha256=m['config_sha256'],observation_mode='automated_structural');assert iteration==frame
        event=next(json.loads(line) for line in (runs[frame]/'frames.jsonl').read_text().splitlines() if json.loads(line)['frame']==frame-1)
        report['inputs'][str(folder)]={p.name:sha(p) for p in folder.iterdir() if p.is_file()}
        row=dict(native_completion=event['completion'],frame=frame,steps=state.step_counter+1,stored_residual=spatial(state.forces,N,L,S),maximum_speed=max(map(norm,state.velocities)),kinetic_energy_j=sum(.5*mass*sum(v*v for v in velocity) for mass,velocity in zip(state.masses,state.velocities)),momentum=[sum(mass*velocity[c] for mass,velocity in zip(state.masses,state.velocities)) for c in range(3)],ramp=state.ramp,damping=state.damping,effective_next_dt=base_dt*min(state.ramp+.0002,1.),rotation_age_steps=state.step_counter%32,contact=dict(sum=sum(m['contact']),maximum=max(m['contact']),nonzero=sum(x!=0 for x in m['contact'])),displacement_from_fresh=summary(difference(state.positions,prepared.state.positions)))
        if previous is not None:
            row['change_from_previous_snapshot']=dict(position=summary(difference(state.positions,previous.positions)),velocity=summary(difference(state.velocities,previous.velocities)),force=summary(difference(state.forces,previous.forces)))
        kw=dict(bulk_groups=state.bulk_groups,plane_offset=state.plane_offset,patch_force=state.patch_force,width_parameter=state.width_parameter,inner_pressure=prepared.gas.pressure_pa,capture_stages=True,**inputs)
        cached=assemble_forces(state.positions,state.velocities,state.masses,refresh_rotations=False,**kw)
        row['cached_recompute_at_poststep_state']=summary(cached.forces);row['phase_gap_poststep_minus_stored']=summary(difference(cached.forces,state.forces))
        stages={'initial_selected_load':cached.stages['initial'],'bulk':difference(cached.stages['bulk_color_7'],cached.stages['initial']),'links':difference(cached.stages['inner_links'],cached.stages['bulk_color_7']),'pressure':difference(cached.stages['boundary_pressure'],cached.stages['inner_links']),'anchors':difference(cached.stages['anchors'],cached.stages['boundary_pressure']),'plane':difference(cached.stages['outer_plane'],cached.stages['anchors'])}
        row['stage_increments_at_poststep_state']={name:summary(values) for name,values in stages.items()};row['hotspot_stage_increments']=[dict(**h,contributions={name:values[h['index']] for name,values in stages.items()},anchor_stiffness=inputs['anchor_stiffness'][h['profile']],source_geometry=inputs['outer_geometry'][h['profile']]) for h in row['stored_residual']['hotspots']]
        fresh=assemble_forces(state.positions,state.velocities,state.masses,refresh_rotations=True,**kw)
        row['fresh_rotation_same_poststep_state']=summary(fresh.forces);row['rotation_refresh_delta_same_state']=summary(difference(fresh.forces,cached.forces))
        row['contact_recompute']=summary([cached.forces[i] for i,x in enumerate(cached.plane_magnitudes) if x]);report['frames'].append(row);previous=state
        print(json.dumps({k:row[k] for k in ('frame','maximum_speed','kinetic_energy_j','ramp','damping','rotation_age_steps','contact','rotation_refresh_delta_same_state')}),flush=True)
    for folder,hashes in report['inputs'].items():
        for name,digest in hashes.items():assert sha(Path(folder)/name)==digest
    report['diagnostic_summary_note']='Spatial RMS/net/mean use Python diagnostic reductions; native_completion is copied exactly from original frame log and remains authoritative.'
    report['additional_input_hashes']={str(path):sha(path) for path in [initial,*dict.fromkeys(run/'frames.jsonl' for run in runs.values())]}
    report['analysis_script_sha256']=sha(Path(__file__))
    report['inputs_unchanged_after_analysis']=True;args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
