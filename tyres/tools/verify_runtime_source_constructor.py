"""Native R1 constructor anchors and independent source/override branch tests."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from runtime_calculated_model import PINNED_R1, PINNED_SHA, prepare_calculated_model
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.runtime_source_constructor import (
    resolve_constructor_source, prepare_ring_constants, prepare_surface_history_controls)


def verify(out):
    out.mkdir(parents=True,exist_ok=True)
    folder=ROOT/'tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1'
    manifest=json.loads((folder/'manifest.json').read_text())
    metadata=json.loads((folder/'thermal/016.json').read_text())
    raw=(folder/'thermal/016.bin').read_bytes()
    assert manifest['target_tgm_sha256']==PINNED_SHA
    assert hashlib.sha256(raw).hexdigest()==metadata['sha256']
    assert (metadata['phase'],metadata['edge'],metadata['step'],metadata['runtime'],metadata['thread']) == (
        'constructor','leave',0,manifest['runtime'],manifest['thread'])
    prepared=prepare_calculated_model(PINNED_R1)
    runtime52=prepared.lookup(150000.,298.15,0.)['runtime52']
    assert struct.pack('<52f',*runtime52)==raw[0x1020:0x10f0]
    actual=prepared.constructor_components(runtime52,initializer_wear_scale=1.)
    fields={**actual['ring']['runtime_fields'],**actual['controls']['runtime_fields']}
    native_comparisons=[]
    for offset,value in fields.items():
        expected=raw[offset:offset+8]
        assert struct.pack('<d',value)==expected,(hex(offset),value,struct.unpack('<d',expected)[0])
        native_comparisons.append(dict(offset=hex(offset),value=value,bitwise_exact=True))

    # Independent controlled arithmetic, not manufactured native observations.
    row=[0.]*52
    for index,value in ((12,4.),(14,9.),(19,16.),(22,25.)):
        row[index]=value
    inputs=dict(ring_mass=2.,ring_inertia=(1.,2.,3.),mass_inertia_multipliers=(3.,4.,5.,6.),
        mass_inertia_override=(0.,0.,0.,0.),stiffness_multipliers=(.2,.3,.4,.5,.6,.7),
        damping_ratios=(.11,.12,.13,.14,.15,.16))
    base=prepare_ring_constants(row,**inputs)
    assert base['mass']==6. and base['principal_inertia']==(4.,10.,18.)
    assert base['stiffness']==inputs['stiffness_multipliers']
    twice_root=math.sqrt(6.)*2.
    expected=tuple(inputs['damping_ratios'][i]*(twice_root*math.sqrt(k)) for i,k in enumerate((4.,9.,9.)))
    expected+=tuple(inputs['damping_ratios'][3+i]*(math.sqrt(k*j)*2.) for i,(k,j) in enumerate(zip((16.,25.,25.),(4.,10.,18.))))
    assert struct.pack('<6d',*base['damping'])==struct.pack('<6d',*expected)
    overridden=prepare_ring_constants(row,**{**inputs,'mass_inertia_override':(7.,.4,.5,.6)})
    assert overridden['mass']==7. and overridden['principal_inertia']==(.4,.5,.6)
    partial=prepare_ring_constants(row,**{**inputs,'mass_inertia_override':(9.,.4,0.,.6)})
    assert partial['mass']==9. and partial['principal_inertia']==(4.,10.,18.)
    assert partial['mass_override_applied'] and not partial['inertia_override_applied']
    inertia_only=prepare_ring_constants(row,**{**inputs,'mass_inertia_override':(-1.,.4,.5,.6)})
    assert inertia_only['mass']==6. and inertia_only['principal_inertia']==(.4,.5,.6)
    defaults=resolve_constructor_source(prepared.payload.model)
    assert defaults['source']['MaxRadiusWithExtension']==(.375,)
    assert 'MaxRadiusWithExtension' in defaults['defaulted']

    # Actual held-out Sport225 declarations only. Its nonfinite calculated
    # lookup is NOT admitted or substituted with the R1 table.
    sport=ROOT/'tyres/output/tyre-build/ttool-sport225-20261206/native-calculated.tgm'
    sport_model=load_tgm(sport).require_valid()
    src=resolve_constructor_source(sport_model)
    sport_controls=prepare_surface_history_controls(
        max_radius_with_extension=src['source']['MaxRadiusWithExtension'][0],
        degradation_curve_parameters=src['source']['DegradationCurveParameters'],initializer_wear_scale=1.)
    assert sport_controls['degradation_activation_temperature_k']==344.15
    assert sport_controls['degradation_history_rate']==8.888888888888889e-7
    changed=prepare_surface_history_controls(max_radius_with_extension=.41,
        degradation_curve_parameters=(350.,2000.),initializer_wear_scale=2.)
    assert changed['runtime_fields'][0x720]==(.41*2.)*.2
    assert changed['degradation_history_rate']==(2.*0.005333333333333333)/2000.
    zero=prepare_surface_history_controls(max_radius_with_extension=.41,
        degradation_curve_parameters=(350.,2000.),initializer_wear_scale=0.)
    assert zero['degradation_history_rate']==0.

    rejected=[]
    for name,args in (
        ('zero_source_mass',{'ring_mass':0.}),
        ('underflow_mass',{'ring_mass':5e-324,'mass_inertia_multipliers':(.1,1.,1.,1.)}),
        ('negative_multiplier',{'mass_inertia_multipliers':(1.,-1.,1.,1.)}),
        ('nonfinite_override',{'mass_inertia_override':(float('nan'),0.,0.,0.)}),
        ('negative_damping',{'damping_ratios':(-1.,)*6}),
        ('negative_stiffness',{'stiffness_multipliers':(-1.,)*6})):
        try:prepare_ring_constants(row,**{**inputs,**args})
        except ValueError:rejected.append(name)
        else:raise AssertionError(name)
    for name,args in (
        ('zero_radius',{'max_radius_with_extension':0.}),
        ('underflow_radius',{'max_radius_with_extension':5e-324}),
        ('zero_history_interval',{'degradation_curve_parameters':(300.,0.)}),
        ('negative_wear_scale',{'initializer_wear_scale':-1.}),
        ('nonfinite_history',{'degradation_curve_parameters':(300.,float('inf'))})):
        try:prepare_surface_history_controls(**dict(max_radius_with_extension=.375,
            degradation_curve_parameters=(300.,4000.),initializer_wear_scale=1.)|args)
        except ValueError:rejected.append(name)
        else:raise AssertionError(name)
    report=dict(native_fixture=str(folder),native_packet_sha256=metadata['sha256'],
        native_constructor_scalars_bitwise_exact=len(native_comparisons),native_fields=native_comparisons,
        initial_lookup_float32_exact=52,branch_checks=('nonunit_multipliers','full_override',
            'partial_inertia_override_ignored','independent_mass_inertia_overrides','stiffness_copy',
            'damping_order','source_defaults','changed_radius_history','zero_wear_scale'),
        rejected_cases=rejected,sport225_source_sha256=sport_model.sha256,
        sport225_source_controls=sport_controls,sport225_native_constructor_capture=False,
        generic_native_constructor_parity=False,complete_runtime_initializer=False)
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    verify(p.parse_args().out.resolve())
