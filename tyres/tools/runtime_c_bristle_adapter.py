"""Scoped C dispatch for the complete-input R1 first/two-bristle caller.

No reference dispatcher is executed. Material/contact preparation and thermal
ordering remain in Python. Detailed dispatcher-stage traces are unavailable.
The context manager is process-global and must not be used by concurrent runs.
"""
from __future__ import annotations
from collections import Counter
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
from pathlib import Path

from tyres.reconstruction import runtime_first_bristle
from tyres.reconstruction.runtime_bristle_dispatch import BristleState, BristleDispatch
from tyres.reconstruction.runtime_bristle_sliding import PreparedLoadUpdate

D = ct.c_double
F = ct.c_float

class State(ct.Structure):
    _fields_ = [('code', ct.c_int), ('anchor', D*3), ('history_velocity', D*2), ('micro_history', F)]

class Common(ct.Structure):
    _fields_ = [(s, D*3) for s in ('point','center','tangent0','normal','tangent1')] + [(s,D*2) for s in ('velocity','spring','damping','inverse_spring')] + [(s,D) for s in ('normal_load','static_coefficient','kinetic_coefficient')]

class Activation(ct.Structure):
    _fields_ = [(s,D) for s in ('normal_velocity','penetration','dt','static_curve','material_slope','material_intercept','adhesion_scale','relaxation')]

class Update(ct.Structure):
    _fields_ = [('target',D),('halfway_history',D),('updated_history',D),('stored_history',F),('effective_load',D)]

class Result(ct.Structure):
    _fields_ = [('state',State),('branch',ct.c_int),('world_force',D*3),('world_torque',D*3)] + [(s,D) for s in ('damping_power','sliding_power','effective_load','history')] + [('tangent_force',D*2),('clamped',ct.c_int)]

BRANCHES = ('activation','nonpositive_load_state_clear','stick','stick_to_slide','slide','slide_to_stick')

def _array(v):
    return (D*len(v))(*v)

class CBristleAdapter:
    def __init__(self, dll):
        self.path = Path(dll).resolve(strict=True)
        manifest_path = self.path.with_name('manifest.json')
        manifest = json.loads(manifest_path.read_text())
        self.sha256 = hashlib.sha256(self.path.read_bytes()).hexdigest()
        if manifest['artifacts'].get(self.path.name) != self.sha256:
            raise ValueError('Native DLL does not match its build manifest')
        native = Path(__file__).parent / 'native'
        for name in ('rf2_runtime_bristle.c','rf2_runtime_bristle.h','rf2_runtime_core.h'):
            if manifest['sources'].get(name) != hashlib.sha256((native/name).read_bytes()).hexdigest():
                raise ValueError('Native bristle build is stale: '+name)
        self.lib = ct.CDLL(str(self.path))
        self.lib.rf2_bristle_dispatch.argtypes = [ct.POINTER(State),ct.POINTER(Common),D,D,ct.POINTER(Activation),ct.POINTER(Update),ct.POINTER(Result)]
        self.lib.rf2_bristle_dispatch.restype = ct.c_int
        self.lib.rf2_bristle_transition_load.argtypes = [D,F,D,D,D,D,D,D,ct.POINTER(Update)]
        self.lib.rf2_bristle_transition_load.restype = ct.c_int
        self.branches = Counter()
        self.transitions = 0

    def transition(self, **v):
        r = Update()
        keys = ('current_history','stored_history','material_input','material_slope','material_intercept','adhesion_scale','relaxation','normal_load')
        code = self.lib.rf2_bristle_transition_load(*(v[k] for k in keys),ct.byref(r))
        if code:
            raise ValueError(f'C transition rejected input/result: {code}')
        self.transitions += 1
        return PreparedLoadUpdate(r.target,r.halfway_history,r.updated_history,r.stored_history,r.effective_load)

    def dispatch(self, state, *, common, prepared_history, effective_load,
                 activation_parameters, transition_provider, rsqrtss):
        c = Common(*(_array(common[k]) for k in ('contact_point','ring_center','tangent0','normal','tangent1','tangent_velocity','spring','damping','inverse_spring')),
                   common['normal_load'],common['static_coefficient'],common['kinetic_coefficient'])
        a = None
        if state.code == 0:
            a = Activation(*(activation_parameters[k] for k in ('normal_velocity','penetration','dt','static_curve_value','material_1c0','material_1b8','static_adhesion_scale','static_relaxation')))
        s = State(state.code,_array(state.anchor),_array(state.history_velocity),state.micro_history_float32)
        r = Result()
        args = (ct.byref(s),ct.byref(c),prepared_history,effective_load,ct.byref(a) if a is not None else None)
        code = self.lib.rf2_bristle_dispatch(*args,None,ct.byref(r))
        # A transition requests an upstream load update. First call writes no
        # output on failure. Retry with the caller's pure transition provider;
        # C still validates all data and reports any other invalid input.
        if code == -1 and state.code in (1,2) and effective_load > 0:
            update = transition_provider(from_state=state.code,to_state=3-state.code,
                current_history=prepared_history,stored_history=state.micro_history_float32,
                normal_load=common['normal_load'])
            u = Update(update.target,update.halfway_history,update.updated_history,update.stored_history_float32,update.effective_load)
            code = self.lib.rf2_bristle_dispatch(*args,ct.byref(u),ct.byref(r))
        if code:
            raise ValueError(f'C bristle dispatcher rejected input/result: {code}')
        branch = BRANCHES[r.branch]
        self.branches[branch] += 1
        return BristleDispatch(BristleState(r.state.code,tuple(r.state.anchor),tuple(r.state.history_velocity),r.state.micro_history),
            branch,tuple(r.world_force),tuple(r.world_torque),r.damping_power,r.sliding_power,r.effective_load,r.history,())

    @contextmanager
    def installed(self):
        old = runtime_first_bristle.dispatch_bristle
        old_transition = runtime_first_bristle.transition_load
        runtime_first_bristle.dispatch_bristle = self.dispatch
        runtime_first_bristle.transition_load = self.transition
        try:
            yield self
        finally:
            runtime_first_bristle.dispatch_bristle = old
            runtime_first_bristle.transition_load = old_transition
