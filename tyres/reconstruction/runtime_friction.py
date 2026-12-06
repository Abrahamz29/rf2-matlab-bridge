"""989870 prepared pressure correction and static/kinetic coefficient mixing.

Unknown scalar producers retain native local/offset names. No guessed TGM
parameter mapping, friction clamp, or force law is introduced here.
"""
from dataclasses import dataclass
import math
try:
    from .runtime_logspeed import f32,LogSpeedResult
except ImportError:
    from runtime_logspeed import f32,LogSpeedResult


@dataclass(frozen=True)
class PressureFactor:
    x_double: float
    x_float32: float
    conversion_input: float
    signed_bin: int
    unsigned_bin: int
    branch: str
    float32_stages: tuple
    factor: float


class PreparedPressureCoefficients(tuple):
    """Immutable pressure curves rounded once to their native float32 lanes."""
    __slots__ = ()

    def __new__(cls, coefficients):
        rows = tuple(tuple(f32(value) for value in row) for row in coefficients)
        if len(rows) != 7 or any(len(row) != 4 or not all(map(math.isfinite, row)) for row in rows):
            raise ValueError('Seven finite float32 cubic rows required')
        return super().__new__(cls, rows)


def pressure_factor(*,effective_load,material_50,runtime_7c8,runtime_7cc,runtime_7d0,coefficients,
                    rounding_mode='nearest_even'):
    """Seven runtime758 float32 cubic blocks; default MXCSR CVTSD2SI semantics.

    Unsupported rounding modes and nonfinite inputs fail explicitly. Out-of-
    int32 finite conversions yield native indefinite INT_MIN, hence fallback.
    """
    if rounding_mode!='nearest_even':raise NotImplementedError('Only native default nearest-even MXCSR mode modeled')
    values=(effective_load,material_50,runtime_7c8,runtime_7cc,runtime_7d0)
    if not all(map(math.isfinite,values)):raise ValueError('Finite prepared pressure inputs required')
    rows = (coefficients if isinstance(coefficients, PreparedPressureCoefficients)
            else PreparedPressureCoefficients(coefficients))
    x=effective_load*2.*material_50;xf=f32(x)
    conversion=f32(runtime_7c8)*x
    if not math.isfinite(conversion) or not math.isfinite(xf):raise ValueError('Nonfinite pressure conversion domain')
    rounded=round(conversion)
    signed=rounded if -0x80000000<=rounded<=0x7fffffff else -0x80000000
    unsigned=signed&0xffffffff;stages=[]
    if unsigned<7:
        c0,c1,c2,c3=rows[unsigned]
        p=f32(xf*c0);stages.append(p)
        p=f32(p+c1);stages.append(p)
        p=f32(p*xf);stages.append(p)
        p=f32(p+c2);stages.append(p)
        p=f32(p*xf);stages.append(p)
        p=f32(p+c3);stages.append(p)
        branch='cubic'
    else:
        denominator=f32(xf+f32(runtime_7d0));stages.append(denominator)
        if denominator==0:raise ValueError('Zero native pressure fallback denominator')
        p=f32(f32(runtime_7cc)/denominator);stages.append(p);branch='rational'
    if not math.isfinite(p):raise ValueError('Nonfinite native pressure factor')
    return PressureFactor(x,xf,conversion,signed,unsigned,branch,tuple(stages),p)


@dataclass(frozen=True)
class CurveResult:
    branch: str
    displacement: float
    square: float
    value: float


def prepared_curve(block,x):
    """Nine USED f64 values in native0x60-byte blocks838/898/8f8/958."""
    block=tuple(block)
    if len(block)!=9 or not all(map(math.isfinite,(*block,x))):raise ValueError('Nine finite curve doubles and query required')
    split,lx,ly,lc2,lc3,hx,hy,hc2,hc3=block
    if x>=split:
        if not x<hx:return CurveResult('high_constant',0.,0.,hy)
        t=x-hx;c2=hc2;c3=hc3;y=hy;branch='high_cubic'
    else:
        if not lx<x:return CurveResult('low_constant',0.,0.,ly)
        t=x-lx;c2=lc2;c3=lc3;y=ly;branch='low_cubic'
    square=t*t
    return CurveResult(branch,t,square,(t*c3+c2)*square+y)


def mix_coefficients(*,log_coordinate,mixed_temperature,curve838,curve898,curve8f8,curve958,
                     prepared_B,pressure,local_1748,local_17f0,local_1640,local_15e0,
                     terrain14,terrain18,terrain1c,surface_static,surface_kinetic):
    """Connect proven log-speed result to four exact prepared curve blocks.

    log_coordinate accepts LogSpeedResult or its explicit scalar coordinate.
    Surface scalars must already include native surface-index interpolation.
    """
    coordinate=log_coordinate.coordinate if isinstance(log_coordinate,LogSpeedResult) else log_coordinate
    factor=pressure.factor if isinstance(pressure,PressureFactor) else pressure
    scalars=(coordinate,mixed_temperature,prepared_B,factor,local_1748,local_17f0,local_1640,local_15e0,
             terrain14,terrain18,terrain1c,surface_static,surface_kinetic)
    if not all(map(math.isfinite,scalars)):raise ValueError('Finite prepared mixing scalars required')
    S=prepared_curve(curve838,mixed_temperature);K=prepared_curve(curve898,coordinate)
    C=prepared_curve(curve8f8,coordinate);D=prepared_curve(curve958,coordinate)
    G=prepared_B*factor;base=local_1748*G*S.value
    terms=(f32(terrain18)*local_1640*C.value,f32(terrain14)*K.value*local_17f0,
           local_15e0*D.value*f32(terrain1c))
    mix=(terms[0]+terms[1]+terms[2])*G-base
    static=surface_static*mix+base;kinetic=surface_kinetic*mix+base
    if not all(map(math.isfinite,(G,base,mix,static,kinetic))):raise ValueError('Nonfinite coefficient arithmetic')
    return {'log_coordinate':coordinate,'curves':{'838':S,'898':K,'8f8':C,'958':D},'pressure_adjusted_G':G,
            'base':base,'mix_terms':terms,'mix':mix,'mu_static':static,'mu_kinetic':kinetic,
            'status':'prepared coefficient mixing; upstream producer semantics and full contact model remain external'}
