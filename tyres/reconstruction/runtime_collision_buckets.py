"""98f150 six terrain-row buckets, retained ASM990990..990a60.

Consumes aaac90's ordered segment indices and runtime df8 records (six doubles:
start xyz, end xyz). Broadphase discovery itself remains an explicit input.
"""
import math


def segment_row_buckets(segments,ordered_indices,*,row_origin_z,inverse_spacing):
    if not math.isfinite(row_origin_z) or not math.isfinite(inverse_spacing) or inverse_spacing<=0:
        raise ValueError('Finite origin and positive inverse spacing required')
    buckets=[[] for _ in range(6)]
    for index in ordered_indices:
        if type(index) is not int or not 0<=index<len(segments):raise ValueError('Invalid prepared segment index')
        segment=segments[index]
        if len(segment)!=6 or not all(map(math.isfinite,segment)):raise ValueError('Finite six-double segment required')
        a,b=segment[2],segment[5]
        lo=max(0.,(min(a,b)-row_origin_z)*inverse_spacing)
        hi=(max(a,b)-row_origin_z)*inverse_spacing
        # Native CVTTSD2SI truncates toward zero. Reject its invalid/overflow
        # integer-indefinite domain rather than converting it into an index.
        if not math.isfinite(lo) or not math.isfinite(hi) or not 0<=lo<2147483648 or not -2147483649<hi<2147483648:
            raise ValueError('Native finite signed-int conversion domain required')
        first=math.trunc(lo);last=min(math.trunc(hi),5)
        for row in range(first,last+1):buckets[row].append(index)
    return tuple(tuple(row) for row in buckets)
