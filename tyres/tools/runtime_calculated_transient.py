"""Experimental finite calculated-tyre transient constructor.

Consumes candidate source/payload directly. No pinned initializer, reference
model substitution, hash bypass, native capture, or generic native-parity claim.
Uses the existing bounded 72x7 engine and source-derived shared primitives.
"""
from __future__ import annotations

from dataclasses import dataclass, replace, asdict
from functools import cached_property
import hashlib
import math
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools'),str(ROOT/'tyres/reconstruction')]
from runtime_calculated_model import PreparedCalculatedModel, prepare_calculated_model, _field
from runtime_r1_engine import Scene, State, advance, _pack_ring, SSE
from runtime_r1_engine_v3 import ADDR, _source_material_thermal
from runtime_r1_engine_v4 import _history_table
from runtime_r1_force_kernel import StaticForceScene
from replay_r1_initial_contact_pool import build as initial_pool, build_sides, initial_cache
from verify_runtime_angle_table import TWO_PI_VA, INV_72_VA, pe_double
from capture_initial_segment_bvh import ANALYSIS_SHA
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_initial_segments import initial_angle_pairs
from tyres.reconstruction.runtime_r1_initial_control_layout import neutral_header, initial_sector_weighted_temperature
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_static_descriptors import FlatGroundDescriptor, consumed_terrain_bytes, default_rgba_from_runtime_initializer
from tyres.reconstruction.runtime_r1_source_scene import initial_contact_tree
from tyres.reconstruction.runtime_r1_prescribed_motion import apply_prescribed_initial_controls, prescribed_hub_motion
from tyres.reconstruction.runtime_ring_initial_state import initial_ring_state
from tyres.reconstruction.runtime_ring_coupling import CoupledBody
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor
from tyres.reconstruction.runtime_force_phase import prepare_force_material_inputs
from tyres.reconstruction.runtime_logspeed import load_native_table
from tyres.reconstruction.lookup_runtime import evaluate_cubic
from tyres.reconstruction.gas_state import initialize_gas


@dataclass(frozen=True)
class InitializationPolicy:
    """Explicit caller inputs; structural extrapolation is always rejected.

    Cp tuple is (lower_scale,lower_min,upper_scale,upper_max), exactly binary32.
    Patch bounds None means source (-E,E+1); an explicit tuple is experimental.
    R1 parity checks declare (0,2) to reproduce that engine's known sparse
    lower-bound behavior, without relabelling it as the native source default.
    """
    cp_boundary_policy: tuple
    initializer_wear_scale: float
    rotation_counter: int
    patch_fraction_bounds: tuple | None = None

    def __post_init__(self):
        cp=tuple(self.cp_boundary_policy)
        if len(cp)!=4 or not all(math.isfinite(x) for x in cp):
            raise ValueError('Four finite explicit Cp boundary controls required')
        if any(struct.unpack('<f',struct.pack('<f',x))[0]!=x for x in cp):
            raise ValueError('Cp boundary controls must be exactly binary32')
        if cp[0]<0 or cp[1]>0 or cp[2]<0 or cp[3]<1:
            raise ValueError('Nonnegative Cp scales and valid lower/upper limits required')
        if not math.isfinite(self.initializer_wear_scale) or self.initializer_wear_scale<0:
            raise ValueError('Nonnegative finite explicit wear scale required')
        if type(self.rotation_counter) is not int or not 0<=self.rotation_counter<=0xffffffff:
            raise ValueError('Explicit uint32 rotation repair phase required')
        if self.patch_fraction_bounds is not None:
            bounds=tuple(self.patch_fraction_bounds)
            if len(bounds)!=2 or not all(math.isfinite(x) for x in bounds) or bounds[0]>0 or bounds[1]<1:
                raise ValueError('Finite explicit patch lower<=0, upper>=1 required')


@dataclass(frozen=True)
class CalculatedForceScene(StaticForceScene):
    initializer_wear_scale: float

    @cached_property
    def material_inputs(self):
        return prepare_force_material_inputs(self.model,initializer_wear_scale=self.initializer_wear_scale)


@dataclass(frozen=True)
class PositiveGasCp(PreparedGasCp):
    def evaluate(self,temperature):
        value=super().evaluate(temperature)
        if not math.isfinite(value) or value<=0:
            raise ValueError('Cp query left the positive finite prototype domain')
        return value


def from_calculated_tgm(tgm, *, scenario, policy, ground=FlatGroundDescriptor(), controller_hz=2400,
                        lookup_factory=None):
    """Return (scene,state,report) for the explicitly bounded prototype.

    Accept an admitted prepared model from the current test series to reuse
    its immutable lookup and material bank. Each case creates fresh dynamics.
    Scenario reuses existing bounded prescribed-motion fields. Its two legacy
    thermal radius/history scalar defaults are replaced by candidate source
    values, and its Cp tuple by the explicit policy. Source-model or
    arithmetic checks may reject otherwise parseable calculated TGMs.
    """
    if not isinstance(scenario,R1OperatingPoint) or not isinstance(policy,InitializationPolicy):
        raise TypeError('Bounded operating point and explicit InitializationPolicy required')
    if not isinstance(ground,FlatGroundDescriptor) or scenario.terrain.material_ids!=(0,0) or ground.surface_index!=0:
        raise ValueError('Declared dry flat terrain and surface/material-zero descriptor required')
    if any(vertex[1]!=0. for triangle in scenario.terrain.triangles for vertex in triangle):
        raise ValueError('Prototype ground must be flat at world Y=0')
    if controller_hz!=2400:
        raise ValueError('Only the reconstructed 2400 Hz thermal schedule is admitted')
    prepared=tgm if isinstance(tgm,PreparedCalculatedModel) else prepare_calculated_model(tgm)
    model=prepared.payload.model
    # Generic policy is never the hash-bound R1 extrapolation policy.
    if lookup_factory is None:
        def lookup(query):
            return prepared.lookup(*query)
    else:
        backend_lookup=lookup_factory(prepared.lookup_document)
        if not callable(backend_lookup):raise TypeError('Lookup factory must return a callable')
        axes=tuple(prepared.lookup_document['axes'][key] for key in ('GaugePressure','CarcassTemperature','RotationSquared'))
        def lookup(query):
            if len(query)!=3 or not all(math.isfinite(x) for x in query):
                raise ValueError('Three finite lookup values required')
            if any(x<axis[0] or x>axis[-1] for x,axis in zip(query,axes)):
                raise ValueError('Outside stored grid: prototype extrapolation is not admitted')
            return backend_lookup(query)
    initial=lookup((scenario.gauge_pressure_pa,scenario.gas_temperature_k,0.))
    constructor=prepared.constructor_components(initial['runtime52'],initializer_wear_scale=policy.initializer_wear_scale)
    constants=constructor['ring']; thermal_controls=constructor['controls']
    scenario=replace(scenario,thermal_reference_radius_m=thermal_controls['max_radius_with_extension_m'],
        degradation_history_rate=thermal_controls['degradation_history_rate'],cp_boundary_policy=tuple(policy.cp_boundary_policy))

    pe=(ROOT/'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe').read_bytes()
    if hashlib.sha256(pe).hexdigest()!=ANALYSIS_SHA:
        raise ValueError('Pinned implementation angle-table PE changed')
    angles=initial_angle_pairs(pe_double(pe,TWO_PI_VA),pe_double(pe,INV_72_VA))
    bristle_depth=_field(model,'Realtime','BristleLength',1)[0]
    if bristle_depth<=0:raise ValueError('Positive bristle depth required')
    tree=initial_contact_tree(initial['node7'],bristle_depth,angles)
    materials,normalizer=_source_material_thermal(model)
    static=(('nine materials',ADDR['materials'],prepared.material_allocation),
        ('named terrain descriptor extent',ADDR['terrain'],consumed_terrain_bytes(ground)),
        ('named terrain descriptor extent',ADDR['terrain']+0xf0,bytes(0x5c)),
        ('vertex RGBA',ADDR['rgba'],default_rgba_from_runtime_initializer()))
    primitives={ADDR['primitive']+i*24:dict(flags=scenario.terrain.flags[i],material_id=scenario.terrain.material_ids[i])
                for i in range(len(scenario.terrain.triangles))}
    force=CalculatedForceScene(model,ADDR['runtime'],ADDR['pool'],ADDR['active'],ADDR['cache_indices'],
        ADDR['cache_records'],static,primitives,ADDR['terrain'],ADDR['rgba'],1./controller_hz,policy.initializer_wear_scale)
    # Eagerly resolve WLF, friction/pressure, wear and thermal data. Unsupported
    # source fallback coefficients and singular prepared inputs fail here.
    material_inputs=force.material_inputs

    dry=_field(model,'Realtime','DryTerrainEffect',3,default=(0.,1.,1.))
    pointers={0x708:ADDR['pool'],0xd70:ADDR['active'],0xdd8:ADDR['cache_indices'],0xde0:ADDR['cache_records'],0x1248:ADDR['materials']}
    lanes={k:struct.pack('<Q',v) for k,v in pointers.items()}
    controls={0x9a8:dry[1],0x9b0:dry[2],**{int(k,16):prepared.patch_controls[k] for k in ('11c0','11c8','11d0')}}
    lanes.update({k:struct.pack('<d',v) for k,v in controls.items()})
    header=bytearray(neutral_header(lanes))
    struct.pack_into('<d',header,0x9a0,dry[0])
    for key,value in prepared.patch_controls.items():
        struct.pack_into('<d',header,int(key,16),value)
    bounds=policy.patch_fraction_bounds
    if bounds is not None:struct.pack_into('<2d',header,0x11b8,*bounds)
    struct.pack_into('<d',header,0x3f0,normalizer)
    sector_temperature=initial_sector_weighted_temperature([m['98'] for m in materials],scenario.gas_temperature_k)
    for sector in range(8):struct.pack_into('<d',header,0x450+sector*0x60,sector_temperature)
    struct.pack_into('<I',header,0x700,504)
    # Sparse consumed layout deliberately matches the shared engine. This is
    # not a purported complete native object image.
    for offset in (0x718,0xb58,0xb60):
        struct.pack_into('<d',header,offset,thermal_controls['runtime_fields'][offset])
    struct.pack_into('<d',header,0x818,_field(model,'Realtime','StaticRoughnessEffect',1)[0])
    history_table=_history_table(model)
    struct.pack_into('<d',header,0xb68,history_table[0])
    struct.pack_into('<H',header,0xdd0,4)
    struct.pack_into('<d',header,0x1250,_field(model,'Realtime','TireRadiationEmissivity',1)[0])
    gas_factor=source_gas_factor(model)['factor_1268']
    struct.pack_into('<d',header,0x1268,gas_factor)
    struct.pack_into('<4f',header,0x1288,*policy.cp_boundary_policy)
    header[0x13d0:0x13d3]=bytes((scenario.thermal_enabled,scenario.wear_enabled,scenario.rigid_ring_enabled))
    omega=-(scenario.longitudinal_velocity_m_s*(1.+scenario.slip_ratio))/scenario.nominal_radius_m
    sine,cosine=math.sin(0.),math.cos(0.)
    ring=initial_ring_state(mass=constants['mass'],principal_inertia=constants['principal_inertia'],
        position=(0.,scenario.nominal_radius_m-scenario.deflection_m,0.),velocity=(0.,0.,-scenario.longitudinal_velocity_m_s),
        orientation=(1.,0.,0.,0.,cosine,-sine,0.,sine,cosine),
        angular_velocity=(omega,omega*0.,omega*0.),rotation_counter=policy.rotation_counter)
    ring=apply_prescribed_initial_controls(ring,scenario)
    _pack_ring(header,ring)
    gas=initialize_gas(evaluate_cubic(initial['coefficients_float64'],0.),scenario.gauge_pressure_pa,scenario.gas_temperature_k)
    struct.pack_into('<4d',header,0x12b0,gas.volume_m3,gas.amount_mol,gas.temperature_k,gas.absolute_pressure_pa)
    cp_data=source_gas_cp_records(model)
    cp=PositiveGasCp(cp_data['axis'],cp_data['values'],tuple(policy.cp_boundary_policy))
    if cp.evaluate(scenario.gas_temperature_k)<=0:raise ValueError('Positive initial gas Cp required')
    hub=CoupledBody(ring.position,ring.velocity,ring.orientation,ring.angular_velocity,(0.,0.,0.),(0.,0.,0.))
    triangles=tuple((vertices,ADDR['primitive']+i*24) for i,vertices in enumerate(scenario.terrain.triangles))
    scene=Scene(scenario,force,load_rsqrtss(SSE),load_native_table(),lookup,triangles,tuple(tree['nodes']),
        tree['source_to_slot'],tree['slot_to_source'],angles,bristle_depth,materials,cp,gas_factor,
        tuple(constants['stiffness']),tuple(constants['damping']),constants['mass'],bytes(header),
        ADDR['candidates'],ADDR['candidates']+42*0x40,(ADDR['query'],ADDR['query']+16,ADDR['query']+16),
        (0.,0.,0.),hub,'experimental_finite_candidate_source_constructor_no_native_capture')
    # Same constructor sector history order as the validated V4 orchestration.
    struct.pack_into('<32d',header,0xb68,*history_table)
    history=min(30.999999,max(0.,scenario.gas_temperature_k-thermal_controls['degradation_activation_temperature_k'])*
        thermal_controls['degradation_history_rate']) if scenario.wear_enabled else 0.
    pool=bytearray(initial_pool(model,temperature_k=scenario.gas_temperature_k))
    for cell in range(504):struct.pack_into('<d',pool,cell*0x108+0xf0,history)
    state=State(0,bytes(header),bytes(pool),build_sides(model,temperature_k=scenario.gas_temperature_k),
        (),initial_cache(),ring,gas,0.,None,frozenset())
    report=dict(source=str(prepared.payload.source_path),source_sha256=model.sha256,
        physics_semantic_sha256=prepared.payload.semantic_sha256,policy=asdict(policy),
        lookup_domain='stored grid only; any later out-of-grid query raises',
        lookup_backend='prepared_python' if lookup_factory is None else 'caller_factory_with_in_grid_guard',
        patch_fraction_bounds=struct.unpack_from('<2d',header,0x11b8),
        patch_bounds_origin='explicit caller experiment' if bounds is not None else 'source InclinationExtrapolation',
        wlf_source_values=material_inputs['friction_source']['source']['WLFParameters'],
        wlf_domain='finite prepared source; kernel rejects zero denominator/nonfinite shift; no clipping',
        fixed_environment=dict(sector_external_temperature_k=298.15,terrain_rgba='0x63000000'),
        constructor_controls=thermal_controls,topology=prepared.topology,
        experimental_full_coupled_scene_constructed=True,generic_native_parity=False,
        structural_convergence_verified=False,native_capture_setup_read=False,
        scope='72x7 fixed flat-hub prototype; existing bounded source kernels, sparse consumed header')
    return scene,state,report
