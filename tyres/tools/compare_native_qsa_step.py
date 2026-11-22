"""Compare one observed UI QSA iteration with the reconstructed full step."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/reconstruction')]
from tgm_input import load_tgm
from qsa_source_init import initialize_source
from tyres.reconstruction.qsa_preparation import source_bulk_groups
from tyres.reconstruction.qsa_step import StepState,GasSettings,nonaxisymmetric_step
from tyres.reconstruction.qsa_force_assembly import assemble_forces
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step,assemble_axisymmetric


def difference(actual,expected):
    errors=[math.sqrt(sum((a-b)**2 for a,b in zip(row,target))) for row,target in zip(actual,expected)]
    return dict(max_norm=max(errors),rms_norm=math.sqrt(sum(x*x for x in errors)/len(errors)),
                exact_components=sum(a==b for row,target in zip(actual,expected) for a,b in zip(row,target)),
                components=len(errors)*3,worst_node=max(range(len(errors)),key=errors.__getitem__))


def compare(before,after,tgm,*,bulk_force_kernel=None):
    before=Path(before);after=Path(after)
    a=json.loads(before.read_text());b=json.loads(after.read_text());model=load_tgm(tgm).require_valid()
    for snapshot in (a,b):
        if snapshot['tgm_sha256']!=model.sha256:raise ValueError('TGM identity mismatch')

        if set(snapshot['ui_flags'])!={'0x8','0x23a4','0x16a0'} or any(snapshot['ui_flags'].values()):
            raise ValueError('All three idle flags required')
    if a['settings_u8']['0x0']!=b['settings_u8']['0x0']:raise ValueError('Mode changed between captures')
    axisymmetric=bool(a['settings_u8']['0x0'])
    for key in ('source_sha256','pid','qsa','nodes','sections','layers'):
        if a[key]!=b[key]:raise ValueError('Native identity/dimensions changed: '+key)
    if b['step_counter']!=(a['step_counter']+1)&0xffffffff:raise ValueError('Not exactly one native step')
    s=a['settings_f64'];flags=a['settings_u8'];count=a['nodes'];sections=a['sections'];layers=a['layers']
    if s['0x60']!=298.15 or any(x for n in a['states'] for x in n['velocity']):
        raise ValueError('This comparison admits the stationary reference-temperature initial state only')
    initialized=initialize_source(model,temperature=s['0x60'])
    positions=tuple(tuple(n['position']) for n in a['states'])
    # Initial reference geometry only; subsequent deformed snapshots cannot be
    # silently used to reconstruct rest-cell geometry.
    if max(abs(x-y) for p,q in zip(positions,initialized['positions']) for x,y in zip(p,q))>1e-14:
        raise ValueError('Initial geometry differs from source')
    groups,pairs=source_bulk_groups(model,positions,temperature=s['0x60'],sections=sections,layers=layers)
    links=[]
    for profile in range(count):
        row=[]
        for direction in range(8 if axisymmetric else 4):
            link=initialized['links'].get((profile,direction))
            row.append(None if link is None else dict(rest_length=link.rest_length_a,
                tension_stiffness=link.tension_stiffness,compression_stiffness=link.compression_stiffness,
                damping=link.damping,bypass_transition=link.bypass_transition,
                tension_fraction=s['0x130'],compression_fraction=s['0x138'],blend=s['0x140']))
        links.append(row)
    inputs=dict(inner_geometry=[p['inner'] for p in a['profile']],outer_geometry=[p['outer'][:2] for p in a['profile']],
        layers=layers,sections=sections,link_coefficients=links,
        anchor_stiffness=[p['c0_c8'][1] for p in a['profile']],
        plane_stiffness=[p['plane_stiffness_2c8'] for p in a['profile']],
        plane_normal=tuple(s[hex(o)] for o in (0x70,0x78,0x80)),outer_pressure=s['0x38'],
        target_x=s['0x98'],target_z=s['0xa0'],angular_speed=s['0x68'],rotational_blend=s['0x268'],
        selected_force=tuple(s[hex(o)] for o in (0xc8,0xd0,0xd8)),
        selected_torque=tuple(s[hex(o)] for o in (0xe0,0xe8,0xf0)),reference_geometry=bool(flags['0xf8']))
    if bulk_force_kernel is not None:inputs['bulk_force_kernel']=bulk_force_kernel
    active=count*layers if axisymmetric else len(positions)
    if axisymmetric:inputs.pop('rotational_blend')
    stable_history=all('previous_force' in node for node in b['states'][:active])
    # The UI recomputes current forces even while integration is idle. A memory
    # snapshot can therefore contain force-phase intermediates. After-step
    # previous_force(+98/a0/a8) is the history actually copied by9a3cd0 and is
    # stable until the next integration; prefer it over before.force.
    history=tuple(tuple(n['previous_force']) for n in b['states'][:active]) if stable_history else tuple(tuple(n['force']) for n in a['states'][:active])
    carried=history+tuple(tuple(n['force']) for n in a['states'][active:])
    state=StepState(positions,tuple(tuple(n['velocity']) for n in a['states']),
        carried,initialized['masses'],groups,s['0x18'],a['step_counter'],
        s['0x28'],s['0x88'],(s['0xb8'],s['0xc0']),s['0xb0'])
    step=axisymmetric_step if axisymmetric else nonaxisymmetric_step
    extra={'previous_plane_magnitudes':tuple(n['contact90'] for n in a['states'])} if axisymmetric else {}
    result=step(state,assembly_inputs=inputs,**extra,
        gas=GasSettings(bool(flags['0x40']),s['0x48'],s['0x50'],s['0x58'],s['0x120']),
        step_factor=s['0x10'],time_scale=s['0x8'],auto_damping=bool(flags['0x20']),goal_load=s['0x90'],capture_stages=False)
    new=result.state
    # UI Convergence Criteria getter recalculates forces after movement without
    # refreshing rotations. Compare that separately from forces used to move.
    assembler=assemble_axisymmetric if axisymmetric else assemble_forces
    extra={'existing_forces':new.forces,'existing_plane_magnitudes':result.assembly.plane_magnitudes} if axisymmetric else {}
    ui=assembler(new.positions,new.velocities,new.masses,bulk_groups=new.bulk_groups,
        plane_offset=new.plane_offset,patch_force=new.patch_force,width_parameter=new.width_parameter,
        inner_pressure=result.pressure_pa,refresh_rotations=False,capture_stages=False,**extra,**inputs)
    artifact=difference([n['force'] for n in a['states'][:active]],history)
    artifact['nodes_above_1e_8_n']=sum(math.sqrt(sum((x-y)**2 for x,y in zip(node['force'],row)))>1e-8 for node,row in zip(a['states'],history))
    inferred=tuple(tuple((v*node['mass']/result.effective_dt+.1*old)/1.1 for v,old in zip(node['velocity'],row)) for node,row in zip(b['states'],history))
    subset={}
    if axisymmetric:
        subset['active_positions_m']=difference(new.positions[:active],[n['position'] for n in b['states'][:active]])
        subset['active_velocities_m_s']=difference(new.velocities[:active],[n['velocity'] for n in b['states'][:active]])
        ids=list(range(active,active*2))+list(range(active*(sections-1),active*sections))
        subset['neighbor_positions_m']=difference([new.positions[i] for i in ids],[b['states'][i]['position'] for i in ids])
        subset['neighbor_velocities_m_s']=difference([new.velocities[i] for i in ids],[b['states'][i]['velocity'] for i in ids])
        from tyres.reconstruction.qsa_display import update_axisymmetric_display
        displayed=update_axisymmetric_display(new,symmetric=True,counter=7,profile_count=count,layer_count=layers,section_count=sections)
        subset['display_branch_counter']=7
        subset['display_counter_was_captured']=False
        subset['display_branch_note']='Select verified every-eighth-frame expansion branch; actual frame counter not captured'
        subset['after_display_positions_m']=difference(displayed.state.positions,[n['position'] for n in b['states']])
        subset['after_display_velocities_m_s']=difference(displayed.state.velocities,[n['velocity'] for n in b['states']])
    return dict(source_sha256=model.sha256,before_sha256=hashlib.sha256(before.read_bytes()).hexdigest(),
        after_sha256=hashlib.sha256(after.read_bytes()).hexdigest(),state_nodes=len(positions),active_nodes=active,axisymmetric=axisymmetric,
        native_step_counters=[a['step_counter'],b['step_counter']],effective_dt_s=result.effective_dt,
        positions_m=difference(new.positions,[n['position'] for n in b['states']]),
        velocities_m_s=difference(new.velocities,[n['velocity'] for n in b['states']]),
        force_history_source='after.previous_force native step history' if stable_history else 'before.force potentially non-atomic UI phase',
        stable_force_history_available=stable_history,
        before_force_vs_recorded_history_n=artifact,
        inferred_used_force_vs_recorded_history_n=difference(inferred,history),
        reconstructed_used_force_vs_native_inferred_n=difference(result.assembly.forces[:active],inferred),
        post_ui_forces_diagnostic_n=difference(ui.forces[:active],[n['force'] for n in b['states'][:active]]),
        post_ui_force_comparison_is_validation=False,
        axisymmetric_subsets=subset,
        damping=dict(actual=new.damping,native=b['settings_f64']['0x28']),
        limitations=['Single stationary initial-state step, no equilibrium or loaded-contact validation',
                    'Native initial positions, recorded step history, geometry, anchors, plane coefficients and controls supplied',
                    'Masses, links and bulk parameters reconstructed from TGM',
                    'Idle flags gate integration; UI still recomputes current forces; current-force arrays are non-atomic diagnostics only',
                    'After.previous_force is stable until the next integration; absent recorded history makes integration comparison inconclusive'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before',type=Path);parser.add_argument('after',type=Path);parser.add_argument('tgm',type=Path)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--bulk-helper',type=Path);args=parser.parse_args()
    if args.out.resolve() in {p.resolve() for p in (args.before,args.after,args.tgm)}:parser.error('Output must differ from inputs')
    kernel=None
    if args.bulk_helper:
        from tyres.reconstruction.native_bulk import NativeHexForce
        kernel=NativeHexForce(args.bulk_helper)
    report=compare(args.before,args.after,args.tgm,bulk_force_kernel=kernel)
    if kernel is not None:report['bulk_kernel_build']=kernel.build_report
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2))
