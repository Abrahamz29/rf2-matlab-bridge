"""Bounded named-field reader for the source/profile-gated tTool capture.

Uses the caller's existing read budget and process handle. Never writes memory.
"""
import math
import struct


def read_runtime_friction_cache(read,runtime,contacts):
    """Opt-in named cache/terrain fields;512 is an offline allocation ceiling."""
    def scalar(address,fmt,label):return struct.unpack(fmt,read(address,struct.calcsize(fmt),label))
    capacity,count=scalar(runtime+0xdd0,'<2H','terrain cache capacity/count')
    allocation,cache=scalar(runtime+0xdd8,'<2Q','terrain cache allocation/records')
    if not 0<capacity<=512 or count>capacity:raise ValueError('Terrain cache outside offline capacity ceiling512')
    if allocation<0x10000 or allocation%2 or cache!=allocation+capacity*2:
        raise ValueError('Terrain cache allocation layout mismatch')
    permutation=scalar(allocation,'<'+str(capacity)+'H','terrain cache permutation')
    if set(permutation)!=set(range(capacity)):raise ValueError('Invalid terrain cache permutation')
    active=permutation[:count];records={};floats=[]
    for index in active:
        data=read(cache+index*0x60,0x60,'bounded terrain cache record')
        primitive,terrain=struct.unpack_from('<2Q',data)
        vertices=struct.unpack_from('<3Q',data,0x18)
        if any(p<0x10000 for p in (primitive,terrain,*vertices)):raise ValueError('Invalid terrain/vertex pointer')
        terrain_fields={hex(offset):scalar(terrain+offset,'<f','terrain friction scalar')[0] for offset in (0x10,0x14,0x18,0x1c,0x20,0x28)}
        surface=scalar(terrain+0x58,'<i','terrain surface index')[0]
        if not 0<=surface<7:raise ValueError('Terrain surface index outside seven proven rows')
        coefficients=struct.unpack_from('<6d',data,0x30)
        rgba=tuple(tuple(read(p,4,'terrain vertex RGBA')) for p in vertices)
        records[index]=dict(cache_index=index,primitive_pointer=hex(primitive),terrain_pointer=hex(terrain),
            vertex_pointers=tuple(map(hex,vertices)),vertex_rgba=rgba,origin_xz=coefficients[:2],
            barycentric_coefficients=coefficients[2:],terrain_fields=terrain_fields,surface_index_58=surface)
        floats.extend((*coefficients,*terrain_fields.values()))
    associations=[]
    for contact in contacts:
        index=contact['cache_index_62']
        if index>=capacity:raise ValueError('Contact cache index outside allocated capacity')
        matches=[i for i in active if records[i]['primitive_pointer']==contact['primitive_pointer']]
        if len(matches)>1:raise ValueError('Ambiguous duplicate primitive in active terrain cache')
        if index in matches:resolved=index;status='stored_index_matches'
        elif matches:resolved=matches[0];status='native_active_search_retarget'
        else:resolved=None;status='unresolved_native_cache_initialization_required'
        associations.append(dict(pool_index=contact['pool_index'],active_index=contact['active_index'],
            stored_cache_index=index,resolved_cache_index=resolved,primitive_pointer=contact['primitive_pointer'],status=status))
        floats.extend((contact['temperature_20'],contact['degradation_coordinate_f0'],contact['wear_grip_f8'],
                       contact['log_coordinate_100'],*contact['micro_history_b8']))
        floats.extend(v for pair in contact['history_velocity'] for v in pair)
    offsets=(0x730,0x748,0x750,0x7d8,0x7f8,0x818,0x820,0x828,0x830,0x880,0x888,0x890,0x8e0,0x8e8,0x8f0,0x940,0x948,0x950)
    runtime_fields={hex(offset):scalar(runtime+offset,'<d','terrain mixing runtime coefficient')[0] for offset in offsets}
    degradation=scalar(runtime+0xb68,'<32d','degradation interpolation table')
    surfaces=scalar(runtime+0x9a0,'<21d','seven surface coefficient triples')
    floats.extend((*runtime_fields.values(),*degradation,*surfaces))
    if not all(map(math.isfinite,floats)):raise ValueError('Nonfinite friction cache field')
    if scalar(runtime+0xdd0,'<2H','terrain cache count revalidation')!=(capacity,count) or scalar(runtime+0xdd8,'<2Q','terrain cache pointer revalidation')!=(allocation,cache):
        raise RuntimeError('Terrain cache allocation changed during capture')
    if scalar(allocation,'<'+str(capacity)+'H','terrain permutation revalidation')!=permutation:
        raise RuntimeError('Terrain cache permutation changed during capture')
    return dict(capacity=capacity,active_count=count,active_indices=active,records=records,contact_associations=associations,runtime_fields=runtime_fields,
                degradation_table=degradation,surface_triples=tuple(surfaces[i:i+3] for i in range(0,21,3)),
                limitations=['512-capacity ceiling is offline admission, not a native maximum',
                             'contact surface_index legacy field means cache_index_62; actual surface selector is terrain+58',
                             'Unresolved primitive associations have no selected terrain; native cache initialization is not emulated',
                             'Named read-only fields; no atomic snapshot guarantee'])


def read_runtime_patch_tables(read, runtime):
    """Explicit opt-in 48,048-byte table read plus named patch controls.

    Caller retains the existing process/source/idle gate and read budget.
    No transient normalLoad value is claimed to be stored in these fields.
    """
    materials=struct.unpack('<Q',read(runtime+0x1248,8,'patch material pointer'))[0]
    if materials<0x10000 or materials%8:raise ValueError('Invalid patch material array pointer')
    offsets=tuple(range(0x11b8,0x1240,8))+(0x12e8,0x12f0)
    fields={hex(offset):struct.unpack('<d',read(runtime+offset,8,'patch runtime control'))[0] for offset in offsets}
    diagnostics={hex(offset):struct.unpack('<d',read(runtime+offset,8,'normal load diagnostic sum'))[0] for offset in (0x12d8,0x12e0)}
    tables=tuple(struct.unpack('<1716f',read(materials+(i+1)*0x1cf8+0x228,6864,'bounded material patch table')) for i in range(7))
    if not all(math.isfinite(v) for v in (*fields.values(),*diagnostics.values(),*(x for row in tables for x in row))):
        raise ValueError('Nonfinite patch table/control field')
    if struct.unpack('<Q',read(runtime+0x1248,8,'patch material pointer revalidation'))[0]!=materials:
        raise RuntimeError('Patch material allocation changed during capture')
    return dict(runtime_fields=fields,diagnostics=diagnostics,material_tables=tables,
                table_layout='7 materials x12depth x13angle x11conditions float32',
                limitation='Not atomic; normalLoad is computed, not a captured persistent field')


def read_runtime_contacts(read, runtime, *, include_patch_tables=False, include_friction_cache=False):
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
        curves={hex(offset):values(offset,'<9d','source friction curve block') for offset in (0x838,0x898,0x8f8,0x958)},
        pressure_coefficients=tuple(values(0x758+16*i,'<4f','source pressure cubic block') for i in range(7)),
        pressure_runtime={hex(offset):values(offset,'<f','source pressure runtime scalar')[0] for offset in (0x7c8,0x7cc,0x7d0)})
    normal_load_inputs=dict(linear_velocity=values(0xe38,'<3d','ring linear velocity'),
                           runtime_1260=values(0x1260,'<d','normal hysteretic damping')[0],
                           angular_momentum=values(0xf20,'<3d','ring angular momentum'),
                           cached_inertia=values(0xf70,'<3d','cached sector inertia'))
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
        material_coefficients[-1]['0x220']=struct.unpack('<d',read(materials+(m+1)*0x1cf8+0x220,8,'material normal damping'))[0]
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
            surface_index=surface,cache_index_62=surface,geometry_cell=cell,material_index=material,packed_states=states,
            remaining_thickness_30=thickness,material_thickness_68=original,
            candidate_depth_c0=struct.unpack_from('<d',data,0xc0)[0],
            normal=struct.unpack_from('<3d',data,0xc8),plane_constant=struct.unpack_from('<d',data,0xe0)[0],
            anchors=tuple(struct.unpack_from('<3d',data,0x68+j*0x18) for j in range(2))))
        if include_friction_cache:
            contacts[-1].update(primitive_pointer=hex(struct.unpack_from('<Q',data,0xe8)[0]),
                temperature_20=struct.unpack_from('<d',data,0x20)[0],
                degradation_coordinate_f0=struct.unpack_from('<d',data,0xf0)[0],
                wear_grip_f8=struct.unpack_from('<d',data,0xf8)[0],
                micro_history_b8=struct.unpack_from('<2f',data,0xb8),
                history_velocity=tuple((struct.unpack_from('<d',data,0x98+j*8)[0],
                                        struct.unpack_from('<d',data,0xa8+j*8)[0]) for j in range(2)),
                log_coordinate_100=struct.unpack_from('<d',data,0x100)[0])
    if (values(0x700,'<I','pool count revalidation')[0],values(0x708,'<Q','pool pointer revalidation')[0],
        values(0xd68,'<I','active count revalidation')[0],values(0xd70,'<Q','active vector revalidation')[0]) != (pool_count,pool,count,vector):
        raise RuntimeError('Runtime contact allocation changed during capture')
    if count and read(vector,8*count,'active pointer revalidation') != struct.pack('<'+'Q'*count,*pointers):
        raise RuntimeError('Active contact ordering changed during capture')
    floats = list(record)+list(matrix)+list(center)
    floats.extend(friction_inputs['wlf'].values())
    floats.extend(friction_inputs['pressure_runtime'].values())
    floats.extend(x for row in friction_inputs['pressure_coefficients'] for x in row)
    floats.extend((*normal_load_inputs['linear_velocity'],normal_load_inputs['runtime_1260'],
                   *normal_load_inputs['angular_momentum'],*normal_load_inputs['cached_inertia']))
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
    result=dict(runtime=hex(runtime),pool_count=pool_count,active_count=count,runtime52=record,
                axis_a=matrix[0::3],axis_b=matrix[1::3],axis_c=matrix[2::3],ring_center=center,contacts=contacts,
                spring_inputs=spring_inputs,friction_inputs=friction_inputs,normal_load_inputs=normal_load_inputs,
                material_coefficients=material_coefficients,material_geometry=material_geometry,
                limitations=['Named idle fields only; not an atomic snapshot',
                    'Projected points are native stack temporaries and are not captured',
                    'Stored anchors are not independent projected-point validation'])
    if include_patch_tables:result['patch_lookup']=read_runtime_patch_tables(read,runtime)
    if include_friction_cache:result['friction_cache']=read_runtime_friction_cache(read,runtime,contacts)
    return result
