"""Run thirteen native-schedule calibration trials on real reconstructed forces."""
import argparse
from dataclasses import asdict,dataclass,replace
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/reconstruction')]
from tyres.reconstruction.qsa_calibration import calibrate
from tyres.reconstruction.qsa_preparation import source_bulk_groups,source_plane_coefficients,source_anchor_stiffness
from tyres.reconstruction.qsa_step import StepState,GasSettings,nonaxisymmetric_step
from tyres.reconstruction.qsa_force_assembly import assemble_forces
from tyres.reconstruction.qsa_convergence import completion_metric
from qsa_source_init import initialize_source
from qsa_geometry import geometry_from_tgm
from tgm_input import load_tgm


@dataclass(frozen=True)
class Prepared:
    state: StepState
    assembly_inputs: dict
    gas: GasSettings


class SourceBackend:
    def __init__(self,model,sections):
        self.model=model;self.sections=sections;self.preparations=0;self.steps=[];self.evaluations=[]

    def prepare(self,controls):
        source=initialize_source(self.model,temperature=controls['carcass_temperature_k'],section_count=self.sections)
        geometry=geometry_from_tgm(self.model);p=source['positions'];n=len(geometry)
        sections=source['sections'];layers=source['layers'];temperature=controls['carcass_temperature_k']
        groups,_=source_bulk_groups(self.model,p,temperature=temperature,sections=sections,layers=layers)
        plane=source_plane_coefficients(self.model,p,temperature=temperature,sections=sections,layers=layers)
        links=[]
        for profile in range(n):
            row=[]
            for direction in range(4):
                link=source['links'].get((profile,direction))
                row.append(None if link is None else dict(rest_length=link.rest_length_a,tension_stiffness=link.tension_stiffness,
                    compression_stiffness=link.compression_stiffness,damping=link.damping,bypass_transition=link.bypass_transition,
                    tension_fraction=controls['tension_fraction'],compression_fraction=controls['compression_fraction'],blend=controls['transition_blend']))
            links.append(tuple(row))
        inputs=dict(inner_geometry=tuple(g.inner for g in geometry),outer_geometry=tuple(g.outer for g in geometry),layers=layers,sections=sections,
            link_coefficients=tuple(links),anchor_stiffness=source_anchor_stiffness(self.model),plane_stiffness=tuple(v.stiffness for v in plane),
            plane_normal=tuple(controls['plane_normal']),outer_pressure=controls['outer_pressure_pa'],target_x=controls['target_x'],target_z=controls['target_z'],
            angular_speed=controls['angular_speed_rad_s'],rotational_blend=controls['rotational_blend'],selected_force=tuple(controls['selected_force']),
            selected_torque=tuple(controls['selected_torque']),reference_geometry=controls['reference_geometry'])
        zeros=((0.,0.,0.),)*len(p)
        state=StepState(p,zeros,zeros,source['masses'],groups,controls['ramp'],0xffffffff,controls['damping'],controls['plane_offset'],
                        tuple(controls['patch_force']),controls['width_parameter'])
        gas=GasSettings(controls['fixed_pressure'],controls['pressure_pa'],controls['gas']['moles'],controls['gas']['temperature_k'],controls['gas']['rim_volume'])
        self.preparations+=1
        return Prepared(state,inputs,gas)

    def evaluate(self,prepared,controls,*,recalculate):
        state=prepared.state
        if recalculate:
            if not prepared.gas.fixed_pressure:raise NotImplementedError('Calibration baseline expects its native fixed-pressure branch')
            result=assemble_forces(state.positions,state.velocities,state.masses,bulk_groups=state.bulk_groups,plane_offset=state.plane_offset,
                patch_force=state.patch_force,width_parameter=state.width_parameter,inner_pressure=prepared.gas.pressure_pa,
                refresh_rotations=False,capture_stages=False,**prepared.assembly_inputs)
            state=replace(state,forces=result.forces,bulk_groups=result.bulk_groups,patch_force=result.feedback.patch_force,width_parameter=result.feedback.width_parameter)
            prepared=replace(prepared,state=state)
        mass=0.
        for value in state.masses:mass+=value
        metric=completion_metric(state.forces,total_mass=mass,full_state_count=len(state.masses),section_count=prepared.assembly_inputs['sections'])
        self.evaluations.append({'recalculate':recalculate,'force_norm_sum':metric.scaled_force_sum,'maximum_force_norm_diagnostic':metric.maximum_force_norm,'combined_error_diagnostic':metric.combined_error})
        return prepared,metric.scaled_force_sum

    def advance(self,prepared,controls):
        result=nonaxisymmetric_step(prepared.state,assembly_inputs=prepared.assembly_inputs,gas=prepared.gas,step_factor=controls['step_factor'],
            time_scale=controls['time_scale_s'],auto_damping=controls['auto_damping'],goal_load=controls['goal_load_n'],capture_stages=False)
        state=result.state;controls=dict(controls)
        controls.update(ramp=state.ramp,damping=state.damping,plane_offset=state.plane_offset,patch_force=state.patch_force,width_parameter=state.width_parameter)
        self.steps.append({'effective_dt':result.effective_dt,'counter':state.step_counter,'refresh_rotations':result.refresh_rotations,
                           'contact_load':result.measured_contact_load,'ramp':state.ramp,'damping':state.damping})
        return replace(prepared,state=state),controls


def run(tgm,settings,*,sections=4):
    from tyres.tools.smoke_qsa_source_step import validate_settings
    validate_settings(settings)
    model=load_tgm(tgm).require_valid();controls=dict(settings)
    controls.update(axisymmetric=False,fixed_pressure=settings['gas']['fixed_pressure'],pressure_pa=settings['gas']['pressure_pa'])
    backend=SourceBackend(model,sections)
    result=calibrate(controls,[n.geometry for n in model.nodes],prepare=backend.prepare,evaluate=backend.evaluate,advance=backend.advance)
    return {'source_sha256':model.sha256,'source':str(tgm),'sections':result.state.assembly_inputs['sections'],
            'sections_override':sections,'state_count':len(result.state.state.masses),'calibrated_time_scale_s':result.timestep,
            'trials':[asdict(t) for t in result.trials],'preparations':backend.preparations,'steps':backend.steps,'evaluations':backend.evaluations,
            'final_controls':result.controls,'final_force_history_zero':all(all(v==0 for v in f) for f in result.state.state.forces),
            'final_counter':result.state.state.step_counter,'status':'source-driven offline13trial numerical calibration; no native trajectory parity',
            'coefficient_policy':'anchor and plane coefficients reconstructed from source; scenario anchor/plane fields are not used as replacements',
            'limitations':['Coarse section override changes structural discretization and cannot predict full-resolution timestep.',
                           'Native bulk inverted-tetra fallback remains unsupported; failures propagate.',
                           'Native state reset details beyond retained controls still require trajectory comparison.']}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('tgm');parser.add_argument('--settings',required=True);parser.add_argument('--out',required=True)
    group=parser.add_mutually_exclusive_group();group.add_argument('--sections',type=int,default=4);group.add_argument('--full-source-sections',action='store_true')
    args=parser.parse_args();out=Path(args.out)
    if out.resolve() in (Path(args.tgm).resolve(),Path(args.settings).resolve()):parser.error('Output must differ from inputs')
    raw=Path(args.settings).read_bytes();report=run(args.tgm,json.loads(raw),sections=None if args.full_source_sections else args.sections)
    report['settings_sha256']=hashlib.sha256(raw).hexdigest();out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('sections','state_count','calibrated_time_scale_s','preparations','status')},indent=2))
