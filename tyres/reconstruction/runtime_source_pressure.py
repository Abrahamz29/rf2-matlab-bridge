"""Native pressure-table initialization0b3f50/4210/50d0/52b0.

Uses the reconstructed Gaussian solver, not a fitted Hermite substitute.
The power primitive is injectable; default Python libm is not a native CRT
bit-parity guarantee.
"""
import math
from dataclasses import asdict
from .gaussian_solver import solve_augmented
from .runtime_logspeed import f32
from .tgm_input import strict_numbers


def cubic_segment(x0,y0,slope0,x1,y1,slope1):
    rows=((x0*x0*x0,x0*x0,x0,1.,y0),((x0*3.)*x0,x0*2.,1.,0.,slope0),
          (x1*x1*x1,x1*x1,x1,1.,y1),((x1*3.)*x1,x1*2.,1.,0.,slope1))
    solved=solve_augmented(rows)
    if solved.status==0:coefficients=tuple(f32(v) for v in solved.solution)
    else:
        if x1==x0:raise ValueError('Degenerate native linear fallback denominator')
        slope=(y1-y0)/(x1-x0)
        coefficients=(0.,0.,f32(slope),f32(y0-slope*x0))
    return dict(inputs=(x0,y0,slope0,x1,y1,slope1),matrix=rows,solver=asdict(solved),coefficients=coefficients)


def rational_tail(x,y,slope):
    d=(slope*2.)*x+y
    discriminant=d*d-(((x*slope)*x+x*y)*slope)*4.
    offset=None
    if discriminant>=0 and slope!=0:
        candidate=(math.sqrt(discriminant)+d)*(1./(slope*-2.))
        if candidate>=0:offset=candidate
    if offset is None:
        return dict(branch='constant_limit',discriminant=discriminant,numerator=f32(y*1.7014117331926443e38),offset=f32(1.7014117331926443e38))
    return dict(branch='rational',discriminant=discriminant,numerator=f32(offset*y+x*y),offset=f32(offset))


def _assemble(step,segments):
    tail=rational_tail(*segments[-1]['inputs'][3:])
    return dict(coefficients=tuple(row['coefficients'] for row in segments),
                runtime_7c8=f32(1./step),runtime_7cc=tail['numerator'],runtime_7d0=tail['offset'],
                step=step,segments=segments,tail=tail)


def pressure_power(exponent,offset,maximum,normalize,*,pow_primitive=math.pow):
    if not all(math.isfinite(v) for v in (exponent,offset,maximum)) or offset<=0 or maximum<=0:
        raise ValueError('Finite positive pressure offset/range required offline')
    if type(normalize) is not bool:raise ValueError('Explicit normalization flag required')
    step=maximum*0.15384615384615385
    y=pow_primitive(offset,exponent);scale=1./y if normalize else 1.
    slope=((pow_primitive(offset*1.001,exponent)-pow_primitive(offset*.999,exponent))/(offset*.002))*scale
    y=y*scale;x=0.;h=step*.001;segments=[]
    for i in range(7):
        next_x=(float(i)+.5)*step;argument=next_x+offset
        next_y=pow_primitive(argument,exponent)*scale
        next_slope=((pow_primitive(argument+h,exponent)-pow_primitive(argument-h,exponent))*scale)*(1./(h*2.))
        if i==0:
            limit=abs((next_y-y)/(next_x-x))*2.
            slope=min(limit,max(-limit,slope))
        segments.append(cubic_segment(x,y,slope,next_x,next_y,next_slope))
        x,y,slope=next_x,next_y,next_slope
    result=_assemble(step,segments)
    result.update(mode='power',normalization_scale=scale,power_primitive='caller-injected' if pow_primitive is not math.pow else 'Python math.pow; native CRT parity not assumed')
    return result


def pressure_table(step,first_slope,last_slope,entries):
    entries=tuple(entries)
    if len(entries)!=8 or not all(math.isfinite(v) for v in (*entries,step,first_slope,last_slope)) or step<=0:
        raise ValueError('Eight finite entries and positive table step required')
    half_inverse=(1./step)*.5
    slopes=tuple((entries[i+2]-entries[i])*half_inverse for i in range(6))+(last_slope,)
    segments=[];x=0.;y=entries[0];slope=first_slope
    for i in range(7):
        next_x=(float(i)+.5)*step
        segments.append(cubic_segment(x,y,slope,next_x,entries[i+1],slopes[i]))
        x,y,slope=next_x,entries[i+1],slopes[i]
    result=_assemble(step,segments);result['mode']='table';return result


def pressure_from_tgm(model,*,pow_primitive=math.pow):
    model.require_valid()
    power=(-.075,5000.,500000.,1.)
    params=(75000.,0.,0.);entries=(1.,)*8;table_mode=False;assignments=[]
    for section in model.sections:
        if section.name!='Realtime':continue
        for field in section.assignments:
            if field.key=='RubberPressureSensitivityPower':power=strict_numbers(field.raw_value,4)
            elif field.key=='RubberPressureSensitivityTableParams':params=strict_numbers(field.raw_value,3);table_mode=True
            elif field.key=='RubberPressureSensitivityTableEntries':entries=strict_numbers(field.raw_value,8)
            else:continue
            assignments.append(dict(line=field.line,key=field.key,raw_value=field.raw_value))
    if table_mode:result=pressure_table(*params,entries)
    else:
        if power[3] not in (0.,1.):raise ValueError('Only explicit boolean source normalization admitted')
        result=pressure_power(*power[:3],bool(power[3]),pow_primitive=pow_primitive)
    result.update(source_sha256=model.sha256,assignments=assignments)
    return result
