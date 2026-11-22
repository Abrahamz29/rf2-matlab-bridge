"""Bounded named Auto-QSA globals; no scans or target calls."""
import math,struct
FIELDS=(('previous_mean',0x4d1bfb0,'<d'),('previous_previous_mean',0x4d1bfb8,'<d'),
        ('reference_mean',0x4d1bfc0,'<d'),('counter',0x4d1bfc8,'<I'),('stagnant_samples',0x4d1bfd0,'<I'))

def read_automatic_history(read,*,module_base,image_size,controller):
    values={}
    for name,rva,fmt in FIELDS:
        size=struct.calcsize(fmt)
        if not 0<=rva<=image_size-size:raise ValueError('Named adaptive global outside verified module: '+name)
        raw=read(module_base+rva,size,'Auto-QSA global '+name)
        if len(raw)!=size:raise ValueError('Partial named adaptive global read')
        value=struct.unpack(fmt,raw)[0]
        if fmt=='<d' and not math.isfinite(value):raise ValueError('Nonfinite adaptive history')
        values[name]=value
    raw=read(controller+0x169c,4,'Auto-QSA display frame counter')
    if len(raw)!=4:raise ValueError('Partial display counter read')
    return dict(adaptive_history=values,display_counter=struct.unpack('<I',raw)[0],
        rounding_policy='unknown; MXCSR not captured')
