"""Two proven thermal/wear phases around one989870 bristle update.

Prepared native values only; the bristle force/state computation lies BETWEEN
these phases. This is not a stand-in for the entire runtime thermal solver.
"""
from dataclasses import dataclass,replace
import math
try:
    from .runtime_heat_wear import transfer_depth_heat,remove_depth_material
except ImportError:
    from runtime_heat_wear import transfer_depth_heat,remove_depth_material


def _finite(values):
    if not all(map(math.isfinite,values)):raise ValueError('Finite prepared caller inputs required')


@dataclass(frozen=True)
class PreBristleThermal:
    state: object
    remaining_time_28: float
    normal_power_increment_13d8: float
    exchange_old_t4: float | None
    exchange_delta_t4: float
    stages: tuple


def pre_bristle_thermal(state,*,thermal_enabled,dt,remaining_time_28,normal_power_force,
                        local_1898,effective_load_before_area,temperature_1780,
                        local_1650,local_17e0,material,runtime):
    """Normal heat→half-step depth transfer→timer decrement→surface exchange.

    material keys110,118,178,1a0,1a8,1b0,158,150; runtime7e0,7e8,7f0.
    Caller supplies post-history force/load (already zeroed when native does so).
    Exchange uses saved T4 BEFORE depth transfer, not the updated T4.
    """
    if not isinstance(thermal_enabled,bool):raise ValueError('Explicit thermal flag required')
    _finite((dt,remaining_time_28,normal_power_force,local_1898,effective_load_before_area,temperature_1780,local_1650,local_17e0))
    power=normal_power_force*local_1898
    if not thermal_enabled:return PreBristleThermal(state,remaining_time_28,power,None,0.,())
    _finite(material[k] for k in ('110','118','178','1a0','1a8','1b0','158','150'))
    _finite(runtime[k] for k in ('7e0','7e8','7f0'))
    energy=power*dt;t=list(state.temperatures)
    t[0]=energy*material['110']+t[0];t[3]=energy*material['118']+t[3]
    heated=replace(state,temperatures=tuple(t));old_t4=t[4]
    transfer=transfer_depth_heat(heated,dt*.5,material_178=material['178'],material_1a0=material['1a0'],
                                 material_1a8=material['1a8'],material_1b0=material['1b0'])
    timer=remaining_time_28-dt*.5;exchange=0.;t=list(transfer.state.temperatures)
    if effective_load_before_area>0:
        exchange=(((effective_load_before_area*material['158']+runtime['7e0'])+local_1650*runtime['7e8'])+
                  local_17e0*runtime['7f0'])*(dt*.5)*(temperature_1780-old_t4)*material['150']
        t[4]=exchange+t[4]
    updated=replace(transfer.state,temperatures=tuple(t));_finite(updated.temperatures)
    return PreBristleThermal(updated,timer,power,old_t4,exchange,(('normal_heat',heated.temperatures),('depth_half_step',transfer.state.temperatures),('surface_exchange',updated.temperatures)))


@dataclass(frozen=True)
class PostBristleThermal:
    state: object
    sliding_power_scaled: float
    abrasion_rate_increment_13f0: float
    requested_removal: float
    used_removal: float
    wear_grip: float | None
    table_index: int | None
    table_fraction: float | None
    stages: tuple


def post_bristle_thermal(state,*,thermal_enabled,wear_enabled,dt,sliding_power_unscaled,
                         sliding_energy_multiplier,damping_power,log_coordinate,
                         abrasion_origin_a48,abrasion_scale_a50,abrasion_table,wear_grip_table,material):
    """Power scaling→abrasion diagnostic→optional wear→friction heat→damping heat.

    Abrasion table has32 doubles; integer index truncates toward zero then is
    clamped0..30, while fractional remainder is NOT clamped. Wear-grip index
    uses remaining thickness and31-minus-epsilon without a native index clamp.
    """
    if not isinstance(thermal_enabled,bool) or not isinstance(wear_enabled,bool):raise ValueError('Explicit thermal/wear flags required')
    _finite((dt,sliding_power_unscaled,sliding_energy_multiplier,damping_power,log_coordinate,abrasion_origin_a48,abrasion_scale_a50))
    power=sliding_power_unscaled*sliding_energy_multiplier
    rate=0.;requested=0.;used=0.;grip=None;index=None;fraction=None;stages=[]
    current=state
    if power>0:
        table=tuple(abrasion_table)
        if len(table)!=32:raise ValueError('Native abrasion table requires32 doubles')
        _finite(table);_finite((material['50'],))
        coordinate=(log_coordinate-abrasion_origin_a48)*abrasion_scale_a50
        if not -2147483648<=coordinate<2147483648:raise ValueError('Abrasion CVTTSD2SI overflow outside admitted domain')
        index=min(max(int(coordinate),0),30);fraction=coordinate-index
        sample=(table[index+1]-table[index])*fraction+table[index]
        product=sample*power
        rate=material['50']*product
        requested=(product*dt)*material['50']
        if wear_enabled:
            result=remove_depth_material(current,requested,**{'material_'+key:material[key] for key in ('80','88','90','180','188','190','198')})
            current=result.state;used=result.used_removal;stages.append(('wear',current.temperatures))
            table=tuple(wear_grip_table)
            if len(table)!=32:raise ValueError('Native wear-grip table requires32 doubles')
            _finite((*table,material['68'],material['70']))
            coordinate=(material['68']-current.thickness_30)*material['70']*30.999999
            j=int(coordinate)
            if not 0<=j<31:raise ValueError('Native wear-grip index outside prepared32-entry table')
            grip=(table[j+1]-table[j])*(coordinate-j)+table[j]
        if thermal_enabled:
            _finite((material['100'],));t=list(current.temperatures);t[4]=power*dt*material['100']+t[4]
            current=replace(current,temperatures=tuple(t));stages.append(('friction_heat',current.temperatures))
    if thermal_enabled:
        _finite((material['110'],material['118']));t=list(current.temperatures)
        t[0]=damping_power*dt*material['110']+t[0];t[3]=damping_power*dt*material['118']+t[3]
        current=replace(current,temperatures=tuple(t));stages.append(('damping_heat',current.temperatures))
    _finite((*current.temperatures,power,rate,requested,used))
    return PostBristleThermal(current,power,rate,requested,used,grip,index,fraction,tuple(stages))
