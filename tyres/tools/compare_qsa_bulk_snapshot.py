"""Native selected-cell parameter comparison, using captured geometry as input."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_bulk import initialize_hex
from qsa_material import MaterialTable
from tgm_input import load_tgm


def compare(snapshot,tgm):
    data=snapshot.read_bytes();native=json.loads(data);model=load_tgm(tgm).require_valid()
    if model.sha256!=native['tgm_sha256']:raise ValueError('Source hash mismatch')
    temperature=native['settings_f64']['0x60'];materials=[]
    for node in model.nodes:
        table=MaterialTable([f.values for f in node.fields if f.key=='BulkMaterial'])
        if table.axis is None:raise ValueError('Missing bulk material')
        if len(table.rows)>1 and not table.rows[0][0]<=temperature<=table.rows[-1][0]:
            raise ValueError('Material temperature outside established interpolation range')
        materials.append(table.sample(temperature).values)
    results=[]
    for cell in native['selected_bulk']:
        ids=cell['state_indices'];index=ids[0]%native['nodes'];a,b=materials[index:index+2]
        records=initialize_hex([native['states'][i]['position'] for i in ids],
                               (a[1]+b[1])*.5,(a[2]+b[2])*.5,cell['thermal_scale'])
        if len(cell['tetra_records35'])!=10:raise ValueError('Expected ten native tetra records')
        groups={name:[] for name in ('rotation','gradients','lame_scaled','geometry_map')}
        for record,original in zip(records,cell['tetra_records35']):
            if len(original)!=35:raise ValueError('Expected35 doubles per native tetra')
            flat=[*record.rotation,*(v for row in record.gradients for v in row),
                  record.lambda_scaled,record.mu_scaled,*(v for row in record.geometry_map for v in row)]
            for name,lo,hi in [('rotation',0,9),('gradients',9,21),('lame_scaled',21,23),('geometry_map',23,35)]:
                groups[name].extend(zip(flat[lo:hi],original[lo:hi]))
        metrics={}
        for name,pairs in groups.items():
            peak=max(abs(y) for x,y in pairs);error=max(abs(x-y) for x,y in pairs)
            metrics[name]={'values':len(pairs),'max_absolute_error':error,
                           'reference_peak':peak,'max_error_over_group_peak':error/peak if peak else None,
                           'binary64_equal_values':sum(struct.pack('<d',x)==struct.pack('<d',y) for x,y in pairs)}
        results.append({'cell_index':cell['index'],'metrics':metrics})
    return {'binary_sha256':native['source_sha256'],'tgm_sha256':model.sha256,
            'snapshot_sha256':hashlib.sha256(data).hexdigest(),'temperature_k':temperature,
            'cells':results,'scope':'isolated initialization parameter parity using native node positions and thermal_scale',
            'limitations':['Selected cells only, no full force/equilibrium comparison',
                           'Native geometry and scale supplied as inputs',
                           'Snapshot is not atomic; inspect captured idle flags']}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot',type=Path);p.add_argument('tgm',type=Path);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    if args.out.resolve() in (args.snapshot.resolve(),args.tgm.resolve()):p.error('Output must not overwrite inputs')
    result=compare(args.snapshot,args.tgm);args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(result['cells'],indent=2))


if __name__=='__main__':main()
