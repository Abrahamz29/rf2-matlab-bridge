"""Compare independently initialized TGM mass/link fields with native capture."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/reconstruction')]
from tgm_input import load_tgm
from qsa_source_init import initialize_source
from qsa_observers import total_center


def compare(path):
    path=Path(path);native=json.loads(path.read_text());source=load_tgm(native['tgm']).require_valid()
    if source.sha256!=native['tgm_sha256']:raise ValueError('Source hash mismatch')
    result=initialize_source(source,temperature=native['settings_f64']['0x60'])
    differences={key:[] for key in ('tension','compression','damping','reference_sum','current_sum')}
    flag_mismatches=0
    for (p,d),link in result['links'].items():
        target=native['profile'][p]['link_slots'][d];slot=result['profiles'][p].slots[d]
        for key,actual,expected in (('tension',link.tension_stiffness,target['kt']),('compression',link.compression_stiffness,target['kc']),
                                    ('damping',link.damping,target['damping']),('reference_sum',slot.reference_volume_sum,target['raw28']),
                                    ('current_sum',slot.current_volume_sum,target['raw30'])):
            differences[key].append((actual-expected,abs(actual-expected)/max(abs(expected),1e-300),p,d))
        flag_mismatches+=link.bypass_transition!=bool(target['equal_flag'])
    fields={}
    for key,values in differences.items():
        worst=max(values,key=lambda v:abs(v[0]))
        fields[key]={'count':len(values),'exact_count':sum(v[0]==0 for v in values),'max_absolute_difference':abs(worst[0]),
                     'max_relative_difference':max(v[1] for v in values),'worst_profile_direction':worst[2:]}
    mass_difference=[a-b['mass'] for a,b in zip(result['masses'],native['states'])]
    total=total_center(result['positions'],result['masses']).total_weight
    return {'snapshot_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'tgm_sha256':source.sha256,
            'input':'strict TGM geometry/material/ply data only; native snapshot used solely as comparison',
            'fields':fields,'transition_flag_mismatches':flag_mismatches,
            'state_mass_count':len(mass_difference),'mass_exact_count':sum(v==0 for v in mass_difference),
            'max_mass_absolute_difference':max(map(abs,mass_difference)),
            'sequential_total_mass':total,'native_total_mass':native['total_mass'],'total_mass_difference':total-native['total_mass'],
            'status':'source-driven initialization comparison, not equilibrium/time-step validation'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('snapshot');parser.add_argument('--out',required=True)
    args=parser.parse_args();result=compare(args.snapshot);Path(args.out).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
