"""Proven prepared history/load and material inputs before989870 dispatcher."""
from dataclasses import dataclass
import math
try:
    from .runtime_logspeed import f32
    from .runtime_friction import prepared_curve,pressure_factor,mix_coefficients
except ImportError:
    from runtime_logspeed import f32
    from runtime_friction import prepared_curve,pressure_factor,mix_coefficients


def prepare_spring_damping(*,previous_f88,pressure,temperature,rotation_squared,
                          affine_f90,affine_fb0,affine_fe0,affine_1000,
                          runtime_fd0,runtime_fd8,material_1d8,material_1e0,material_1e8):
    """989f35..98a17c coefficient production; affine tuples are(base,P,T,R²).

    Producer meaning of affine values remains offset-labelled. Returned f88
    reset is explicit, allowing caller to preserve frame-level counter timing.
    """
    if type(previous_f88) is not int or not 0<=previous_f88<=0xffffffff:raise ValueError('Native uint32 previous contact counter required')
    rows=tuple(tuple(row) for row in (affine_f90,affine_fb0,affine_fe0,affine_1000))
    if any(len(row)!=4 for row in rows):raise ValueError('Four four-coefficient affine records required')
    values=(pressure,temperature,rotation_squared,runtime_fd0,runtime_fd8,material_1d8,material_1e0,material_1e8,*(v for row in rows for v in row))
    if not all(map(math.isfinite,values)):raise ValueError('Finite prepared material inputs required')
    count=max(1,previous_f88);evaluated=[];clamped=[]
    for base,p,t,r in rows:
        value=((pressure*p+base)+temperature*t)+rotation_squared*r
        evaluated.append(value);clamped.append(max(.01*base,value))
    if any(value==0 for value in clamped):raise ValueError('Zero native compliance denominator')
    ca=count/clamped[0];cb=count/clamped[1];ba=1./clamped[2];bb=1./clamped[3]
    inverse0=material_1d8*ba+ca;inverse1=material_1d8*bb+cb
    damp0=count*runtime_fd0+material_1e0;damp1=count*runtime_fd8+material_1e8
    if any(value==0 for value in (inverse0,inverse1,damp0,damp1)):raise ValueError('Zero native spring/damping denominator')
    if not all(map(math.isfinite,(*evaluated,*clamped,ca,cb,ba,bb,inverse0,inverse1,damp0,damp1,1./inverse0,1./inverse1,1./damp0,1./damp1))):raise ValueError('Nonfinite spring/damping arithmetic')
    return {'1f0':1./inverse0,'1f8':inverse0,'200':1./inverse1,'208':inverse1,'210':1./damp0,'218':1./damp1,
            'effective_contact_count':count,'reset_f88':0,'affine_values':tuple(evaluated),'clamped_values':tuple(clamped),
            'compliance_parts':(ca,cb,ba,bb)}


def prepared_relaxation(dt,runtime_rate):
    """min(1,dt*runtime748/750), preserving native absence of lower clamp."""
    if not math.isfinite(dt) or not math.isfinite(runtime_rate):raise ValueError('Finite timestep/rate required')
    return min(1.,dt*runtime_rate)


@dataclass(frozen=True)
class InitialHistory:
    history: float
    stored_history_for_transition: float
    target: float
    effective_load_before_area: float
    effective_load_after_area: float
    normal_load: float
    normal_heat_input: float
    auxiliary_normal: float
    increments_f88: bool
    suppressed_normal_terms: bool


def initial_history(*,state_code,stored_history,static_curve,kinetic_curve,material_1c0,material_1b8,
                    material_1d0,material_1c8,static_adhesion_scale,kinetic_adhesion_scale,
                    static_relaxation,kinetic_relaxation,normal_load,normal_heat_input,auxiliary_normal,area_weight):
    """State-specific history before thermal prephase and pressure correction.

    On history>normal load native zeros all three prepared normal quantities,
    not just effective load. State0 resets STORED history before provisional
    half-relaxation; its activation branch later computes final history anew.
    """
    if state_code not in (0,1,2):raise NotImplementedError('Only states0/1/2 supported')
    values=(stored_history,static_curve,kinetic_curve,material_1c0,material_1b8,material_1d0,material_1c8,
            static_adhesion_scale,kinetic_adhesion_scale,static_relaxation,kinetic_relaxation,normal_load,normal_heat_input,auxiliary_normal,area_weight)
    if not all(map(math.isfinite,values)):raise ValueError('Finite prepared history inputs required')
    old=f32(stored_history)
    if state_code in (0,1):
        affine=static_curve*material_1c0+material_1b8;target=affine*static_adhesion_scale
        if state_code==0:
            old=0.;history=(static_relaxation*.5)*target  #98b949..96d target first.
        else:history=old+(target-old)*static_relaxation
    else:
        target=(kinetic_curve*material_1d0+material_1c8)*kinetic_adhesion_scale
        history=old+(target-old)*kinetic_relaxation
    accepted=history<=normal_load
    load=normal_load-history if accepted else 0.
    normal=normal_load if accepted else 0.
    heat=normal_heat_input if accepted else 0.;aux=auxiliary_normal if accepted else 0.
    weighted=load*area_weight
    if not all(map(math.isfinite,(history,load,weighted,normal,heat,aux))):raise ValueError('Nonfinite history arithmetic')
    return InitialHistory(history,old,target,load,weighted,normal,heat,aux,accepted,not accepted)


def surface_factors(table,*,surface_index,local_17e0):
    """runtime9a0+18*index static/kinetic/sliding-energy triples."""
    rows=tuple(tuple(row) for row in table)
    if type(surface_index) is not int or not 0<=surface_index<len(rows):raise ValueError('Valid native surface index required')
    if not math.isfinite(local_17e0) or any(len(row)!=3 or not all(map(math.isfinite,row)) for row in rows):raise ValueError('Finite surface triples required')
    if surface_index==0 and local_17e0!=0:
        if len(rows)<2:raise ValueError('Surface-zero blend requires entry1')
        return tuple((b-a)*local_17e0+a for a,b in zip(rows[0],rows[1]))
    return rows[surface_index]


def dispatcher_material_inputs(*,history,log_speed,material,pressure_runtime,pressure_coefficients,
                               curves,mix_inputs,surface_table,surface_index,local_17e0):
    """Prepare exact material/friction kwargs, preserving thermal phase boundary.

    history must be from initial_history. Thermal prephase belongs between
    initial_history and this call; it uses effective_load_before_area. This
    function consumes after-area load. Material spring/damper slots are explicit
    native prepared values until their separate producer is invoked.
    """
    p=pressure_factor(effective_load=history.effective_load_after_area,material_50=material['50'],
        runtime_7c8=pressure_runtime['7c8'],runtime_7cc=pressure_runtime['7cc'],runtime_7d0=pressure_runtime['7d0'],coefficients=pressure_coefficients)
    surface=surface_factors(surface_table,surface_index=surface_index,local_17e0=local_17e0)
    mixing=mix_coefficients(log_coordinate=log_speed,mixed_temperature=log_speed.mixed_temperature,
        curve838=curves['838'],curve898=curves['898'],curve8f8=curves['8f8'],curve958=curves['958'],
        pressure=p,surface_static=surface[0],surface_kinetic=surface[1],**mix_inputs)
    coefficients={'spring':(material['1f0'],material['200']),'inverse_spring':(material['1f8'],material['208']),
                  'damping':(material['210'],material['218']),'normal_load':history.normal_load,
                  'static_coefficient':mixing['mu_static'],'kinetic_coefficient':mixing['mu_kinetic']}
    if not all(math.isfinite(v) for key,value in coefficients.items() for v in (value if isinstance(value,tuple) else (value,))):raise ValueError('Finite prepared dispatcher coefficients required')
    return {'common_material':coefficients,'prepared_history':history.history,'effective_load':history.effective_load_after_area,
            'stored_history_for_transition':history.stored_history_for_transition,'surface_factors':surface,
            'sliding_energy_multiplier':surface[2],'pressure':p,'mixing':mixing}
