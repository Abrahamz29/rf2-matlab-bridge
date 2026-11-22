"""Thermal part of 14098d510, on explicit ten-cell/nine-material inputs.

Does not reconstruct removed-mass/inertia fields18..48, sector scheduling,
gas specific-heat interpolation, or the later pressure/volume solve. No native
output parity is claimed. Material keys are native hexadecimal offsets.
"""
from dataclasses import dataclass, replace
import math
try:
    from .runtime_heat_wear import transfer_depth_heat, _state
    from .runtime_sector_pow import sector_power
except ImportError:
    from runtime_heat_wear import transfer_depth_heat, _state
    from runtime_sector_pow import sector_power

FIXED_INTERVAL = 0.005333333333333333
MATERIAL_KEYS = ('0','20','28','48','98','f8','100','108','120','128','130',
                 '138','140','148','160','168','170','178','1a0','1a8','1b0')


@dataclass(frozen=True)
class SectorThermalResult:
    states: tuple
    remaining_times_28: tuple
    histories_f0: tuple
    gas_temperature_12c0: float
    weighted_temperature_50: float
    sector_heat_58: float
    convection_coefficients: tuple
    radiation_coefficients: tuple
    stages: tuple


def update_sector_thermal(states, materials, *, remaining_times_28, histories_f0,
                          thermal_enabled, wear_enabled, sector_heat_58,
                          gas_temperature, gas_factor, angular_speed,
                          radius_718, emissivity_1250, history_origin_b58,
                          history_rate_b60, dt=FIXED_INTERVAL, gas_accumulator=None):
    """All inputs explicitly prepared; input arrays are not mutated.

states shape10x9, materials9, timer/history shapes10x7. Cell order is the
sector's native ten-index list, with distinct cells; last cell is a boundary.
Gas temperature is frozen for exchange differences; gas_accumulator is the
separate running gas state (defaults to gas_temperature for a standalone call).
Depth reset/sidewall intervals remain the native constant even if dt differs.
    """
    if not isinstance(thermal_enabled, bool) or not isinstance(wear_enabled, bool):
        raise ValueError('Explicit thermal and wear flags required')
    if len(states)!=10 or any(len(row)!=9 for row in states) or len(materials)!=9:
        raise ValueError('Ten distinct angular cells and nine materials required')
    if any(len(a)!=10 or any(len(row)!=7 for row in a) for a in (remaining_times_28,histories_f0)):
        raise ValueError('Timers and histories must have shape10x7')
    for row in states:
        for state in row: _state(state)
    if gas_accumulator is None: gas_accumulator=gas_temperature
    scalars=(gas_accumulator,sector_heat_58,gas_temperature,gas_factor,angular_speed,radius_718,
             emissivity_1250,history_origin_b58,history_rate_b60,dt)
    if not all(map(math.isfinite,scalars)):
        raise ValueError('Finite prepared sector scalars required')
    for material in materials:
        if not all(math.isfinite(material[k]) for k in MATERIAL_KEYS):
            raise ValueError('Finite prepared material coefficients required')
    timers=[list(row) for row in remaining_times_28];history=[list(row) for row in histories_f0]
    if not all(math.isfinite(v) for a in (timers,history) for row in a for v in row):
        raise ValueError('Finite timers and histories required')
    current=[list(row) for row in states]
    t=[[list(state.temperatures) for state in row] for row in states]
    sums=[]
    for m in range(9):
        total=0.
        for c in range(9): total=total+t[c][m][0]
        sums.append(total)
    weighted=sums[0]*materials[0]['98']
    for m in range(1,9): weighted=sums[m]*materials[m]['98']+weighted
    stages=[]
    def snapshot(name):
        stages.append((name,tuple(tuple(tuple(v) for v in row) for row in t)))
    def finish(gas,conv=(),rad=()):
        out=tuple(tuple(replace(current[c][m],temperatures=tuple(t[c][m])) for m in range(9)) for c in range(10))
        for row in out:
            for state in row: _state(state)
        if not math.isfinite(gas): raise ValueError('Nonfinite gas result')
        return SectorThermalResult(out,tuple(map(tuple,timers)),tuple(map(tuple,history)),gas,
                                   weighted,0.,tuple(conv),tuple(rad),tuple(stages))
    if not thermal_enabled: return finish(gas_accumulator)
    for m in (0,8):
        heat=(sector_heat_58*0.006944444444444444)*materials[m]['108']
        for c in range(9): t[c][m][0]=heat+t[c][m][0]
    old0=[[v[0] for v in row] for row in t];old4=[[v[4] for v in row] for row in t]
    snapshot('sector_heat')
    def depth(c,m,interval):
        material=materials[m]
        state=replace(current[c][m],temperatures=tuple(t[c][m]))
        state=transfer_depth_heat(state,interval,**{'material_'+k:material[k] for k in ('178','1a0','1a8','1b0')}).state
        current[c][m]=state;t[c][m]=list(state.temperatures)
    for c in range(9):
        for m in range(1,8):
            depth(c,m,timers[c][m-1]);timers[c][m-1]=FIXED_INTERVAL
            if wear_enabled:
                history[c][m-1]=min(30.999999,max(0.,t[c][m][2]-history_origin_b58)*history_rate_b60+history[c][m-1])
    for m in (0,8):
        for c in range(9): depth(c,m,FIXED_INTERVAL)
    snapshot('depth_and_history')
    for c in range(9):
        for m in range(8):
            difference=(old0[c][m+1]-old0[c][m])*dt
            t[c][m][0]=difference*materials[m]['170']+t[c][m][0]
            t[c][m+1][0]=t[c][m+1][0]-difference*materials[m+1]['168']
    snapshot('cross_width')
    for c in range(9):
        for m in range(9):
            delta=((old0[c+1][m]-old0[c][m])*dt)*materials[m]['160']
            t[c][m][0]=delta+t[c][m][0];t[c+1][m][0]=t[c+1][m][0]-delta
    snapshot('circumferential')
    base=angular_speed*radius_718;conv=[]
    for mat in materials:
        inside=sector_power(base,mat['130']).value
        outside=sector_power(base,mat['148']).value
        conv.append(((inside*mat['128']+mat['120'])*((mat['28']*mat['0'])*dt),
                     (outside*mat['140']+mat['138'])*((mat['48']*mat['20'])*dt)))
    gas=gas_accumulator
    for c in range(9):
        for m,mat in enumerate(materials):
            q=(gas_temperature-old0[c][m])*conv[m][0]
            gas=gas-q*gas_factor
            t[c][m][0]=q*mat['f8']+t[c][m][0]
            t[c][m][4]=((298.15-old4[c][m])*conv[m][1])*mat['100']+t[c][m][4]
    snapshot('convection')
    common=(dt*5.67037321e-08)*emissivity_1250
    rad=[((mat['48']*mat['20'])*common)*mat['100'] for mat in materials]
    for c in range(9):
        for m in range(9):
            squared=old4[c][m]*old4[c][m]
            t[c][m][4]=(7902040563.763504-squared*squared)*rad[m]+t[c][m][4]
    snapshot('radiation')
    return finish(gas,conv,rad)
