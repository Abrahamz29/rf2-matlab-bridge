"""Compare seven TGM-derived descriptor areas with captured native fields."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.runtime_source_area import source_material_areas


def compare(source,capture):
    model=source_material_areas(load_tgm(source));raw=capture.read_bytes();native=json.loads(raw)
    if native['tgm_sha256']!=model['source_sha256']:raise ValueError('Source tyre identity mismatch')
    if any(native['ui_flags'].values()):raise ValueError('Idle capture required')
    materials=native['runtime_contacts']['material_geometry']
    if len(materials)!=7:raise ValueError('Seven native material records required')
    rows=[]
    for i,(descriptor,record) in enumerate(zip(model['descriptors'],materials)):
        trace=descriptor['trace']
        actual=dict(width=trace['width'],arc=(trace['outer_arc']-trace['inner_arc'])+trace['inner_arc'],
                    area=trace['area'],inverse_area=1/trace['area'])
        expected=dict(width=record['0x20'],arc=record['0x48'],area=record['0x20']*record['0x48'],inverse_area=record['0x50'])
        rows.append(dict(material=i,source_descriptor=descriptor,reconstructed=actual,native=expected,
                         errors={key:actual[key]-expected[key] for key in actual}))
    return dict(source_sha256=model['source_sha256'],capture=str(capture),capture_sha256=hashlib.sha256(raw).hexdigest(),
        materials=rows,exact_values=sum(v==0 for row in rows for v in row['errors'].values()),compared_values=28,
        maximum_errors={key:max(abs(row['errors'][key]) for row in rows) for key in rows[0]['errors']},
        limitations=['Descriptor initialization only, not full runtime contact law','Source trigonometry and arc traversal use local libm'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm',type=Path);parser.add_argument('capture',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new report path')
    report=compare(args.tgm,args.capture);args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({key:report[key] for key in ('exact_values','compared_values','maximum_errors')}))
