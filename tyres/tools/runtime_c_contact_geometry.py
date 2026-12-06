"""Opt-in prepared contact geometry and normal-load C calls.

No existing backend is changed by importing this module. The installation
context redirects the established caller aliases only while explicitly active.
Patch lookup, collision detection, material preparation and thermal remain
outside these kernels. Geometry-cell trigonometric preparation remains the
existing Python helper; production runtime supplies prepared pairs.
"""
from __future__ import annotations
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
from pathlib import Path

from tyres.reconstruction.runtime_contact_geometry import ContactGeometry, geometry_sample_pairs

D = ct.c_double
V3 = D*3
M3 = V3*3
Pairs = (D*2)*3

class GeometryInput(ct.Structure):
    _fields_ = [(name,V3) for name in ('axis_a','axis_b','axis_c','ring_center','normal')] + [
        ('plane_constant',D),('geometry_pairs',Pairs),('profile',D*4),
        ('material_thickness',D),('remaining_thickness',D)]

class GeometryResult(ct.Structure):
    _fields_ = [('profile',ct.c_float*4)] + [(name,D) for name in ('wear_depth','lateral','radial')] + [
        ('directions',M3),('offsets',M3),('depths',V3),('projected_points',M3),('positive_depth_count',ct.c_int)
    ] + [(name,V3) for name in ('tangent0','normal','tangent1')] + [('tangent_norm',D)]

class NormalInput(ct.Structure):
    _fields_ = [(name,V3) for name in ('projected_point','ring_center','angular_velocity','linear_velocity','tangent0','normal','tangent1')] + [
        (name,D) for name in ('patch_half_load','runtime_1260','material_220')] + [('state_code',ct.c_int)]

class NormalResult(ct.Structure):
    _fields_ = [('projected_offset',V3),('world_velocity',V3)] + [(name,D) for name in (
        'velocity0','normal_velocity','velocity1','clamped_normal_velocity','damping_force',
        'normal_load','diagnostic_12d8','diagnostic_12e0')] + [('enter_dispatch',ct.c_int)]

def _vector(value, length):
    value = tuple(value)
    if len(value)!=length:
        raise ValueError(f'Expected {length} components')
    return (D*length)(*value)

def _matrix(value):
    return tuple(tuple(row) for row in value)

class CContactGeometry:
    def __init__(self, dll):
        self.path = Path(dll).resolve(strict=True)
        manifest = json.loads(self.path.with_name('manifest.json').read_text())
        self.sha256 = hashlib.sha256(self.path.read_bytes()).hexdigest()
        if manifest['artifacts'].get(self.path.name)!=self.sha256:
            raise ValueError('Contact geometry DLL differs from its manifest')
        native = Path(__file__).parent/'native'
        for name in ('rf2_runtime_contact_geometry.c','rf2_runtime_contact_geometry.h','rf2_runtime_core.h'):
            if manifest['sources'].get(name)!=hashlib.sha256((native/name).read_bytes()).hexdigest():
                raise ValueError('Contact geometry build is stale: '+name)
        self.lib = ct.CDLL(str(self.path))
        self.lib.rf2_rt_contact_geometry.argtypes = [ct.POINTER(GeometryInput),ct.POINTER(GeometryResult)]
        self.lib.rf2_rt_contact_geometry.restype = ct.c_int
        self.lib.rf2_rt_normal_contact_load.argtypes = [ct.POINTER(NormalInput),ct.POINTER(NormalResult)]
        self.lib.rf2_rt_normal_contact_load.restype = ct.c_int
        self.calls = dict(geometry=0,normal_load=0)
        self.geometry_cells = tuple(Pairs(*(_vector(pair,2) for pair in geometry_sample_pairs(cell)))
                                    for cell in range(72))

    def geometry(self, *, axis_a, axis_b, axis_c, ring_center, normal, plane_constant,
                 geometry_pairs=None, geometry_cell=None, profile_float4,
                 material_thickness_68, remaining_thickness_30):
        if (geometry_pairs is None)==(geometry_cell is None):
            raise ValueError('Supply prepared geometry pairs or one geometry cell')
        if geometry_cell is not None:
            if type(geometry_cell) is not int or not 0 <= geometry_cell < len(self.geometry_cells):
                raise ValueError('Expected native geometry cell 0..71')
            pairs = self.geometry_cells[geometry_cell]
        else:
            geometry_pairs = tuple(geometry_pairs)
            if len(geometry_pairs)!=3:
                raise ValueError('Exactly three geometry pairs required')
            pairs = Pairs(*(_vector(pair,2) for pair in geometry_pairs))
        source = GeometryInput(*(_vector(v,3) for v in (axis_a,axis_b,axis_c,ring_center,normal)),
            plane_constant,pairs,_vector(profile_float4,4),
            material_thickness_68,remaining_thickness_30)
        result = GeometryResult()
        code = self.lib.rf2_rt_contact_geometry(ct.byref(source),ct.byref(result))
        if code:
            raise ValueError(f'C contact geometry rejected input/result: {code}')
        self.calls['geometry'] += 1
        return ContactGeometry(tuple(result.profile),result.wear_depth,result.lateral,result.radial,
            _matrix(result.directions),_matrix(result.offsets),tuple(result.depths),_matrix(result.projected_points),
            result.positive_depth_count,tuple(result.tangent0),tuple(result.normal),tuple(result.tangent1),
            result.tangent_norm)

    def normal_load(self, *, projected_point, ring_center, angular_velocity, linear_velocity,
                    tangent0, normal, tangent1, patch_half_load, runtime_1260, material_220, state_code):
        if state_code not in (0,1,2):
            raise ValueError('Unsupported normal contact state')
        source = NormalInput(*(_vector(v,3) for v in (projected_point,ring_center,angular_velocity,
            linear_velocity,tangent0,normal,tangent1)),patch_half_load,runtime_1260,material_220,state_code)
        result = NormalResult()
        code = self.lib.rf2_rt_normal_contact_load(ct.byref(source),ct.byref(result))
        if code:
            raise ValueError(f'C normal contact load rejected input/result: {code}')
        self.calls['normal_load'] += 1
        return dict(projected_offset=tuple(result.projected_offset),world_velocity=tuple(result.world_velocity),
            velocity0=result.velocity0,normal_velocity=result.normal_velocity,velocity1=result.velocity1,
            clamped_normal_velocity=result.clamped_normal_velocity,damping_force=result.damping_force,
            normal_load=result.normal_load,diagnostic_12d8=result.diagnostic_12d8,diagnostic_12e0=result.diagnostic_12e0,
            enter_dispatch=bool(result.enter_dispatch))

    @contextmanager
    def installed(self):
        # Aliases were imported by the callers; change those explicit sites,
        # not unrelated module globals. One isolated process per runtime run.
        from tyres.reconstruction import runtime_first_bristle, runtime_two_bristles
        from tyres.reconstruction import runtime_prepared_contact, runtime_lazy_friction_cache
        sites = [(module,'prepare_contact_geometry',self.geometry) for module in
            (runtime_first_bristle,runtime_two_bristles,runtime_prepared_contact,runtime_lazy_friction_cache)]
        sites.append((runtime_first_bristle,'normal_contact_load',self.normal_load))
        saved = [(module,name,getattr(module,name)) for module,name,_ in sites]
        for module,name,replacement in sites:
            setattr(module,name,replacement)
        try:
            yield self
        finally:
            for module,name,original in reversed(saved):
                setattr(module,name,original)
