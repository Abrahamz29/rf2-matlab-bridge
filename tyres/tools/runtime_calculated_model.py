"""Finite calculated-container admission and prepared runtime kernel inputs.

Generic preparation does not imply a validated generic transient solver.
Full coupled evaluation is admitted separately and only when every source
assignment and decoded numerical payload is equivalent to the pinned R1.
No reference hash is forged, global gate modified or native capture loaded.
"""
from __future__ import annotations
from dataclasses import dataclass, replace
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools'),str(ROOT/'tyres/reconstruction')]
from tgm_lookup_extract import parse_sections,split_assignment,decode_star85
from tgm_container_schema import inspect,native_bytes
from tyres.reconstruction.tgm_input import load_tgm,strict_numbers
from tyres.reconstruction.runtime_table import samples_from_geometry,build_runtime_table
from tyres.reconstruction.lookup_query import AXIS_ORDER,query_lookup
from tyres.reconstruction.runtime_r1_material_allocation import build_material_allocation,MATERIAL_STRIDE,PATCH_OFFSET
from tyres.reconstruction.runtime_r1_patch_material_tables import decode_d_payloads
from tyres.reconstruction.runtime_patch_axis_controls import patch_axis_controls
from tyres.reconstruction.runtime_contact_load import patch_weights,patch_half_load

PATCH_NAMES=('MID','LGP','HGP','LCT','HCT','LRS','HRS','NFX','PFX','NFZ','PFZ')
PINNED_R1=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
PINNED_SHA='df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1'

def _field(model,section,key,width=None,default=None):
    values=[a.raw_value for s in model.sections if s.name==section for a in s.assignments if a.key==key]
    if not values and default is not None: return tuple(default)
    if len(values)!=1: raise ValueError(f'Unique explicit {section}/{key} required')
    raw=values[0]
    return strict_numbers(raw,width if width!=1 or raw.startswith('(') else None)

def _finite_payload(blob,kind):
    size=struct.calcsize(kind)
    if len(blob)%size or not all(math.isfinite(v[0]) for v in struct.iter_unpack('<'+kind,blob)):
        raise ValueError('Nonfinite or incomplete physical payload')

def _canonical_value(raw):
    try:
        values=strict_numbers(raw,raw.count(',')+1 if raw.startswith('(') and raw.endswith(')') else None)
    except ValueError:
        return ('literal',raw)
    return ('numbers',b''.join(struct.pack('<d',x) for x in values).hex())

def _strict_lines(text):
    """Reject non-assignment text outside binary sections rather than ignore it."""
    current=None
    headers=[]
    for raw in text.splitlines():
        line=raw.strip()
        if not line or line.startswith('//'): continue
        if line.startswith('['):
            match=re.fullmatch(r'\[([^\]]+)\]\s*(?://.*)?',line)
            if not match: raise ValueError('Unsupported section header syntax')
            current=match[1];headers.append(current);continue
        if current in ('LookupV2','PatchV1'): continue
        if current is None or '=' not in line:
            raise ValueError('Unrecognized source text cannot be omitted from physical identity')
    if headers.count('LookupV2')!=1 or headers.count('PatchV1')!=1 or 'LookupData' in headers:
        raise ValueError('Exactly one modern LookupV2 and one PatchV1 section required')

@dataclass(frozen=True)
class FinitePayload:
    model: object
    schema: dict
    lookup_bytes: bytes
    patch_bytes: tuple
    semantic_sha256: str
    declarations_sha256: str
    source_sha256: str
    source_path: Path

def admit_finite_payload(path):
    """Validate complete modern containers, strict source and all float lanes.

Checksums/finite data establish container integrity, not structural convergence
or native force parity. All declarations, including unknown literal fields,
remain in the semantic identity. Encoded chunk wrapping and comments do not.
"""
    path=Path(path).resolve(strict=True);raw=path.read_bytes()
    text=raw.decode('utf-8-sig',errors='strict');_strict_lines(text)
    model=load_tgm(path).require_valid();sections=parse_sections(text);schema=inspect(path)
    if schema['lookup']['format']!='LookupV2' or not schema['lookup']['length_matches'] or schema['lookup']['checksum_matches'] is not True:
        raise ValueError('Complete checksum-valid LookupV2 required')
    if len(model.nodes)!=schema['lookup']['nodes']:
        raise ValueError('Lookup node count differs from source geometry')
    metadata={};chunks=[]
    for line in sections['LookupV2']:
        if line.strip().startswith('//'):continue
        key,value=split_assignment(line)
        if key=='P': chunks.append(value)
        elif key in ('Version','Checksum') and key not in metadata: metadata[key]=value
        else: raise ValueError('Unknown or repeated LookupV2 metadata')
    if metadata.get('Version') not in ('1.103','1.104'): raise ValueError('Only evidenced modern 1.103/1.104 containers admitted')
    lookup=native_bytes(decode_star85(''.join(chunks)));_finite_payload(lookup,'d')
    patch_meta={};cases=[];current=None
    for line in sections['PatchV1']:
        value=line.strip()
        if value.startswith('//'):continue
        if value.endswith(':') and '=' not in value:
            current=dict(name=value[:-1],R=[],D=[],C=None);cases.append(current);continue
        key,value=split_assignment(line)
        if current is None and key in ('Version','DeflectionStepSize') and key not in patch_meta:
            patch_meta[key]=value
        elif current is not None and key in ('R','D'):current[key].append(value)
        elif current is not None and key=='C' and current['C'] is None:current['C']=value
        else:raise ValueError('Unknown or repeated PatchV1 metadata/case field')
    if patch_meta.get('Version') not in ('1.103','1.104') or tuple(c['name'] for c in cases)!=PATCH_NAMES:
        raise ValueError('Complete ordered 1.103/1.104 eleven-case PatchV1 required')
    step=strict_numbers(patch_meta.get('DeflectionStepSize',''))[0]
    if step<=0:raise ValueError('Positive PatchV1 deflection step required')
    payloads=[]
    for case,checked in zip(cases,schema['patch_cases']):
        if checked['name']!=case['name'] or checked['checksum_matches'] is not True or not checked['d_length_matches'] or checked['r_bytes']!=128:
            raise ValueError('Complete checksum-valid PatchV1 R/D required')
        r=native_bytes(decode_star85(''.join(case['R'])));d=native_bytes(decode_star85(''.join(case['D'])))
        _finite_payload(r,'d');_finite_payload(d,'f');payloads.append((case['name'],r,d))
    declarations=tuple((s.name,tuple((a.key,_canonical_value(a.raw_value)) for a in s.assignments))
                       for s in model.sections if s.name not in ('LookupV2','PatchV1'))
    declared=json.dumps(declarations,separators=(',',':'),ensure_ascii=True).encode()
    identity=hashlib.sha256(declared)
    for value in (metadata['Version'].encode(),patch_meta['Version'].encode(),struct.pack('<d',step),lookup,
                  *(item for name,r,d in payloads for item in (name.encode(),r,d))):
        identity.update(struct.pack('<Q',len(value)));identity.update(value)
    # Multiple parser reads must describe the exact bytes admitted above.
    if path.read_bytes()!=raw or model.sha256!=hashlib.sha256(raw).hexdigest():
        raise ValueError('TGM changed while preparing admission')
    return FinitePayload(model,schema,lookup,tuple(payloads),identity.hexdigest(),
        hashlib.sha256(declared).hexdigest(),model.sha256,path)

@dataclass(frozen=True)
class PreparedCalculatedModel:
    payload: FinitePayload
    lookup_document: dict
    material_allocation: bytes
    material_tables: tuple
    patch_controls: dict
    topology: dict

    def material_header(self,material_index):
        """Return the complete candidate-produced header keyed by byte offset."""
        if type(material_index) is not int or not 0<=material_index<9:
            raise ValueError('Material index 0..8 required (tread 1..7)')
        start=material_index*MATERIAL_STRIDE
        return {offset:struct.unpack_from('<d',self.material_allocation,start+offset)[0]
                for offset in range(0,PATCH_OFFSET,8)}

    def brush_material_inputs(self,*,initializer_wear_scale):
        """Prepare candidate friction/thermal/wear inputs for existing kernels.

        The wear scale is an explicit caller parameter, not a TGM-derived value.
        This supplies material data only; dynamic contact state and phase order
        must still be supplied by an independently admitted scene controller.
        """
        from tyres.reconstruction.runtime_force_phase import prepare_force_material_inputs
        return prepare_force_material_inputs(self.payload.model,
            initializer_wear_scale=initializer_wear_scale)

    def constructor_components(self,initial_runtime52,*,initializer_wear_scale):
        """Prepare source ring and surface/history controls, not a full scene."""
        from tyres.reconstruction.runtime_source_constructor import constructor_components
        return constructor_components(self.payload.model,initial_runtime52,
            initializer_wear_scale=initializer_wear_scale)

    def lookup(self,gauge_pressure_pa,carcass_temperature_k,rotation_squared,*,contact_load_n=0.):
        # Generic admission is IN-GRID ONLY. R1's hash-bound extrapolation
        # contract is neither reused nor relabelled as generic evidence.
        return query_lookup(self.lookup_document,(gauge_pressure_pa,carcass_temperature_k,rotation_squared),contact_load_n=contact_load_n)

    def patch_load(self,*,material_index,depth,state_code,tangent1,angular_direction,
                   absolute_pressure_pa,carcass_temperature_k,angular_velocity,
                   lateral_feedback_n=0.,longitudinal_feedback_n=0.):
        if type(material_index) is not int or not 0<=material_index<9:
            raise ValueError('Material index 0..8 required (tread 1..7)')
        runtime=dict(self.patch_controls,**{'12e8':lateral_feedback_n,'12f0':longitudinal_feedback_n})
        weights=patch_weights(absolute_pressure=absolute_pressure_pa,carcass_temperature=carcass_temperature_k,
                              angular_velocity=angular_velocity,runtime=runtime)
        return patch_half_load(depth=depth,state_code=state_code,tangent1=tangent1,
            angular_direction=angular_direction,runtime=runtime,table=self.material_tables[material_index],weights=weights['weights'])

    def report(self):
        return dict(source=str(self.payload.source_path),source_sha256=self.payload.source_sha256,
            physics_semantic_sha256=self.payload.semantic_sha256,topology=self.topology,
            lookup_rows=len(self.lookup_document['table']),runtime52_sha256=hashlib.sha256(b''.join(
                struct.pack('<52f',*row) for row in self.lookup_document['table'])).hexdigest(),
            material_allocation_sha256=hashlib.sha256(self.material_allocation).hexdigest(),
            native_generic_parity=False,structural_convergence_verified=False,full_coupled_runtime_admitted=False,
            scope='Finite/checksummed prepared lookup and patch material inputs, not an unrestricted transient tyre solver')

def prepare_calculated_model(path):
    """Derive prepared structural/runtime lookup and material bank from file."""
    payload=admit_finite_payload(path);model=payload.model;schema=payload.schema
    geometry=[tuple(n.geometry[:2]) for n in model.nodes]
    camber=_field(model,'QuasiStaticAnalysis','RealtimeCamberLimit',1)[0]
    samples=samples_from_geometry(geometry,(camber*math.pi)/180.)
    options=dict(coordinate_scales=_field(model,'Realtime','SizeMultiplier',2),
                 inertia_multipliers=_field(model,'Realtime','MassInertiaMultiplier',4)[1:])
    overrides=[a for s in model.sections if s.name=='Realtime' for a in s.assignments if a.key=='TemporaryRingMassInertia']
    if len(overrides)>1:raise ValueError('Duplicate ring mass/inertia override')
    if overrides:
        values=strict_numbers(overrides[0].raw_value,4)
        if all(v>0 for v in values[1:]):
            options.update(inertia_override=values[1:],source_inertia=_field(model,'QuasiStaticAnalysis','RingInertiaStandard',3),
                source_header012=_field(model,'QuasiStaticAnalysis','TotalInertiaStandard',3))
    table=build_runtime_table(schema['lookup']['records'],samples,**options)
    if len(table)!=math.prod(len(v) for v in model.axes.values()) or any(len(row)!=52 or not all(math.isfinite(v) for v in row) for row in table):
        raise ValueError('Incomplete finite prepared runtime table')
    patch_cases=decode_d_payloads((d for _,_,d in payload.patch_bytes), len(model.nodes))
    allocation=build_material_allocation(model,payload.source_path,patch_cases=patch_cases)
    material_tables=tuple(struct.unpack_from('<1716f',allocation,i*MATERIAL_STRIDE+PATCH_OFFSET) for i in range(9))
    for i in range(9):
        _finite_payload(allocation[i*MATERIAL_STRIDE:i*MATERIAL_STRIDE+PATCH_OFFSET],'d')
        if not all(math.isfinite(v) for v in material_tables[i]):raise ValueError('Nonfinite prepared material bank')
    controls=patch_axis_controls(schema['patch_cases'])
    inclination=_field(model,'Realtime','InclinationExtrapolation',1,default=(1.,))[0]
    step=next(float(split_assignment(line)[1]) for line in parse_sections(payload.source_path.read_text(encoding='utf-8-sig'))['PatchV1'] if split_assignment(line)[0]=='DeflectionStepSize')
    angular_step=schema['patch_cases'][0]['r_f64'][1]
    if inclination<0 or angular_step<=0:raise ValueError('Nonnegative inclination and positive angular step required')
    controls.update({'11b8':-inclination,'11c0':inclination+1.,'11c8':1./step,'11d0':1./angular_step})
    document=dict(schema_version=1,status='partial_reconstruction',source_sha256=payload.source_sha256,
        axes=model.axes,axis_order=AXIS_ORDER,table=table)
    topology=dict(source_nodes=len(model.nodes),runtime_profile_samples=7,materials=9,
                  angular_cells=72,bristle_records=504,thermal_sectors=8,
                  origin='existing reconstructed native runtime layout; independent of QSA NumSections')
    if hashlib.sha256(payload.source_path.read_bytes()).hexdigest()!=payload.source_sha256:
        raise ValueError('TGM changed during material preparation')
    return PreparedCalculatedModel(payload,document,allocation,material_tables,controls,topology)

def from_equivalent_r1(path,*,reference=PINNED_R1,**scene_options):
    """Run an equivalent re-encoding through the verified R1 constructor.

This is a proof-based identity adapter, not novel-model initialization. It
does not pass the candidate into, bypass, or modify the pinned constructor.
The reference path and candidate path are both explicit provenance.
"""
    reference=Path(reference).resolve(strict=True)
    if hashlib.sha256(reference.read_bytes()).hexdigest()!=PINNED_SHA:
        raise ValueError('Pinned verified R1 reference required')
    candidate=admit_finite_payload(path);known=admit_finite_payload(reference)
    if candidate.semantic_sha256!=known.semantic_sha256:
        raise ValueError('Candidate differs in physical declarations or decoded calculated payload; full R1 runtime denied')
    from runtime_r1_engine_v4 import from_tgm
    scene,state=from_tgm(reference,**scene_options)
    scene=replace(scene,force=replace(scene.force,model=candidate.model),
                  scene_source='strict_R1_semantic_equivalence_of_all_declarations_and_decoded_payload')
    return scene,state,dict(candidate_source=str(candidate.source_path),candidate_sha256=candidate.source_sha256,
        verified_reference=str(reference),verified_reference_sha256=PINNED_SHA,
        physics_semantic_sha256=candidate.semantic_sha256,
        full_coupled_runtime_admitted=True,novel_physics_admitted=False)
