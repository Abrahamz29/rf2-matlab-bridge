"""Explicit resident C kernels for the bounded source-initialized R1 runtime.

The owned lookup/Cp buffers are prepared once, retained for the scene lifetime,
and shared with the C gas kernel. No reference result is computed as a fallback.
Caller corrections, collision, contact preparation and thermal phases remain
in Python. This is intentionally a separate backend from hybrid_c_bristle.
"""
from __future__ import annotations
import ctypes as ct
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path

from runtime_c_bristle_adapter import CBristleAdapter
from tyres.reconstruction.lookup_query import _query_axes, R1_BOUNDARY_POLICY
from tyres.reconstruction.runtime_gas_pressure import update_gas_pressure
from tyres.reconstruction.runtime_ring_coupling import RingCouplingResult
from tyres.reconstruction.runtime_ring_frame import ring_frame_step

D = ct.c_double
F = ct.c_float
P = ct.POINTER(D)

class Axis(ct.Structure):
    _fields_ = [('count',ct.c_size_t),('values',P)] + [(s,F) for s in ('low_scale','low_min','high_scale','high_max')]

class Lookup(ct.Structure):
    _fields_ = [('axes',Axis*3),('rows',ct.c_size_t),('runtime52',ct.POINTER(F))]

class Ring(ct.Structure):
    _fields_ = [(name,D*size) for name,size in [('position',3),('velocity',3),('orientation',9),('momentum',3),('angular_velocity',3)]] + [('inverse_mass',D)] + [(name,D*size) for name,size in [('principal_inertia',3),('inverse_principal_inertia',3),('inverse_world_inertia',6)]] + [('rotation_counter',ct.c_uint32)]

class Body(ct.Structure):
    _fields_ = [(name,D*size) for name,size in [('position',3),('velocity',3),('orientation',9),('angular_velocity',3),('force',3),('torque',3)]]

class Coupling(ct.Structure):
    _fields_ = [('ring',Body),('body',Body),('sector_heat',D*8),('damping_power',D)] + [(name,D*3) for name in ('local_force','local_torque','world_force','world_torque','rotation_vector')]

class Gas(ct.Structure):
    _fields_ = [(name,D) for name in ('volume','amount','temperature','absolute_pressure')]

class HeatCapacity(ct.Structure):
    _fields_ = [('count',ct.c_size_t),('axis_pairs',P),('values',P),('boundary',D*4)]

def _array(values):
    return (D*len(values))(*values)

def _pack(cls, value):
    return cls(**{name:(typ(*getattr(value,name)) if issubclass(typ,ct.Array) else getattr(value,name))
                  for name,typ in cls._fields_})

def _unpack(value):
    return {name:(tuple(getattr(value,name)) if issubclass(typ,ct.Array) else getattr(value,name))
            for name,typ in value._fields_}

def _checked(code, operation):
    if code:
        raise ValueError(f'C {operation} rejected input/result: {code}')

class CRuntimePrimitives(CBristleAdapter):
    def __init__(self, dll):
        super().__init__(dll)
        manifest = json.loads(self.path.with_name('manifest.json').read_text())
        native = Path(__file__).parent/'native'
        for name in ('rf2_runtime_core.c','rf2_runtime_core.h'):
            if manifest['sources'].get(name) != hashlib.sha256((native/name).read_bytes()).hexdigest():
                raise ValueError('Native runtime build is stale: '+name)
        signatures = {
            'rf2_rt_lookup_validate':[ct.POINTER(Lookup)],
            'rf2_rt_lookup_query':[ct.POINTER(Lookup),P,ct.POINTER(F),P],
            'rf2_rt_ring_step':[ct.POINTER(Ring),D,P,P,ct.POINTER(Ring)],
            'rf2_rt_ring_couple':[ct.POINTER(Body),ct.POINTER(Body),D,ct.POINTER(F),P,P,P,D,ct.POINTER(Coupling)],
            'rf2_rt_gas_update':[ct.POINTER(Gas),ct.c_int,ct.POINTER(HeatCapacity),D,ct.POINTER(Lookup),D,D,D,ct.POINTER(Gas)],
        }
        for name, signature in signatures.items():
            fn = getattr(self.lib,name)
            fn.argtypes = signature
            fn.restype = ct.c_int
        self.kernel_calls = dict(lookup=0,gas=0,gas_internal_coefficient_queries=0,
                                 ring_coupling=0,ring_integration=0)
        self._lookup = None
        self._cp = None
        self._bounded_axes = None
        self._bounded_cp = None

    def prepare_lookup(self, document, *, boundary_policy=R1_BOUNDARY_POLICY):
        axes,_ = _query_axes(document,boundary_policy)
        rows = document['table']
        if any(len(row)!=52 or any(not math.isfinite(v) or F(v).value!=v for v in row) for row in rows):
            raise ValueError('Finite exact-float32 runtime52 source table required')
        # Keep each ctypes allocation alive; C stores these pointers.
        self._axis_values = [_array(axis.values) for axis in axes]
        self._table_values = (F*(len(rows)*52))(*(v for row in rows for v in row))
        c_axes = (Axis*3)(*(Axis(len(a.values),p,a.low_scale,a.low_min,a.high_scale,a.high_max)
                           for a,p in zip(axes,self._axis_values)))
        self._lookup = Lookup(c_axes,len(rows),self._table_values)
        _checked(self.lib.rf2_rt_lookup_validate(ct.byref(self._lookup)),'lookup validation')
        self._bounded_axes = (tuple((axis.values[0], axis.values[-1]) for axis in axes)
                              if boundary_policy is None else None)
        return self.lookup

    def bind_scene(self, scene):
        if self._lookup is None:
            raise ValueError('Prepare the C lookup through the explicit source factory first')
        self._cp_axis = _array([v for row in scene.cp.axis for v in row])
        self._cp_values = _array(scene.cp.values)
        self._cp = HeatCapacity(len(scene.cp.values),self._cp_axis,self._cp_values,_array(scene.cp.boundary_policy))
        self._bounded_cp = scene.cp if self._bounded_axes is not None else None

    def lookup(self, query):
        if self._lookup is None or len(query)!=3:
            raise ValueError('Prepared C lookup and three query values required')
        if self._bounded_axes is not None and not all(
                lower <= value <= upper for value, (lower, upper) in zip(query, self._bounded_axes, strict=True)):
            raise ValueError('Outside stored grid: native extrapolation settings not established')
        output = (F*52)()
        coefficients = (D*4)()
        _checked(self.lib.rf2_rt_lookup_query(ct.byref(self._lookup),_array(query),output,coefficients),'lookup')
        self.kernel_calls['lookup'] += 1
        row = list(output)
        # Only the three physical fields consumed by runtime initialization
        # and advance are returned. This is not the diagnostic lookup API.
        return dict(runtime52=row,node7=[row[i:i+4] for i in range(24,52,4)],
                    coefficients_float64=tuple(coefficients))

    def gas_update(self, state, *, thermal_enabled, gas_factor,
                   carcass_temperature, rotation_squared, contact_normal_load):
        if self._cp is None or self._lookup is None or type(thermal_enabled) is not bool:
            raise ValueError('Bound C scene and explicit thermal flag required')
        if self._bounded_cp is not None:
            return update_gas_pressure(state,thermal_enabled=thermal_enabled,cp=self._bounded_cp,
                gas_factor_1268=gas_factor,carcass_temperature=carcass_temperature,
                rotation_squared=rotation_squared,contact_normal_load=contact_normal_load,
                volume_coefficients=lambda p,t,w: self.lookup((p,t,w))['coefficients_float64']).state
        source = Gas(state.volume_m3,state.amount_mol,state.temperature_k,state.absolute_pressure_pa)
        result = Gas()
        _checked(self.lib.rf2_rt_gas_update(ct.byref(source),int(thermal_enabled),ct.byref(self._cp),gas_factor,
            ct.byref(self._lookup),carcass_temperature,rotation_squared,contact_normal_load,ct.byref(result)),'gas update')
        self.kernel_calls['gas'] += 1
        self.kernel_calls['gas_internal_coefficient_queries'] += 9 if thermal_enabled else 0
        return replace(state,volume_m3=result.volume,amount_mol=result.amount,
                       temperature_k=result.temperature,absolute_pressure_pa=result.absolute_pressure)

    def ring_body_coupling(self, ring, body, *, dt, coefficients12,
                           stiffness6, damping6, sector_heat, previous_damping_power):
        if len(coefficients12)!=12 or len(stiffness6)!=6 or len(damping6)!=6 or len(sector_heat)!=8:
            raise ValueError('Complete prepared coupling inputs required')
        cr = _pack(Body,ring)
        cb = _pack(Body,body) if body is not None else None
        result = Coupling()
        _checked(self.lib.rf2_rt_ring_couple(ct.byref(cr),ct.byref(cb) if cb is not None else None,dt,
            (F*12)(*coefficients12),_array(stiffness6),_array(damping6),_array(sector_heat),
            previous_damping_power,ct.byref(result)),'ring coupling')
        self.kernel_calls['ring_coupling'] += 1
        if body is None:
            return RingCouplingResult(ring,None,tuple(result.sector_heat),result.damping_power,(),(),(),(),())
        return RingCouplingResult(replace(ring,**_unpack(result.ring)),replace(body,**_unpack(result.body)),
            tuple(result.sector_heat),result.damping_power,
            *(tuple(getattr(result,name)) for name in ('local_force','local_torque','world_force','world_torque','rotation_vector')))

    def ring_step(self, state, dt, force, torque):
        if len(force)!=3 or len(torque)!=3:
            raise ValueError('Three-component ring force and torque required')
        source = _pack(Ring,state)
        result = Ring()
        _checked(self.lib.rf2_rt_ring_step(ct.byref(source),dt,_array(force),_array(torque),ct.byref(result)),'ring integration')
        self.kernel_calls['ring_integration'] += 1
        return replace(state,**_unpack(result))

    def ring_frame_step(self, state, dt, force, torque, **kwargs):
        # Preserve Python caller mass-center/external-force correction order;
        # only its impulse+drift operation is routed to the C integrator.
        return ring_frame_step(state,dt,force,torque,integrate=self.ring_step,**kwargs)
