"""One-time owned binding of an already admitted R1 scene's force constants.

This does not choose lookup policy, load a native packet, or initialize a tyre.
The caller supplies the scene after its explicit original/calculated lookup
handoff and the matching initial header (including V4 degradation controls).
All arrays are inline; C create copies them and rebinds material patch pointers.
"""
from __future__ import annotations

import ctypes as ct
import math
import struct

from rf2_runtime_contact_snapshot import read_runtime_thermal_inputs
from tyres.reconstruction.runtime_contact_geometry import geometry_sample_pairs
from tyres.reconstruction.runtime_logspeed import PreparedLogSpeedTable
from tyres.reconstruction.runtime_r1_static_descriptors import CONSUMED_FLOAT_OFFSETS, SURFACE_OFFSET
from tyres.reconstruction.runtime_source_friction import source_adhesion_material


THERMAL_OFFSETS = ('110', '118', '178', '1a0', '1a8', '1b0', '158', '150',
                   '50', '80', '88', '90', '180', '188', '190', '198', '68', '70', '100')
FRICTION_OFFSETS = (0x730, 0x7d8, 0x7f8, 0x818, 0x820, 0x828, 0x830, 0x880,
                    0x888, 0x890, 0x8e0, 0x8e8, 0x8f0, 0x940, 0x948, 0x950)


class ForceShared(ct.Structure):
    _fields_ = [('curves', (ct.c_double * 9) * 4), ('wlf', ct.c_double * 4),
                ('rates', ct.c_double * 2), ('pressure', ct.c_double * 3),
                ('pressure_coefficients', ct.c_float * 28), ('log_table', ct.c_float * 64),
                ('degradation', ct.c_double * 32), ('surfaces', (ct.c_double * 3) * 7),
                ('friction', ct.c_double * 16), ('thermal', ct.c_double * 3),
                ('abrasion_origin', ct.c_double), ('abrasion_scale', ct.c_double),
                ('abrasion', ct.c_double * 32), ('wear_grip', ct.c_double * 32)]


class ForceMaterial(ct.Structure):
    _fields_ = [('spring_affine', (ct.c_double * 4) * 4),
                ('spring_denominators', ct.c_double * 5), ('adhesion', ct.c_double * 4),
                ('inverse_area', ct.c_double), ('normal_damper', ct.c_double),
                ('thermal', ct.c_double * len(THERMAL_OFFSETS)),
                ('patch_table', ct.POINTER(ct.c_float))]


class ForceCachePrimitive(ct.Structure):
    _fields_ = [('address', ct.c_uint64), ('flags', ct.c_uint32), ('material_id', ct.c_uint32)]


class ForceTerrainMaterial(ct.Structure):
    _fields_ = [('address', ct.c_uint64), ('fields', ct.c_float * 6), ('surface_index', ct.c_int)]


class ForcePhaseConfig(ct.Structure):
    _fields_ = [('shared', ForceShared), ('material', ForceMaterial * 7),
                ('patch_tables', (ct.c_float * 1716) * 7),
                ('original_thickness', ct.c_double * 7),
                ('geometry_pairs', ((ct.c_double * 2) * 3) * 72),
                ('dt', ct.c_double), ('runtime1260', ct.c_double),
                ('primitives', ForceCachePrimitive * 2),
                ('material_base', ct.c_uint64), ('default_rgba', ct.c_uint64),
                ('terrain', ForceTerrainMaterial * 2), ('vertex_rgba', ct.c_uint8 * 4)]


def _fill(destination, values):
    values = tuple(values)
    if len(destination) != len(values):
        raise ValueError('Force config array dimensions differ')
    for i, value in enumerate(values):
        if isinstance(destination[i], ct.Array):
            _fill(destination[i], value)
        else:
            if not math.isfinite(value):
                raise ValueError('Finite force config scalars required')
            destination[i] = value
            if not math.isfinite(destination[i]):
                raise ValueError('Force config float32 overflow')


def _address(value):
    if type(value) is not int or not 0x10000 <= value <= 0xffffffffffffffff:
        raise ValueError('Explicit uint64 source identity required')
    return value


def prepare_force_config(scene, initial_header) -> ForcePhaseConfig:
    """Bind only immutable fields; preserve source descriptor and float32 order.

    In particular, ``scene.force.patch_material_tables`` is consumed as already
    prepared. A calculated-model adapter must replace that scene's material
    allocation before this call; this function never imports a fallback table.
    """
    header = bytes(initial_header)
    if len(header) != 0x1408:
        raise ValueError('Full initialized R1 header required')
    force = scene.force
    materials = force.material_inputs
    static = tuple((label, _address(address), bytes(data))
                   for label, address, data in force.static_ranges)
    allocation, = [(address, data) for label, address, data in static if label == 'nine materials']
    if len(allocation[1]) != 9 * 0x1cf8:
        raise ValueError('Nine complete source material descriptors required')
    if struct.unpack_from('<Q', header, 0x1248)[0] != allocation[0]:
        raise ValueError('Header/material allocation identity differs')
    ranges = ((_address(force.runtime_address), header), *((address, data) for _, address, data in static))

    def read(address, size, label):
        matches = [data[address-base:address-base+size] for base, data in ranges
                   if 0 <= address-base <= len(data)-size]
        if len(matches) != 1:
            raise ValueError('Unique immutable field range required: ' + label)
        return matches[0]

    def doubles(offset, count=1):
        return struct.unpack_from(f'<{count}d', header, offset)

    thermal = read_runtime_thermal_inputs(read, force.runtime_address)
    friction = materials['friction_source']
    config = ForcePhaseConfig()
    shared = config.shared
    _fill(shared.curves, (friction['curve_blocks'][key] for key in ('838', '898', '8f8', '958')))
    _fill(shared.wlf, (friction['log_speed_kwargs'][key] for key in
        ('temperature_mix', 'reference_temperature', 'shift_numerator', 'shift_denominator')))
    _fill(shared.rates, (materials['areas']['source_constants']['rates'][key] for key in ('748', '750')))
    _fill(shared.pressure, (materials['pressure']['runtime_' + key] for key in ('7c8', '7cc', '7d0')))
    _fill(shared.pressure_coefficients, (value for row in materials['pressure']['coefficients'] for value in row))
    _fill(shared.log_table, PreparedLogSpeedTable(scene.log_speed_table))
    _fill(shared.degradation, doubles(0xb68, 32))
    _fill(shared.surfaces, (doubles(0x9a0 + i * 24, 3) for i in range(7)))
    _fill(shared.friction, (doubles(offset)[0] for offset in FRICTION_OFFSETS))
    thermal_runtime = {key.removeprefix('0x'): value for key, value in thermal['runtime_fields'].items()}
    thermal_runtime.update({key.removeprefix('0x'): value for key, value in materials['source_thermal']['runtime_fields'].items()})
    thermal_runtime.update({key.removeprefix('0x'): value for key, value in materials['source_wear']['runtime_fields'].items()})
    _fill(shared.thermal, (thermal_runtime[key] for key in ('7e0', '7e8', '7f0')))
    shared.abrasion_origin = thermal_runtime['a48']
    shared.abrasion_scale = thermal_runtime['a50']
    _fill(shared.abrasion, materials['source_wear']['abrasion_table'])
    _fill(shared.wear_grip, materials['source_wear']['wear_grip_table'])
    tables = force.patch_material_tables
    if tables.material_base != allocation[0]:
        raise ValueError('Prepared Patch table allocation differs')
    _fill(config.patch_tables, tables.rows)
    for m in range(7):
        descriptor = materials['areas']['descriptors'][m]
        spring = descriptor['spring_constants']
        material = config.material[m]
        _fill(material.spring_affine, (spring['affine_' + key] for key in ('f90', 'fb0', 'fe0', '1000')))
        _fill(material.spring_denominators, (spring[key] for key in
            ('runtime_fd0', 'runtime_fd8', 'material_1d8', 'material_1e0', 'material_1e8')))
        adhesion = source_adhesion_material(friction, material_area=descriptor['trace']['area'],
            static_diffusive_adhesion=friction['source']['StaticDiffusiveAdhesion'],
            sliding_diffusive_adhesion=friction['source']['SlidingDiffusiveAdhesion'])['fields']
        _fill(material.adhesion, (adhesion[key] for key in ('1b8', '1c0', '1c8', '1d0')))
        material.inverse_area = 1. / descriptor['trace']['area']
        material.normal_damper = materials['normal_source']['materials'][m]['material_220']
        fields = {key.removeprefix('0x'): value for key, value in thermal['materials'][m].items()}
        fields.update({key.removeprefix('0x'): value for key, value in
                       materials['source_thermal']['materials'][m+1]['fields'].items()})
        _fill(material.thermal, (fields[key] for key in THERMAL_OFFSETS))
        # Geometry reads the original descriptor, before the thermal overlay.
        config.original_thickness[m] = struct.unpack_from('<d', allocation[1], (m+1)*0x1cf8+0x68)[0]
        assert not material.patch_table
    _fill(config.geometry_pairs, (geometry_sample_pairs(cell) for cell in range(72)))
    config.dt = force.dt
    config.runtime1260 = materials['normal_source']['runtime_1260']
    if len(force.primitives) != 2:
        raise ValueError('Exactly two declared R1 terrain primitives required')
    for target, (address, value) in zip(config.primitives, force.primitives.items(), strict=True):
        target.address = _address(address)
        if any(type(value[key]) is not int or not 0 <= value[key] <= 0xffffffff for key in ('flags', 'material_id')):
            raise ValueError('Uint32 primitive flags/material required')
        target.flags, target.material_id = value['flags'], value['material_id']
    config.material_base = _address(force.material_base)
    config.default_rgba = _address(force.default_rgba_address)
    terrain = [(address, data) for label, address, data in static if label == 'named terrain descriptor extent']
    if len(terrain) != 2:
        raise ValueError('Exactly two terrain descriptors required')
    for target, (address, data) in zip(config.terrain, terrain, strict=True):
        target.address = address
        _fill(target.fields, (struct.unpack_from('<f', data, offset)[0] for offset in CONSUMED_FLOAT_OFFSETS))
        target.surface_index = struct.unpack_from('<i', data, SURFACE_OFFSET)[0]
        if not 0 <= target.surface_index < 7:
            raise ValueError('Terrain surface outside seven rows')
    _fill(config.vertex_rgba, read(config.default_rgba, 4, 'default RGBA'))
    if not all(math.isfinite(value) for value in (config.dt, config.runtime1260,
            shared.abrasion_origin, shared.abrasion_scale, *config.original_thickness,
            *(x for row in config.material for x in (row.inverse_area, row.normal_damper)))) or config.dt <= 0:
        raise ValueError('Invalid immutable force constants')
    return config
