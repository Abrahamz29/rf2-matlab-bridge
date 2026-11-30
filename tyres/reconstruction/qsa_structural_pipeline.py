"""First five native structural tests, one controller frame per advance.

No patch tests, output TGM, or inferred initialization of native global history.
Results are observed before that frame's optional display expansion.
"""
from dataclasses import asdict,replace
import math
from .qsa_automated import structural_settings,prepare_structural_test,run_structural_block,AdaptiveHistory
from .qsa_display import update_axisymmetric_display
from .qsa_observers import observe_ring,total_inertia,ring_inertia
from .qsa_air_volume import air_volume
from .qsa_compliance import structural_reduction_history,RingObservation
from .qsa_preparation import _field
from .qsa_lookup_profile_direction import lookup_profile_from_solved_state

class StructuralPipeline:
    def __init__(self,model,base_settings,*,total_mass,condition,adaptive_history,display_counter,rounding_policy,
                 rsqrtss=None,bulk_force_kernel=None,stage_kernel=None,prepare=prepare_structural_test,block=run_structural_block,
                 atan2_fn=None,sin_cos_fn=None):
        if rounding_policy!='nearest_even':raise ValueError('Only explicit default-MXCSR nearest_even currently implemented')
        if type(display_counter) is not int or not 0<=display_counter<=0xffffffff:raise ValueError('uint32 displaycounter required')
        self.model=model;self.base=dict(base_settings);self.total_mass=total_mass;self.condition=dict(condition)
        self.history=adaptive_history;self.display_counter=display_counter;self.rounding_policy=rounding_policy
        self.rsqrtss=rsqrtss;self.prepare=prepare;self.block=block
        self.atan2_fn=atan2_fn;self.sin_cos_fn=sin_cos_fn
        self.bulk_force_kernel=bulk_force_kernel;self.stage_kernel=stage_kernel
        self.case_index=0;self.initialized=False;self.prepared=None;self.state=None;self.contact=()
        self.frames=0;self.completed=[];self.last_completion=None;self.last_adaptive=();self.reduction=None
        self.current_settings=None;self.symmetric=True
    @property
    def done(self):return self.case_index==5
    def advance(self):
        if self.done:raise ValueError('All five tests already completed')
        case=self.case_index;event={'frame':self.frames,'test_index':case}
        if not self.initialized:
            settings,symmetric=structural_settings(self.base,test_index=case,total_mass=self.total_mass,**self.condition)
            if self.state is not None:settings.update(ramp=self.state.ramp,damping=self.state.damping)
            prepared=self.prepare(self.model,settings,axisymmetric=symmetric)
            actual=0.
            for mass in prepared.state.masses:actual+=mass
            if actual!=self.total_mass:raise ValueError('Declared source total mass differs from fresh initialization')
            self.current_settings=settings;self.prepared=prepared;self.state=prepared.state
            self.contact=prepared.plane_magnitudes;self.symmetric=symmetric;self.initialized=True
            if self.rsqrtss is not None:self.prepared.assembly_inputs['rsqrtss']=self.rsqrtss
            if self.bulk_force_kernel is not None:self.prepared.assembly_inputs['bulk_force_kernel']=self.bulk_force_kernel
            if self.stage_kernel is not None and not symmetric:self.prepared.assembly_inputs['stage_kernel']=self.stage_kernel
            event['event']='initialized_fresh_source'
        else:
            result=self.block(self.state,assembly_inputs=self.prepared.assembly_inputs,gas=self.prepared.gas,
                axisymmetric=self.symmetric,plane_magnitudes=self.contact,adaptive_history=self.history,
                round_to_int=round,step_factor=self.current_settings['step_factor'],time_scale=self.current_settings['time_scale_s'],
                goal_load=self.current_settings['goal_load_n'])
            self.state=result.state;self.contact=result.plane_magnitudes;self.history=result.adaptive_history
            self.last_completion=result.completion;self.last_adaptive=result.observations
            event.update(event='relaxed_block',completion=asdict(result.completion),adaptive=[asdict(x) for x in result.observations])
            if result.completion.complete:
                self.completed.append(self.observe(case));self.case_index+=1;self.initialized=False
                event['event']='completed_test';event['observation']=self.completed[-1]
                if self.done:
                    observations=[RingObservation(tuple(x['ring']['center']),tuple(x['ring']['rotation'])) for x in self.completed]
                    self.reduction=structural_reduction_history(self.total_mass,observations)
        # 7dc350: result storage occurs before display expansion in the frame.
        display=update_axisymmetric_display(self.state,symmetric=self.symmetric,counter=self.display_counter,
            profile_count=len(self.prepared.assembly_inputs['outer_geometry']),layer_count=self.prepared.assembly_inputs['layers'],
            section_count=self.prepared.assembly_inputs['sections'])
        self.state=display.state;self.display_counter=display.counter;self.frames+=1
        event.update(display_expanded=display.expanded,display_counter=self.display_counter)
        return event
    def observe(self,case):
        inputs=self.prepared.assembly_inputs;state=self.state
        factors=tuple(_field(node,'RingAndRim')[0] for node in self.model.nodes)
        options=dict(section_count=inputs['sections'],layer_count=inputs['layers'])
        ring=observe_ring(state.positions,state.masses,factors,inputs['inner_geometry'],inputs['outer_geometry'],
                          atan2_fn=getattr(self,'atan2_fn',None),
                          sin_cos_fn=getattr(self,'sin_cos_fn',None),**options)
        result={'test_index':case,'ring':asdict(ring),'completion':asdict(self.last_completion),
            'observation_state':'integration buffer before controller display expansion'}
        if case==0:
            inertia=total_inertia(state.positions,state.masses)
            ri=ring_inertia(state.positions,state.masses,factors,**options)
            volume=air_volume(state.positions,[x[0] for x in inputs['inner_geometry']],rim_volume=self.prepared.gas.rim_volume,axisymmetric=True,**options)
            result['header0_11']=(*inertia,ring.center[0],ring.rotation[0],*ri,volume.volume,0.,0.,0.)
            result['lookup_profile_f64']=lookup_profile_from_solved_state(
                state.positions, inputs['inner_geometry'], inputs['outer_geometry'],
                section_count=inputs['sections'], layer_count=inputs['layers'])
        return result
