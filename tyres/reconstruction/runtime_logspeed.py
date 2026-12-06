"""989870 mixed float32 table log-speed plus prepared WLF coordinate shift.

No standard-library log approximation is substituted for native sixteen cubics.
Temperature inputs retain their native scale (Kelvin); velocity is m/s. Output
is the native contact+100 coordinate; it is not named log10 or a friction value.
"""
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import struct

TABLE_SHA256='0fe3fcefd5757cbafb2bab9f98e644155c520e1656b5126c67bd5b84761e01c5'


def f32(value):
    try:return struct.unpack('<f',struct.pack('<f',value))[0]
    except OverflowError:raise ValueError('Float32 overflow outside admitted log-speed domain') from None


class PreparedLogSpeedTable(tuple):
    """Immutable, verified float32 coefficients for the sixteen cubics."""
    __slots__ = ()

    def __new__(cls, values):
        table = tuple(values)
        if len(table) != 64 or not all(math.isfinite(v) and f32(v) == v for v in table):
            raise ValueError('64 exact finite float32 coefficients required')
        return super().__new__(cls, table)


def load_native_table(path=None):
    path=Path(path) if path is not None else Path(__file__).resolve().parents[2]/'references/rf2-reconstruction/runtime-logspeed-table.json'
    data=json.loads(path.read_text());words=tuple(int(word,16) for word in data['float32_words'])
    if len(words)!=64:raise ValueError('Native table requires64 float32 words')
    raw=struct.pack('<64I',*words)
    if hashlib.sha256(raw).hexdigest()!=TABLE_SHA256:raise ValueError('Native log-speed table identity mismatch')
    return PreparedLogSpeedTable(struct.unpack('<64f',raw))


@dataclass(frozen=True)
class LogSpeedResult:
    speed_squared_double: float
    speed_squared_float32: float
    speed_word: int
    mantissa_word: int
    mantissa: float
    segment: int
    exponent: int
    coefficients: tuple
    float32_stages: tuple
    log_speed: float
    mixed_temperature: float
    temperature_delta: float
    shift: float
    coordinate: float


def log_speed_coordinate(velocity0,velocity1,*,contact_temperature,terrain_temperature,
                         temperature_mix,reference_temperature,shift_numerator,shift_denominator,table=None):
    """Prepared runtime+7d8/+800/+808/+810, no temperature/mix clamp added.

    shift_numerator/denominator correspond to prepared native WLF fields,
    not raw source WLFParameters. Float32 arithmetic uses individual rounded
    multiply/add stages; FMA must not replace them.
    """
    values=(velocity0,velocity1,contact_temperature,terrain_temperature,temperature_mix,reference_temperature,shift_numerator,shift_denominator)
    if not all(map(math.isfinite,values)):raise ValueError('Finite prepared inputs required')
    if table is None:
        table=load_native_table()
    elif not isinstance(table,PreparedLogSpeedTable):
        table=PreparedLogSpeedTable(table)
    squared=(velocity0*velocity0+1.1754943508222875e-38)+velocity1*velocity1
    quantized=f32(squared)
    if not math.isfinite(quantized) or quantized<=0:raise ValueError('Positive finite float32 speed-squared required')
    word=struct.unpack('<I',struct.pack('<f',quantized))[0]
    mantissa_word=(word&0x7fffff)|0x3f800000
    mantissa=struct.unpack('<f',struct.pack('<I',mantissa_word))[0]
    segment=((mantissa_word>>17)&0x3c)//4
    exponent_word=((word&0x7f800000)-0x3f000001)&0xffffffff
    signed=exponent_word if exponent_word<0x80000000 else exponent_word-0x100000000
    exponent=signed>>23
    coefficients=table[segment*4:segment*4+4];c0,c1,c2,c3=coefficients
    stages=[]
    p=f32(mantissa*c3);stages.append(p)
    p=f32(p+c2);stages.append(p)
    p=f32(p*mantissa);stages.append(p)
    p=f32(p+c1);stages.append(p)
    p=f32(p*mantissa);stages.append(p)
    p=f32(p+c0);stages.append(p)
    logarithm=(float(p)+float(exponent))*0.34657359027997264
    mixed=(terrain_temperature-contact_temperature)*temperature_mix+contact_temperature
    delta=mixed-reference_temperature
    denominator=delta+shift_denominator
    if denominator==0:raise ValueError('Native WLF denominator is zero; exceptional path not emulated')
    shift=(delta*shift_numerator)/denominator
    coordinate=logarithm+shift
    if not math.isfinite(coordinate):raise ValueError('Nonfinite log-speed/WLF coordinate')
    return LogSpeedResult(squared,quantized,word,mantissa_word,mantissa,segment,exponent,coefficients,tuple(stages),logarithm,mixed,delta,shift,coordinate)
