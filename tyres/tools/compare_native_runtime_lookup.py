"""Compare source-table interpolation with native output after one runtime step."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from lookup_query import query_lookup


def compare(table_path,before_path,after_path):
    blobs=[p.read_bytes() for p in (table_path,before_path,after_path)]
    table,before,after=map(json.loads,blobs)
    for key in ('source_sha256','tgm_sha256','pid','controller'):
        if before[key]!=after[key]:raise ValueError('Native identity changed: '+key)
    if table['source_sha256']!=before['tgm_sha256']:raise ValueError('Table tyre identity mismatch')
    if any(before['ui_flags'].values()) or any(after['ui_flags'].values()):raise ValueError('Idle snapshots required')
    state=before['runtime_contacts']['spring_inputs']
    temperature=state['segment_temperatures'][0]
    for value in state['segment_temperatures'][1:]:temperature=temperature+value
    temperature=temperature*state['temperature_scale']
    omega=state['angular_velocity'];rotation2=(omega[0]*omega[0]+omega[1]*omega[1])+omega[2]*omega[2]
    query=query_lookup(table,(state['absolute_pressure']-101325.,temperature,rotation2))
    actual=after['runtime_contacts']['runtime52']
    if len(actual)!=52:raise ValueError('Expected52 captured runtime values')
    errors=[x-y for x,y in zip(query['runtime52'],actual)]
    return dict(schema_version=1,source_tgm_sha256=table['source_sha256'],
        artifacts=[dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
                   for path,raw in zip((table_path,before_path,after_path),blobs)],
        inputs=query['inputs'],intervals=query['intervals'],corners=query['corners'],
        reconstructed=query['runtime52'],native=actual,errors=errors,
        exact_values=sum(e==0 for e in errors),maximum_absolute_error=max(map(abs,errors)),
        native_temperature_matches=temperature==after['runtime_contacts']['spring_inputs']['stored_carcass_temperature'],
        limitations=['One controlled UI step, one in-grid query; no runtime step counter captured',
                    'Table derived from stored TGM lookup payload, not independently generated QSA equilibrium',
                    'Dynamic pressure, segment temperatures and angular velocity are captured inputs',
                    'Double volume coefficients, extrapolation and complete force/thermal behavior are not validated'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('table','before','after'):parser.add_argument(name,type=Path)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new report path')
    report=compare(args.table,args.before,args.after)
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:report[k] for k in ('inputs','exact_values','maximum_absolute_error','native_temperature_matches')},indent=2))
