"""Audit raw bulk masses and selected undeformed cells from prepared real TGM data."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_bulk import hex_mass_contributions,initialize_hex,hex_force_step
from qsa_material import MaterialTable
from tgm_input import load_tgm


def audit(source,prepared):
    model=load_tgm(source).require_valid();data=prepared.read_bytes();r=json.loads(data)
    if r['source_sha256']!=model.sha256:raise ValueError('Prepared structure source hash mismatch')
    mesh,cells=r['mesh'],r['bulk_cell_nodes']
    materials=[]
    for node in model.nodes:
        table=MaterialTable([f.values for f in node.fields if f.key=='BulkMaterial'])
        if table.axis is None:raise ValueError('Explicit bulk material required')
        if len(table.rows)>1 and not table.rows[0][0]<=298.15<=table.rows[-1][0]:
            raise ValueError('Reference temperature outside bulk table')
        materials.append(table.sample(298.15).values)
    masses=[0.]*len(mesh);volumes=[0.]*len(mesh);checks=[]
    samples={0,(len(model.nodes)-1)//2,len(model.nodes)-2,len(cells)-1}
    for ordinal,ids in enumerate(cells):
        profile=mesh[ids[0]]['profile'];a,b=materials[profile:profile+2]
        p=[mesh[i]['position'] for i in ids]
        m,v=hex_mass_contributions(p,(a[0]+b[0])*.5,
            initial_masses=[masses[i] for i in ids],initial_volumes=[volumes[i] for i in ids])
        for i,mass,volume in zip(ids,m,v):masses[i]=mass;volumes[i]=volume
        if ordinal in samples:
            records=initialize_hex(p,(a[1]+b[1])*.5,(a[2]+b[2])*.5,1.)
            forces=hex_force_step(p,p,1.,records)
            checks.append({'cell_ordinal':ordinal,'tetra_records':len(records),
                           'max_reference_force_n':max(math.sqrt(sum(x*x for x in f)) for f in forces)})
    return {'source_sha256':model.sha256,'prepared_sha256':hashlib.sha256(data).hexdigest(),
            'material_temperature_k':298.15,'bulk_cells':len(cells),
            'raw_bulk_mass_kg':sum(masses),'raw_bulk_volume_m3':sum(volumes),
            'minimum_node_mass_kg':min(masses),'selected_cell_checks':checks,
            'scope':'raw bulk contribution before ply displacement/addition; not TotalMass or native parity validation'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('tgm',type=Path);p.add_argument('prepared',type=Path);p.add_argument('--out',required=True,type=Path)
    args=p.parse_args()
    if args.out.resolve() in (args.tgm.resolve(),args.prepared.resolve()):p.error('Output must not overwrite inputs')
    result=audit(args.tgm,args.prepared)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
