"""Read-only TGM source friction initialization versus bounded native capture."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.runtime_source_friction import source_friction_inputs,source_adhesion_material
from tyres.reconstruction.runtime_source_area import source_material_areas


def compare(source,capture):
    model=load_tgm(source);prepared=source_friction_inputs(model)
    raw=Path(capture).read_bytes();native=json.loads(raw)
    if native['tgm_sha256']!=model.sha256:raise ValueError('Source tyre identity mismatch')
    if any(native['ui_flags'].values()):raise ValueError('Idle capture required')
    contacts=native['runtime_contacts'];fields=contacts['friction_inputs'];rows=[]
    def append(name,value,expected):
        if not math.isfinite(value) or not math.isfinite(expected):raise ValueError('Nonfinite comparison field')
        actual_bits=struct.pack('<d',value).hex();native_bits=struct.pack('<d',expected).hex()
        rows.append(dict(field=name,reconstructed=value,native=expected,error=value-expected,
                         exact_bits=actual_bits==native_bits,reconstructed_le_hex=actual_bits,native_le_hex=native_bits))
    for offset,value in prepared['runtime_fields'].items():append('runtime:'+offset,value,fields['wlf']['0x'+offset])
    for offset,block in prepared['curve_blocks'].items():
        expected=fields['curves']['0x'+offset]
        if len(expected)!=9:raise ValueError('Nine native curve doubles required')
        for i,(value,native_value) in enumerate(zip(block,expected)):append('runtime:'+offset+':'+str(i),value,native_value)
    areas=source_material_areas(model)
    materials=contacts['material_coefficients']
    if len(materials)!=7:raise ValueError('Seven native material rows required')
    for i,(descriptor,record) in enumerate(zip(areas['descriptors'],materials)):
        adhesion=source_adhesion_material(prepared,material_area=descriptor['trace']['area'],
            static_diffusive_adhesion=prepared['source']['StaticDiffusiveAdhesion'],
            sliding_diffusive_adhesion=prepared['source']['SlidingDiffusiveAdhesion'])
        for offset,value in adhesion['fields'].items():append('material:'+str(i)+':'+offset,value,record['0x'+offset])
    return dict(source_sha256=model.sha256,capture_sha256=hashlib.sha256(raw).hexdigest(),
                compared_values=len(rows),exact_values=sum(row['exact_bits'] for row in rows),
                maximum_absolute_error=max(abs(row['error']) for row in rows),rows=rows,
                limitations=['Source initialization only, not a contact-force trajectory validation',
                             'Material area uses source geometry with local libm',
                             'Requires positive source base coefficients; initializer fallbacks are not fabricated'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm',type=Path);parser.add_argument('capture',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new output path')
    report=compare(args.tgm,args.capture)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('compared_values','exact_values','maximum_absolute_error')}))
