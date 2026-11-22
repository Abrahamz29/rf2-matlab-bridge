"""Read-only native snapshot vs stored TGM mass/inertia observer audit."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tyres/reconstruction'))
from qsa_observers import ring_center,ring_inertia,total_center,total_inertia,observe_ring
from tgm_input import load_tgm,strict_numbers
from qsa_air_volume import air_volume


def compare(snapshot_path):
    path=Path(snapshot_path);data=json.loads(path.read_text())
    source=load_tgm(data['tgm']).require_valid()
    if source.sha256!=data['tgm_sha256']:raise ValueError('TGM hash differs from snapshot')
    expected={}
    for section in source.sections:
        for item in section.assignments:
            if item.key in ('TotalMass','RingMass','TotalInertiaStandard','RingInertiaStandard'):
                expected[item.key]={'line':item.line,'values':strict_numbers(item.raw_value,3 if 'Inertia' in item.key else None)}
    positions=[s['position'] for s in data['states']];masses=[s['mass'] for s in data['states']]
    factors=[p['c0_c8'][0] for p in data['profile']]
    options=dict(section_count=data['sections'],layer_count=data['layers'])
    ring=ring_center(positions,masses,factors,**options);total=total_center(positions,masses)
    actual={'TotalMass':total.total_weight,'RingMass':ring.total_weight,
            'TotalInertiaStandard':total_inertia(positions,masses),
            'RingInertiaStandard':ring_inertia(positions,masses,factors,**options)}
    comparison={}
    for key,value in actual.items():
        values=(value,) if isinstance(value,float) else value
        comparison[key]={'observed':values,'stored_tgm':expected[key],
                         'difference':tuple(a-b for a,b in zip(values,expected[key]['values']))}
    observation=observe_ring(positions,masses,factors,[p['inner'] for p in data['profile']],
                             [p['outer'][:2] for p in data['profile']],**options)
    volume=air_volume(positions,[p['inner'][0] for p in data['profile']],rim_volume=data['settings_f64']['0x120'],**options)
    pressure=data['settings_f64']['0x48'];temperature=data['settings_f64']['0x58'];stored_moles=data['settings_f64']['0x50']
    derived_moles=(volume.volume*pressure)/(temperature*8.31447215)
    return {'snapshot_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'tgm_sha256':source.sha256,
            'executable_sha256':data['source_sha256'],'state_count':len(masses),'comparisons':comparison,
            'native_cached_mass_difference':{'total':total.total_weight-data['total_mass'],'ring':ring.total_weight-data['ring_mass']},
            'ring_center':observation.center,'ring_rotation':observation.rotation,'total_center':total.center,
            'max_abs_velocity':max(abs(v) for s in data['states'] for v in s['velocity']),
            'step_counter':data['step_counter'],'ui_flags':data['ui_flags'],
            'air_volume':{'geometric_m3':volume.volume,'rim_volume_m3':volume.rim_volume,
                          'absolute_pressure_pa':pressure,'temperature_k':temperature,
                          'derived_moles':derived_moles,'stored_moles':stored_moles,
                          'moles_difference':derived_moles-stored_moles,
                          'atmospheric_pressure_pa':data['settings_f64']['0x38'],
                          'moles_at_atmospheric_pressure':(volume.volume*data['settings_f64']['0x38'])/(temperature*8.31447215),
                          'pressure_implied_by_stored_moles':stored_moles*(temperature*8.31447215)/volume.volume,
                          'gas_implied_volume':stored_moles*(temperature*8.31447215)/pressure},
            'status':'native captured-state observer comparison; no equilibrium, force or time-step validation'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('snapshot');parser.add_argument('--out',required=True)
    args=parser.parse_args();result=compare(args.snapshot)
    Path(args.out).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['comparisons'],indent=2))
