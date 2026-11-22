"""Prepared five-depth transfer and wear-state update, ModMode0b2380/0b2210.

Temperatures Kelvin; thickness/removal native length units (metres when source
geometry is SI). Material coefficients remain explicit offset-named scalars.
No capacity generation, external heat source or wear-energy law is assumed.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class DepthState:
    temperatures: tuple
    thickness_30: float
    reciprocal_38: float
    coefficients_40_58: tuple


@dataclass(frozen=True)
class HeatTransfer:
    state: DepthState
    old_temperature_differences: tuple
    scaled_differences: tuple
    temperature_changes: tuple


def _state(state):
    if len(state.temperatures)!=5 or len(state.coefficients_40_58)!=4 or not all(map(math.isfinite,(*state.temperatures,state.thickness_30,state.reciprocal_38,*state.coefficients_40_58))):
        raise ValueError('Finite five-temperature state and four coupling coefficients required')


def transfer_depth_heat(state,dt,*,material_178,material_1a0,material_1a8,material_1b0):
    """0b2380 all four differences formed from OLD temperatures before writes.

    Couplings have the prepared native rate meaning; without independently
    supplied capacities these scaled differences must not be labelled joules.
    """
    _state(state)
    if not all(map(math.isfinite,(dt,material_178,material_1a0,material_1a8,material_1b0))):raise ValueError('Finite timestep and prepared coupling coefficients required')
    t=state.temperatures;c=state.coefficients_40_58
    differences=tuple(t[i+1]-t[i] for i in range(4));q=tuple(v*dt for v in differences)
    updated=(q[0]*material_178+t[0],(t[1]-q[0]*c[0])+q[1]*c[1],
             (t[2]-q[1]*c[2])+q[2]*c[3],q[3]*material_1a8+(t[3]-q[2]*material_1a0),t[4]-q[3]*material_1b0)
    if not all(map(math.isfinite,updated)):raise ValueError('Nonfinite depth transfer result')
    result=DepthState(updated,state.thickness_30,state.reciprocal_38,c)
    return HeatTransfer(result,differences,q,tuple(a-b for a,b in zip(updated,t)))


@dataclass(frozen=True)
class WearUpdate:
    state: DepthState
    requested_removal: float
    used_removal: float
    temperature_mix_fraction: float
    uncapped_coefficients: tuple


def remove_depth_material(state,requested_removal,*,material_80,material_88,material_90,
                          material_180,material_188,material_190,material_198):
    """0b2210 ordered removal caps, temperature mixing and coupling refresh.

    Native does not lower-clamp the removal input; signed inputs are preserved.
    This helper does not derive removal from sliding energy or decide Wear on/off.
    """
    _state(state)
    values=(requested_removal,material_80,material_88,material_90,material_180,material_188,material_190,material_198)
    if not all(map(math.isfinite,values)):raise ValueError('Finite removal and prepared material values required')
    removal=requested_removal
    if state.thickness_30<=removal:removal=state.thickness_30
    if material_88<=removal:removal=material_88
    t=state.temperatures
    t4=(removal*material_90)*(t[3]-t[4])+t[4]
    t3=(removal*material_80)*(t[2]-t[3])+t[3]
    thickness=state.thickness_30-removal
    denominator=thickness+1.1754943508222875e-38
    if denominator==0:raise ValueError('Zero post-removal native reciprocal denominator')
    reciprocal=1./denominator
    fraction=removal*state.reciprocal_38  #ASM: old reciprocal, multiply first.
    t2=(t[1]-t[2])*fraction+t[2]
    raw=(reciprocal*material_180,(reciprocal*reciprocal)*material_188,
         (reciprocal*reciprocal)*material_190,reciprocal*material_198)
    if not all(map(math.isfinite,raw)):raise ValueError('Nonfinite uncapped coupling coefficient outside admitted domain')
    coefficients=tuple(value if value<=23.4375 else 23.4375 for value in raw)
    updated=DepthState((t[0],t[1],t2,t3,t4),thickness,reciprocal,coefficients)
    _state(updated)
    return WearUpdate(updated,requested_removal,removal,fraction,raw)
