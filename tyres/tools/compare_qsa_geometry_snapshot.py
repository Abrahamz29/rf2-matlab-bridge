"""Compare captured native QSA geometry to independently prepared source geometry."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_convergence import completion_metric
from dataclasses import asdict


def compare(snapshot,prepared):
    raw_a,raw_b=snapshot.read_bytes(),prepared.read_bytes()
    a,b=json.loads(raw_a),json.loads(raw_b)
    if a['tgm_sha256']!=b['source_sha256']:raise ValueError('Source tyre hash mismatch')
    expected=a['nodes']*a['layers']*a['sections']
    if len(a['profile'])!=len(b['profiles']) or len(a['profile'])!=a['nodes']:
        raise ValueError('Profile count mismatch')
    if len(a['states'])!=expected or len(b['mesh'])!=expected:raise ValueError('State count mismatch')
    def difference(left,right):
        pairs=[]
        for x,y in zip(left,right):
            if len(x)!=len(y):raise ValueError('Coordinate dimension mismatch')
            pairs.extend(zip(x,y))
        if any(not math.isfinite(x) or not math.isfinite(y) for x,y in pairs):raise ValueError('Nonfinite coordinates')
        return {'coordinates':len(pairs),'max_absolute_difference_m':max(abs(x-y) for x,y in pairs),
                'binary64_equal_coordinates':sum(struct.pack('<d',x)==struct.pack('<d',y) for x,y in pairs)}
    profile=difference([p['inner'] for p in a['profile']],[p['inner'] for p in b['profiles']])
    positions=difference([p['position'] for p in a['states']],[p['position'] for p in b['mesh']])
    forces=[p['force'] for p in a['states']]
    metric=completion_metric(forces,total_mass=a['total_mass'],full_state_count=expected)
    return {'source_sha256':a['tgm_sha256'],'binary_sha256':a['source_sha256'],
            'inputs':[{'filename':p.name,'sha256':hashlib.sha256(raw).hexdigest()} for p,raw in ((snapshot,raw_a),(prepared,raw_b))],
            'dimensions':{'profile_nodes':a['nodes'],'layers':a['layers'],'sections':a['sections'],'state_nodes':expected},
            'inner_profile':profile,'positions':positions,
            'native_mass_sum_kg':sum(s['mass'] for s in a['states']),
            'native_declared_total_mass_kg':a['total_mass'],
            'native_max_absolute_velocity_ms':max(abs(v) for s in a['states'] for v in s['velocity']),
            'full_state_completion_metric':asdict(metric),
            'scope':'native initial geometry parity only; metric evaluated in full-state mode',
            'limitations':['Nonatomic read of externally observed idle process',
                           'No equilibrium, deformed-state or full force parity established',
                           'Prepared masses are not compared: native masses still supplied by tTool']}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot',type=Path);p.add_argument('prepared',type=Path);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    if args.out.resolve() in (args.snapshot.resolve(),args.prepared.resolve()):p.error('Output must not overwrite inputs')
    result=compare(args.snapshot,args.prepared)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:result[k] for k in ('inner_profile','positions','full_state_completion_metric')},indent=2))


if __name__=='__main__':main()
