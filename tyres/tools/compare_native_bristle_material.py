"""Compare pre-step native inputs with post-step stored bristle coefficients."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.runtime_bristle_inputs import prepare_spring_damping


def compare(before,after,source_tgm=None):
    raw_a=before.read_bytes();raw_b=after.read_bytes();a=json.loads(raw_a);b=json.loads(raw_b)
    for key in ('pid','source_sha256','tgm_sha256','controller'):
        if a[key]!=b[key]:raise ValueError('Capture identity changed: '+key)
    if any(a['ui_flags'].values()) or any(b['ui_flags'].values()):raise ValueError('Idle captures required')
    tgm_sha256=a['tgm_sha256']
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
    source_constants=None;source_materials=None;source_trace=None;constant_errors=[]
    if source_tgm is not None:
        from tyres.reconstruction.tgm_input import load_tgm
        from tyres.reconstruction.runtime_source_constants import resolve_source_constants,source_spring_constants
        model=load_tgm(source_tgm).require_valid()
        if model.sha256!=tgm_sha256:raise ValueError('Source TGM differs from captured tyre')
        resolved=resolve_source_constants(model)
        areas=None
        if resolved['spring_per_area'] or resolved['damper_per_area']:
            from tyres.reconstruction.runtime_source_area import source_material_areas
            areas=source_material_areas(model)
            source_materials=[row['spring_constants'] for row in areas['descriptors']]
        else:
            constants=source_spring_constants(resolved['source'],material_area=None,spring_per_area=False,damper_per_area=False)
            source_materials=[constants]*7
        source_constants=source_materials[0]
        for key in ('affine_f90','affine_fb0','affine_fe0','affine_1000'):
            constant_errors.extend(x-y for x,y in zip(source_constants[key],inputs[key]))
            inputs[key]=source_constants[key]
        for key in ('runtime_fd0','runtime_fd8'):
            constant_errors.append(source_constants[key]-inputs[key]);inputs[key]=source_constants[key]
        source_trace=dict(path=str(source_tgm),sha256=model.sha256,resolved=resolved,area_trace=areas,
                          area_required=areas is not None,scope='No captured coefficient used as reconstructed input')
    rows=[];keys=('1f0','1f8','200','208','210','218');exact=0;max_error=0.
    if len(a['material_coefficients'])!=7 or len(b['material_coefficients'])!=7:raise ValueError('Seven native materials required')
    for index,(m,n) in enumerate(zip(a['material_coefficients'],b['material_coefficients'])):
        for k in ('0x1d8','0x1e0','0x1e8'):
            if m[k]!=n[k]:raise ValueError('Prepared material constants changed')
        material_inputs={key:source_materials[index]['material_'+key] if source_materials is not None else m['0x'+key] for key in ('1d8','1e0','1e8')}
        if source_constants is not None:
            constant_errors.extend(material_inputs[key]-m['0x'+key] for key in material_inputs)
        result=prepare_spring_damping(**inputs,**{'material_'+key:value for key,value in material_inputs.items()})
        errors={key:result[key]-n['0x'+key] for key in keys}
        exact+=sum(error==0 for error in errors.values());max_error=max(max_error,*map(abs,errors.values()))
        rows.append(dict(material_index=index,reconstructed={key:result[key] for key in keys},
            native={key:n['0x'+key] for key in keys},errors=errors,affine_values=result['affine_values'],
            clamped_values=result['clamped_values'],compliance_parts=result['compliance_parts']))
    return dict(before_sha256=hashlib.sha256(raw_a).hexdigest(),after_sha256=hashlib.sha256(raw_b).hexdigest(),
        inputs=inputs,source_trace=source_trace,source_constant_count=len(constant_errors),
        source_constants_exact=sum(error==0 for error in constant_errors),
        maximum_source_constant_error=max(map(abs,constant_errors),default=None),after_f88=after_inputs['previous_or_next_f88'],
        reconstructed_carcass_temperature=temperature,native_stored_carcass_temperature=after_inputs['stored_carcass_temperature'],
        temperature_exact=temperature==after_inputs['stored_carcass_temperature'],
        exact_coefficient_count=exact,total_coefficient_count=42,maximum_absolute_error=max_error,materials=rows,
        limitations=['One UI-triggered runtime step; no embedded runtime step counter captured',
            'Dynamic counter/pressure/temperature/angular-velocity inputs are captured before the step',
            'Coefficients reconstructed from source TGM' if source_constants is not None else 'Prepared affine and per-material constants are native inputs',
            'Validates coefficient production only, not full contact force/thermal/trajectory behavior'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before',type=Path);parser.add_argument('after',type=Path);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--source-tgm',type=Path)
    args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new report path')
    report=compare(args.before,args.after,args.source_tgm);args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({key:value for key,value in report.items() if key not in ('materials','inputs','source_trace')},indent=2))
