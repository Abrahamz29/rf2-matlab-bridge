"""Compare pre-step native inputs with post-step stored bristle coefficients."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.runtime_bristle_inputs import prepare_spring_damping


def compare(before,after):
    raw_a=before.read_bytes();raw_b=after.read_bytes();a=json.loads(raw_a);b=json.loads(raw_b)
    for key in ('pid','source_sha256','tgm_sha256','controller'):
        if a[key]!=b[key]:raise ValueError('Capture identity changed: '+key)
    if any(a['ui_flags'].values()) or any(b['ui_flags'].values()):raise ValueError('Idle captures required')
    a=a['runtime_contacts'];b=b['runtime_contacts'];s=a['spring_inputs'];after_inputs=b['spring_inputs']
    for key in ('affine','damping','temperature_scale'):
        if s[key]!=after_inputs[key]:raise ValueError('Prepared runtime constants changed: '+key)
    temperature=s['segment_temperatures'][0]
    for value in s['segment_temperatures'][1:]:temperature=temperature+value
    temperature=temperature*s['temperature_scale']
    w=s['angular_velocity'];omega2=(w[0]*w[0]+w[1]*w[1])+w[2]*w[2]
    inputs=dict(previous_f88=s['previous_or_next_f88'],pressure=s['absolute_pressure']-101325.,
        temperature=temperature,rotation_squared=omega2,affine_f90=s['affine']['0xf90'],
        affine_fb0=s['affine']['0xfb0'],affine_fe0=s['affine']['0xfe0'],affine_1000=s['affine']['0x1000'],
        runtime_fd0=s['damping'][0],runtime_fd8=s['damping'][1])
    rows=[];keys=('1f0','1f8','200','208','210','218');exact=0;max_error=0.
    if len(a['material_coefficients'])!=7 or len(b['material_coefficients'])!=7:raise ValueError('Seven native materials required')
    for index,(m,n) in enumerate(zip(a['material_coefficients'],b['material_coefficients'])):
        for k in ('0x1d8','0x1e0','0x1e8'):
            if m[k]!=n[k]:raise ValueError('Prepared material constants changed')
        result=prepare_spring_damping(**inputs,material_1d8=m['0x1d8'],material_1e0=m['0x1e0'],material_1e8=m['0x1e8'])
        errors={key:result[key]-n['0x'+key] for key in keys}
        exact+=sum(error==0 for error in errors.values());max_error=max(max_error,*map(abs,errors.values()))
        rows.append(dict(material_index=index,reconstructed={key:result[key] for key in keys},
            native={key:n['0x'+key] for key in keys},errors=errors,affine_values=result['affine_values'],
            clamped_values=result['clamped_values'],compliance_parts=result['compliance_parts']))
    return dict(before_sha256=hashlib.sha256(raw_a).hexdigest(),after_sha256=hashlib.sha256(raw_b).hexdigest(),
        inputs=inputs,after_f88=after_inputs['previous_or_next_f88'],
        reconstructed_carcass_temperature=temperature,native_stored_carcass_temperature=after_inputs['stored_carcass_temperature'],
        temperature_exact=temperature==after_inputs['stored_carcass_temperature'],
        exact_coefficient_count=exact,total_coefficient_count=42,maximum_absolute_error=max_error,materials=rows,
        limitations=['One UI-triggered runtime step; no embedded runtime step counter captured',
            'Prepared affine and per-material constants are native inputs, not yet TGM-derived',
            'Validates coefficient production only, not full contact force/thermal/trajectory behavior'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before',type=Path);parser.add_argument('after',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new report path')
    report=compare(args.before,args.after);args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({key:value for key,value in report.items() if key not in ('materials','inputs')},indent=2))
