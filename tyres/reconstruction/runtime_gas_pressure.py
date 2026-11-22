"""Observed ModMode9894d0 four-iteration gas/volume pressure update.

Inputs are prepared Cp and volume lookups. Native CRT pow is injectable;
the near-unity polynomial follows0b32f0 without calling host libm.
Offline domain checks reject unphysical/singular states rather than reproducing
native invalid floating-point propagation. No whole-runtime parity implied.
"""
from bisect import bisect_right
from dataclasses import dataclass
import math
try:
    from .gas_state import GasState
except ImportError:
    from gas_state import GasState

GAS_CONSTANT=8.31447215
ATMOSPHERIC_REFERENCE=101325.0


@dataclass(frozen=True)
class PreparedGasCp:
    axis: tuple
    values: tuple
    boundary_policy: tuple

    def __post_init__(self):
        if not self.axis or len(self.axis)!=len(self.values) or any(len(row)!=2 for row in self.axis):
            raise ValueError('Matching nonempty Cp axis/value records required')
        if len(self.boundary_policy)!=4:
            raise ValueError('Four prepared Cp boundary parameters required')
        if not all(math.isfinite(v) for row in self.axis for v in row) or not all(map(math.isfinite,(*self.values,*self.boundary_policy))):
            raise ValueError('Finite Cp records required')
        if any(a[0]>=b[0] for a,b in zip(self.axis,self.axis[1:])):
            raise ValueError('Strictly increasing Cp axis required')

    def evaluate(self, temperature):
        if not math.isfinite(temperature):raise ValueError('Finite Cp temperature required')
        if len(self.axis)==1:return self.values[0]
        i=min(max(bisect_right([row[0] for row in self.axis],temperature)-1,0),len(self.axis)-2)
        fraction=(temperature-self.axis[i][0])*self.axis[i][1]
        lo_scale,lo_min,hi_scale,hi_max=self.boundary_policy
        if fraction<0:fraction=max(lo_min,lo_scale*fraction)
        elif fraction>1:fraction=min(hi_max,(fraction-1.)*hi_scale+1.)
        return (self.values[i+1]-self.values[i])*fraction+self.values[i]


def native_pressure_power(base, exponent, *, crt_pow=math.pow):
    """Return value and branch; CRT fallback is host-dependent unless supplied."""
    if not math.isfinite(base) or not math.isfinite(exponent):
        raise ValueError('Finite power operands required')
    x=base-1.0
    if abs(x)<0.00072 and abs(exponent)<10.0:
        z=((1.0-(0.5-(0.3333333333333333-(0.25-x*0.2)*x)*x)*x)*x)*exponent
        value=((((z*0.008333333333333333+0.041666666666666664)*z+0.16666666666666666)*z+0.5)*z+1.0)*z+1.0
        branch='near_unity_polynomial'
    else:
        value=crt_pow(base,exponent) if base>=0 else -crt_pow(-base,exponent)
        branch='nonnegative_crt' if base>=0 else 'negative_signed_crt'
    if not math.isfinite(value):raise ValueError('Nonfinite power result')
    return value,branch


@dataclass(frozen=True)
class GasPressureResult:
    state: GasState
    initial_pressure: float
    iterations: tuple
    final_coefficients: tuple


def update_gas_pressure(state, *, thermal_enabled, cp, gas_factor_1268,
                        carcass_temperature, rotation_squared, contact_normal_load,
                        volume_coefficients, crt_pow=math.pow):
    """volume_coefficients(gaugeP,carcassT,omegaSquared) returns four doubles.

state.temperature_k is AFTER sector heat, before9894d0. Its volume is the
previous runtime12b0. Exactly four finite-difference Newton steps are executed;
no tolerance termination, damping or extra convergence steps are introduced.
"""
    scalars=(state.volume_m3,state.amount_mol,state.temperature_k,state.absolute_pressure_pa,
             gas_factor_1268,carcass_temperature,rotation_squared,contact_normal_load)
    if not isinstance(thermal_enabled,bool) or not all(map(math.isfinite,scalars)):
        raise ValueError('Explicit thermal flag and finite gas inputs required')
    if min(state.volume_m3,state.amount_mol,state.temperature_k,state.absolute_pressure_pa)<=0:
        raise ValueError('Positive gas state required')
    if not thermal_enabled:return GasPressureResult(state,state.absolute_pressure_pa,(),())
    initial_pressure=((state.amount_mol*GAS_CONSTANT)*state.temperature_k)/state.volume_m3
    inverse_initial=1.0/initial_pressure
    pressure=initial_pressure;temperature=state.temperature_k;trace=[]
    def volume(p):
        coefficients=tuple(volume_coefficients(p-ATMOSPHERIC_REFERENCE,carcass_temperature,rotation_squared))
        if len(coefficients)!=4 or not all(map(math.isfinite,coefficients)):
            raise ValueError('Four finite volume coefficients required')
        a,b,c,d=coefficients;f=contact_normal_load
        value=((d*f+c)*f+b)*f+a
        if not math.isfinite(value) or value<=0:raise ValueError('Positive finite lookup volume required')
        return value,coefficients
    for index in range(4):
        old_pressure=pressure
        mean_temperature=(state.temperature_k+temperature)*0.5
        specific_heat=cp.evaluate(mean_temperature)
        if not math.isfinite(specific_heat) or specific_heat<=0:raise ValueError('Positive finite Cp required')
        gamma=(specific_heat+gas_factor_1268*GAS_CONSTANT)/specific_heat
        if not math.isfinite(gamma) or gamma<=0:raise ValueError('Positive finite gas exponent required')
        exponent=-1.0/gamma
        v,coefficients=volume(pressure)
        p0,branch0=native_pressure_power(inverse_initial*pressure,exponent,crt_pow=crt_pow)
        residual=v-p0*state.volume_m3
        probe_pressure=pressure+1.0
        v1,probe_coefficients=volume(probe_pressure)
        p1,branch1=native_pressure_power(probe_pressure*inverse_initial,exponent,crt_pow=crt_pow)
        slope=(v1-p1*state.volume_m3)-residual
        if slope==0 or not math.isfinite(slope):raise ValueError('Singular gas pressure correction')
        pressure=pressure-residual/slope
        if not math.isfinite(pressure) or pressure<=0:raise ValueError('Gas correction left positive pressure domain')
        scale,branch_t=native_pressure_power(pressure*inverse_initial,(1.0-gamma)*exponent,crt_pow=crt_pow)
        temperature=scale*state.temperature_k
        trace.append(dict(iteration=index,pressure_before=old_pressure,mean_temperature=mean_temperature,
                          specific_heat=specific_heat,gamma=gamma,volume_coefficients=coefficients,
                          probe_coefficients=probe_coefficients,residual=residual,slope=slope,
                          pressure_after=pressure,temperature_after=temperature,
                          power_branches=(branch0,branch1,branch_t)))
    final_volume,coefficients=volume(pressure)
    return GasPressureResult(GasState(final_volume,state.amount_mol,temperature,pressure),initial_pressure,
                             tuple(trace),coefficients)
