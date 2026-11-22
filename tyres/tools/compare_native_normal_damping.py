"""Compare source-generated normal damping with eight bounded native fields."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.runtime_contact_load import source_normal_damping_from_tgm


def compare(source,capture):
    model=load_tgm(source);expected=source_normal_damping_from_tgm(model)
    raw=Path(capture).read_bytes();native=json.loads(raw)
    if native['tgm_sha256']!=model.sha256:raise ValueError('Source identity mismatch')
    if any(native['ui_flags'].values()):raise ValueError('Idle capture required')
    contacts=native['runtime_contacts'];materials=contacts['material_coefficients']
    if len(materials)!=7:raise ValueError('Seven native material records required')
    pairs=[('runtime1260',expected['runtime_1260'],contacts['normal_load_inputs']['runtime_1260'])]
    pairs.extend((f'material{i}:220',row['material_220'],materials[i]['0x220']) for i,row in enumerate(expected['materials']))
    rows=[dict(field=name,reconstructed=a,native=b,error=a-b,exact_bits=struct.pack('<d',a)==struct.pack('<d',b)) for name,a,b in pairs]
    return dict(source_sha256=model.sha256,capture_sha256=hashlib.sha256(raw).hexdigest(),rows=rows,
                compared_values=8,exact_values=sum(row['exact_bits'] for row in rows),
                source_trace=expected,limitation='Normal damping initialization only; no force-trajectory validation')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm',type=Path);parser.add_argument('capture',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new output path')
    report=compare(args.tgm,args.capture);args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('compared_values','exact_values')}))
