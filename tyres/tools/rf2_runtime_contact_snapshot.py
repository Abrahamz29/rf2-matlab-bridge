"""Bounded named-field reader for the source/profile-gated tTool capture.

Uses the caller's existing read budget and process handle. Never writes memory.
"""
import math
import struct


def read_runtime_contacts(read, runtime):
    def values(offset, fmt, label):
        return struct.unpack(fmt, read(runtime+offset, struct.calcsize(fmt), label))
    pool_count = values(0x700,'<I','runtime contact pool count')[0]
    pool = values(0x708,'<Q','runtime contact pool pointer')[0]
    count = values(0xd68,'<I','runtime active contact count')[0]
    vector = values(0xd70,'<Q','runtime active contact pointers')[0]
    if pool_count != 504 or count > pool_count:
        raise ValueError('Runtime contact allocation differs from proven72x7 layout')
    if pool < 0x10000 or pool % 8:
        raise ValueError('Invalid runtime contact pool pointer')
    pointers = struct.unpack('<'+'Q'*count,read(vector,8*count,'active contact pointer array')) if count else ()
    if len(set(pointers)) != count:
        raise ValueError('Duplicate active contact pointer')
    if any(p < pool or p >= pool+504*0x108 or (p-pool)%0x108 for p in pointers):
        raise ValueError('Active contact pointer outside proven pool')
    record = values(0x1020,'<52f','interpolated52 runtime values')
    matrix = values(0xea0,'<9d','ring orientation matrix')
    center = values(0xe50,'<3d','ring center')
    materials = values(0x1248,'<Q','prepared material array')[0]
    friction_inputs = dict(
        wlf={hex(offset):values(offset,'<d','source WLF runtime field')[0] for offset in (0x7d8,0x800,0x808,0x810)},
        curves={hex(offset):values(offset,'<9d','source friction curve block') for offset in (0x838,0x898,0x8f8,0x958)})
    spring_inputs = dict(previous_or_next_f88=values(0xf88,'<I','contact counter f88')[0],
        affine={hex(offset):values(offset,'<4d','spring affine coefficients') for offset in (0xf90,0xfb0,0xfe0,0x1000)},
        damping=values(0xfd0,'<2d','global damping coefficients'),
        absolute_pressure=values(0x12c8,'<d','runtime gas pressure')[0],
        stored_carcass_temperature=values(0x12d0,'<d','runtime mean carcass temperature')[0],
        angular_velocity=values(0xef0,'<3d','ring angular velocity'),
        temperature_scale=values(0x3f0,'<d','carcass temperature average scale')[0],
        segment_temperatures=tuple(values(offset,'<d','carcass segment temperature')[0]
                                  for offset in (0x450,0x4b0,0x510,0x570,0x5d0,0x630,0x690,0x6f0)))
    material_coefficients=[]; material_geometry=[]
    for m in range(7):
        coefficients=struct.unpack('<9d',read(materials+(m+1)*0x1cf8+0x1d8,72,'material spring input and output coefficients'))
        material_coefficients.append({hex(0x1d8+8*j):v for j,v in enumerate(coefficients)})
        adhesion=struct.unpack('<4d',read(materials+(m+1)*0x1cf8+0x1b8,32,'material source adhesion coefficients'))
        material_coefficients[-1].update({hex(0x1b8+8*j):v for j,v in enumerate(adhesion)})
        material_geometry.append({hex(offset):struct.unpack('<d',read(materials+(m+1)*0x1cf8+offset,8,'material source geometry'))[0]
                                  for offset in (0x20,0x48,0x50)})
    contacts = []
    for index, pointer in enumerate(pointers):
        data = read(pointer,0x108,'active contact record')
        signed_index,surface,cell,material,states = struct.unpack_from('<hHHBB',data,0x60)
        if signed_index != index or cell >= 72 or material >= 7:
            raise ValueError('Active contact index/cell/material mismatch')
        thickness = struct.unpack_from('<d',data,0x30)[0]
        original = struct.unpack('<d',read(materials+(material+1)*0x1cf8+0x68,8,'material original thickness'))[0]
        contacts.append(dict(pool_index=(pointer-pool)//0x108,active_index=signed_index,
            surface_index=surface,geometry_cell=cell,material_index=material,packed_states=states,
            remaining_thickness_30=thickness,material_thickness_68=original,
            candidate_depth_c0=struct.unpack_from('<d',data,0xc0)[0],
            normal=struct.unpack_from('<3d',data,0xc8),plane_constant=struct.unpack_from('<d',data,0xe0)[0],
            anchors=tuple(struct.unpack_from('<3d',data,0x68+j*0x18) for j in range(2))))
    if (values(0x700,'<I','pool count revalidation')[0],values(0x708,'<Q','pool pointer revalidation')[0],
        values(0xd68,'<I','active count revalidation')[0],values(0xd70,'<Q','active vector revalidation')[0]) != (pool_count,pool,count,vector):
        raise RuntimeError('Runtime contact allocation changed during capture')
    if count and read(vector,8*count,'active pointer revalidation') != struct.pack('<'+'Q'*count,*pointers):
        raise RuntimeError('Active contact ordering changed during capture')
    floats = list(record)+list(matrix)+list(center)
    floats.extend(friction_inputs['wlf'].values())
    floats.extend(v for row in friction_inputs['curves'].values() for v in row)
    floats.extend(v for row in spring_inputs['affine'].values() for v in row)
    floats.extend((*spring_inputs['damping'],spring_inputs['absolute_pressure'],spring_inputs['stored_carcass_temperature'],
                   *spring_inputs['angular_velocity'],spring_inputs['temperature_scale'],*spring_inputs['segment_temperatures']))
    floats.extend(v for row in material_coefficients for v in row.values())
    floats.extend(v for row in material_geometry for v in row.values())
    for contact in contacts:
        floats.extend((contact['remaining_thickness_30'],contact['material_thickness_68'],
                       contact['candidate_depth_c0'],contact['plane_constant'],*contact['normal']))
        floats.extend(x for anchor in contact['anchors'] for x in anchor)
    if not all(map(math.isfinite,floats)):
        raise ValueError('Nonfinite runtime geometry field')
    return dict(runtime=hex(runtime),pool_count=pool_count,active_count=count,runtime52=record,
                axis_a=matrix[0::3],axis_b=matrix[1::3],axis_c=matrix[2::3],ring_center=center,contacts=contacts,
                spring_inputs=spring_inputs,friction_inputs=friction_inputs,material_coefficients=material_coefficients,material_geometry=material_geometry,
                limitations=['Named idle fields only; not an atomic snapshot',
                    'Projected points are native stack temporaries and are not captured',
                    'Stored anchors are not independent projected-point validation'])
