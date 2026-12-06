"""Opt-in C prepared depth and pre/post-bristle thermal/wear calls.

No backend is changed on import. Explicit installation redirects only the
source caller aliases and restores them on exit. Materials and table creation,
forces, thermal-sector scheduling, gas and final state writes stay with caller.
"""
from __future__ import annotations
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
from pathlib import Path
from tyres.reconstruction.runtime_heat_wear import DepthState, HeatTransfer, WearUpdate
from tyres.reconstruction.runtime_thermal_contact import PreBristleThermal, PostBristleThermal

D=ct.c_double
MATERIAL_KEYS=('110','118','178','1a0','1a8','1b0','158','150','50','80','88','90',
               '180','188','190','198','68','70','100')
class State(ct.Structure):
    _fields_=[('temperatures',D*5),('thickness',D),('reciprocal',D),('coefficients',D*4)]
class TransferResult(ct.Structure):
    _fields_=[('state',State),('differences',D*4),('scaled',D*4),('changes',D*5)]
class WearResult(ct.Structure):
    _fields_=[('state',State)]+[(k,D) for k in ('requested','used','fraction')]+[('uncapped',D*4)]
class PreInput(ct.Structure):
    _fields_=[('state',State)]+[(k,D) for k in ('dt','remaining_time','normal_force','local_1898',
        'load','temperature','local_1650','local_17e0')]+[
        ('material',D*19),('runtime',D*3),('thermal_enabled',ct.c_int)]
class PreResult(ct.Structure):
    _fields_=[('state',State)]+[(k,D) for k in ('remaining_time','normal_power','old_t4','exchange')]+[('stages',(D*5)*3)]
class PostInput(ct.Structure):
    _fields_=[('state',State)]+[(k,D) for k in ('dt','sliding_power','energy_multiplier','damping_power',
        'log_coordinate','abrasion_origin','abrasion_scale')]+[
        ('abrasion',D*32),('wear_grip',D*32),('material',D*19),
        ('thermal_enabled',ct.c_int),('wear_enabled',ct.c_int)]
class PostResult(ct.Structure):
    _fields_=[('state',State)]+[(k,D) for k in ('sliding_power','abrasion_rate','requested','used','wear_grip','fraction')]+[
        (k,ct.c_int) for k in ('abrasion_index','has_abrasion','has_grip','stage_mask')]+[('stages',(D*5)*3)]

def _vector(values,n):
    values=tuple(values)
    if len(values)!=n: raise ValueError(f'Expected {n} entries')
    return (D*n)(*values)
def _state(state):
    return State(_vector(state.temperatures,5),state.thickness_30,state.reciprocal_38,_vector(state.coefficients_40_58,4))
def _result(state):
    return DepthState(tuple(state.temperatures),state.thickness,state.reciprocal,tuple(state.coefficients))
def _flag(value):
    if type(value) is not bool: raise ValueError('Explicit thermal/wear boolean required')
    return int(value)
def _materials(material,required):
    for key in required: material[key]  # Match missing prepared-input errors.
    return (D*19)(*(material.get(key,0.) if key in required else 0. for key in MATERIAL_KEYS))

class CHeatWear:
    def __init__(self,dll):
        self.path=Path(dll).resolve(strict=True)
        manifest=json.loads(self.path.with_name('manifest.json').read_text())
        self.sha256=hashlib.sha256(self.path.read_bytes()).hexdigest()
        if manifest['artifacts'].get(self.path.name)!=self.sha256:
            raise ValueError('Heat/wear DLL differs from manifest')
        native=Path(__file__).parent/'native'
        for name in ('rf2_runtime_heat_wear.c','rf2_runtime_heat_wear.h','rf2_runtime_core.h'):
            if manifest['sources'].get(name)!=hashlib.sha256((native/name).read_bytes()).hexdigest():
                raise ValueError('Heat/wear build stale: '+name)
        self.lib=ct.CDLL(str(self.path))
        for name,result in (('depth_transfer',TransferResult),('depth_wear',WearResult)):
            function=getattr(self.lib,'rf2_rt_'+name)
            function.argtypes=[ct.POINTER(State),D,ct.POINTER(D),ct.POINTER(result)]
            function.restype=ct.c_int
        for name,source,result in (('pre_bristle_thermal',PreInput,PreResult),('post_bristle_thermal',PostInput,PostResult)):
            function=getattr(self.lib,'rf2_rt_'+name)
            function.argtypes=[ct.POINTER(source),ct.POINTER(result)]
            function.restype=ct.c_int
        self.calls=dict(depth_transfer=0,depth_wear=0,pre_bristle_thermal=0,post_bristle_thermal=0)
    def _checked(self,name,*args):
        code=getattr(self.lib,'rf2_rt_'+name)(*args)
        if code: raise ValueError(f'C {name} rejected input/result: {code}')
        self.calls[name]+=1
    def transfer_depth_heat(self,state,dt,*,material_178,material_1a0,material_1a8,material_1b0):
        source=_state(state);result=TransferResult()
        material=(D*4)(material_178,material_1a0,material_1a8,material_1b0)
        self._checked('depth_transfer',ct.byref(source),dt,material,ct.byref(result))
        return HeatTransfer(_result(result.state),tuple(result.differences),tuple(result.scaled),tuple(result.changes))
    def remove_depth_material(self,state,requested_removal,*,material_80,material_88,material_90,
                              material_180,material_188,material_190,material_198):
        source=_state(state);result=WearResult()
        material=(D*7)(material_80,material_88,material_90,material_180,material_188,material_190,material_198)
        self._checked('depth_wear',ct.byref(source),requested_removal,material,ct.byref(result))
        return WearUpdate(_result(result.state),result.requested,result.used,result.fraction,tuple(result.uncapped))
    def pre_bristle_thermal(self,state,*,thermal_enabled,dt,remaining_time_28,normal_power_force,
                           local_1898,effective_load_before_area,temperature_1780,
                           local_1650,local_17e0,material,runtime):
        flag=_flag(thermal_enabled)
        keys=MATERIAL_KEYS[:8] if flag else ()
        source=PreInput(_state(state),dt,remaining_time_28,normal_power_force,local_1898,
            effective_load_before_area,temperature_1780,local_1650,local_17e0,
            _materials(material,keys),(D*3)(*(runtime[k] for k in ('7e0','7e8','7f0'))) if flag else (D*3)(),flag)
        result=PreResult()
        self._checked('pre_bristle_thermal',ct.byref(source),ct.byref(result))
        stages=tuple((name,tuple(result.stages[i])) for i,name in enumerate(
            ('normal_heat','depth_half_step','surface_exchange'))) if flag else ()
        return PreBristleThermal(_result(result.state) if flag else state,result.remaining_time,
            result.normal_power,result.old_t4 if flag else None,result.exchange,stages)
    def post_bristle_thermal(self,state,*,thermal_enabled,wear_enabled,dt,sliding_power_unscaled,
                            sliding_energy_multiplier,damping_power,log_coordinate,
                            abrasion_origin_a48,abrasion_scale_a50,abrasion_table,wear_grip_table,material):
        heat,wear=_flag(thermal_enabled),_flag(wear_enabled)
        positive=sliding_power_unscaled*sliding_energy_multiplier>0.
        keys=[]
        if positive:
            keys.append('50')
            if wear: keys.extend(('80','88','90','180','188','190','198','68','70'))
            if heat: keys.append('100')
        if heat: keys.extend(('110','118'))
        source=PostInput(_state(state),dt,sliding_power_unscaled,sliding_energy_multiplier,damping_power,
            log_coordinate,abrasion_origin_a48,abrasion_scale_a50,
            _vector(abrasion_table,32) if positive else (D*32)(),
            _vector(wear_grip_table,32) if positive and wear else (D*32)(),
            _materials(material,keys),heat,wear)
        result=PostResult()
        self._checked('post_bristle_thermal',ct.byref(source),ct.byref(result))
        stages=tuple((name,tuple(result.stages[i])) for i,name in enumerate(
            ('wear','friction_heat','damping_heat')) if result.stage_mask & (1<<i))
        return PostBristleThermal(_result(result.state) if result.stage_mask else state,
            result.sliding_power,result.abrasion_rate,result.requested,result.used,
            result.wear_grip if result.has_grip else None,
            result.abrasion_index if result.has_abrasion else None,
            result.fraction if result.has_abrasion else None,stages)
    @contextmanager
    def installed(self):
        from tyres.reconstruction import runtime_two_bristles, runtime_sector_thermal
        sites=[(runtime_two_bristles,'pre_bristle_thermal',self.pre_bristle_thermal),
               (runtime_two_bristles,'post_bristle_thermal',self.post_bristle_thermal),
               (runtime_sector_thermal,'transfer_depth_heat',self.transfer_depth_heat)]
        saved=[(module,name,getattr(module,name)) for module,name,_ in sites]
        for module,name,replacement in sites: setattr(module,name,replacement)
        try: yield self
        finally:
            for module,name,original in reversed(saved): setattr(module,name,original)
