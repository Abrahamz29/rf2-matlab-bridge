"""Compare31 source-generated binary32 pressure fields with native capture."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.runtime_source_pressure import pressure_from_tgm


def compare(source,capture):
    model=load_tgm(source);generated=pressure_from_tgm(model)
    raw=Path(capture).read_bytes();native=json.loads(raw)
    if native['tgm_sha256']!=model.sha256:raise ValueError('Source identity mismatch')
    if any(native['ui_flags'].values()):raise ValueError('Idle capture required')
    fields=native['runtime_contacts']['friction_inputs'];rows=[]
    actual=tuple(v for row in generated['coefficients'] for v in row)+(generated['runtime_7c8'],generated['runtime_7cc'],generated['runtime_7d0'])
    expected=tuple(v for row in fields['pressure_coefficients'] for v in row)+tuple(fields['pressure_runtime'][key] for key in ('0x7c8','0x7cc','0x7d0'))
    if len(expected)!=31:raise ValueError('31 native pressure fields required')
    for i,(a,b) in enumerate(zip(actual,expected)):
        rows.append(dict(offset=hex(0x758+4*i),reconstructed=a,native=b,error=a-b,
                         exact_bits=struct.pack('<f',a)==struct.pack('<f',b)))
    return dict(source_sha256=model.sha256,capture_sha256=hashlib.sha256(raw).hexdigest(),
                compared_values=31,exact_values=sum(r['exact_bits'] for r in rows),rows=rows,source_trace=generated,
                limitations=['One tyre pressure-initialization comparison; not all source powers/tables',
                             'Python math.pow default is not claimed universally native CRT-bit-identical'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm',type=Path);parser.add_argument('capture',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new output path')
    report=compare(args.tgm,args.capture);args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('compared_values','exact_values')}))
