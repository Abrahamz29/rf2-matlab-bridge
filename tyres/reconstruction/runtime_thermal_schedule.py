"""9ac770 fixed-point sector heat schedule before contact processing."""
import math


def thermal_sector_schedule(phase, dt, sector_cells, *, rounding_policy='nearest_even'):
    if type(phase) is not int or not 0<=phase<=0xffffffff:
        raise ValueError('uint32 thermal phase required')
    if rounding_policy!='nearest_even':raise NotImplementedError('Explicit nearest-even policy required')
    if not math.isfinite(dt) or dt<0:raise ValueError('Finite nonnegative timestep required')
    cells=tuple(map(tuple,sector_cells))
    if len(cells)!=8 or any(len(row)!=10 or any(type(c) is not int or not 0<=c<72 for c in row) for row in cells):
        raise ValueError('Eight ten-cell sector lists including boundary required')
    increment=round(dt*98304000.)
    # Bound offline work; unsigned overflow and multi-second pathological steps
    # are not silently interpreted as physical thermal integration.
    if not 0<=increment<=0x7ffff:raise ValueError('Thermal increment outside admitted one-cycle domain')
    start=phase&0x7ffff;current=start;target=current+increment;selected=[]
    while target-current>0xffff:
        current+=0x10000;selected.append((current>>16)&7)
    if current>>16!=target>>16:selected.append((target>>16)&7)
    return dict(initial_phase=start,increment=increment,final_phase=target,
                selected_sectors=tuple(selected),affected_cells=tuple(sorted({cell for s in selected for cell in cells[s]})),
                limitation='Selection only; 98d510 sector heat update is not emulated')
