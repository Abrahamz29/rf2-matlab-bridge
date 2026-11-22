"""Native 996bd0 timestep-search schedule with explicit numerical backend.

The backend supplies preparation, force evaluation and integration; this module
does not replace them with a surrogate stability function. All trials are kept.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class CalibrationTrial:
    index: int
    timestep: float
    lower_before: float
    upper_before: float
    baseline: float
    residual: float
    accepted: bool
    ramp_before: float
    ramp_after: float
    damping_before: float
    damping_after: float


@dataclass(frozen=True)
class CalibrationResult:
    timestep: float
    controls: dict
    state: object
    trials: tuple


def calibrate(controls, outer_geometry, *, prepare, evaluate, advance):
    """Rebuild and take two steps for each of 13 native bisection trials.

    prepare(controls) returns fresh state with zero force/history, counter -1.
    evaluate(state, controls, recalculate=bool) returns (state, sum of force
    norms), the 9a44c0 return value, not its optional maximum or completion score.
    advance(state, controls) returns (state, updated_controls), retaining ramp,
    damping and other native step side effects. Controls use the named fields
    below; all extra fields pass unchanged unless the backend updates them.

    Input controls/state are not mutated. On success saved native controls are
    restored, but ramp and other unsaved fields carry forward, followed by the
    native final preparation. Backend errors propagate: no fabricated result.
    """
    saved_keys=('axisymmetric','damping','fixed_pressure','pressure_pa',
                'carcass_temperature_k','angular_speed_rad_s','plane_normal','plane_offset')
    required=(*saved_keys,'ramp','time_scale_s')
    if any(key not in controls for key in required):
        raise ValueError('Explicit calibration controls required')
    if not math.isfinite(controls['ramp']) or not 0<=controls['ramp']<=1:
        raise ValueError('Finite initial ramp in [0,1] required')
    geometry=tuple(tuple(p) for p in outer_geometry)
    if not geometry or any(len(p)<2 or not all(math.isfinite(x) for x in p) for p in geometry):
        raise ValueError('Finite outer profile geometry required')
    current=dict(controls)
    saved={key:current[key] for key in saved_keys}
    minimum=0.
    for point in geometry:
        if point[1]<minimum: minimum=point[1]
    current.update(damping=.9,plane_normal=(0.,1.,0.),plane_offset=minimum*.95)
    lower=1e-11; upper=1e-5; baseline=None; trials=[]
    for index in range(13):
        timestep=(upper+lower)*.5
        current.update(time_scale_s=timestep,axisymmetric=False,fixed_pressure=True,
                       pressure_pa=600.,carcass_temperature_k=250.,angular_speed_rad_s=400.)
        state=prepare(dict(current))
        if index==0:
            state,baseline=evaluate(state,dict(current),recalculate=True)
        ramp_before=current['ramp']; damping_before=current['damping']
        state,current=advance(state,dict(current))
        state,current=advance(state,dict(current))
        current=dict(current)
        state,residual=evaluate(state,dict(current),recalculate=False)
        if not math.isfinite(baseline) or not math.isfinite(residual):
            raise ValueError('Nonfinite calibration residual; native exceptional state unsupported')
        accepted=not baseline<=residual
        trials.append(CalibrationTrial(index,timestep,lower,upper,baseline,residual,accepted,
                                       ramp_before,current['ramp'],damping_before,current['damping']))
        if accepted: lower=timestep
        else: upper=timestep
    timestep=lower*.96
    current.update(saved)
    current['time_scale_s']=timestep
    state=prepare(dict(current))
    return CalibrationResult(timestep,current,state,tuple(trials))
