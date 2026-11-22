"""14098d510 removed tread mass, first moments and diagonal inertia.

This is the removed-material contribution, not total tyre mass or inertia.
All seven outputs reset on entry. Explicit native center sin/cos pairs avoid
silently replacing the runtime table with host-library trigonometry.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class SectorMassResult:
    fields_18_48: tuple
    contributions: tuple

    @property
    def removed_mass(self):
        return self.fields_18_48[0]


def sector_removed_mass(cells, materials, remaining_thickness, center_pairs):
    """cells10 includes ignored boundary; materials7 are tread regions1..7.

remaining_thickness is72x7. center_pairs is72x2 (sin,cos), native global
141645b50+cell*48. Material keys68/a0/a8/b0 are explicit native doubles.
No positivity clamp: native signed differences are retained. Finite/shape
checks are offline admission constraints, not observed native error handling.
    """
    if len(cells)!=10 or len(set(cells))!=10 or any(type(c) is not int or not 0<=c<72 for c in cells):
        raise ValueError('Ten distinct bounded sector cell indices required')
    if len(materials)!=7 or len(remaining_thickness)!=72 or any(len(row)!=7 for row in remaining_thickness):
        raise ValueError('Seven materials and72x7 remaining thicknesses required')
    if len(center_pairs)!=72 or any(len(row)!=2 for row in center_pairs):
        raise ValueError('Explicit72 center sin/cos pairs required')
    scalars=[v for row in remaining_thickness for v in row]+[v for row in center_pairs for v in row]
    scalars += [mat[k] for mat in materials for k in ('68','a0','a8','b0')]
    if not all(map(math.isfinite,scalars)):raise ValueError('Finite mass inputs required')
    fields=[0.]*7;trace=[]
    for cell in cells[:9]:
        sine,cosine=center_pairs[cell]
        for m,mat in enumerate(materials):
            x=mat['a8'];y=mat['b0']*sine;z=mat['b0']*cosine
            removed=(mat['68']-remaining_thickness[cell][m])*mat['a0']
            mx=x*removed;my=y*removed;mz=z*removed
            xx=x*mx;yy=y*my;zz=z*mz
            values=(removed,mx,my,mz,zz+yy,zz+xx,yy+xx)
            for i,value in enumerate(values):fields[i]=value+fields[i]
            trace.append(dict(cell=cell,material_index=m+1,removed_mass=removed,
                              position=(x,y,z),first_moment=(mx,my,mz),
                              diagonal_inertia=values[4:]))
    if not all(map(math.isfinite,fields)):raise ValueError('Nonfinite sector mass result')
    return SectorMassResult(tuple(fields),tuple(trace))
