"""Exact six-double material interpolation from Dedicated0x140091f50.

No density/modulus constitutive law is inferred: property columns retain their
source order. Axis search/extrapolation is shared with0x140093cd0.
"""
from dataclasses import dataclass
import math
try:
    from .lookup_runtime import Axis
except ImportError:
    from lookup_runtime import Axis


def native_material_table(rows):
    """Native bulk/tread/ply constructor extrapolation flags (0b18c0/9a6550).

    General MaterialTable defaults remain the explicitly clamped offline API.
    Native-source callers use linear extrapolation bounded by float32 max.
    """
    limit=3.4028234663852886e38
    return MaterialTable(rows,low_scale=1.,low_min=-limit,high_scale=1.,high_max=limit)


@dataclass(frozen=True)
class MaterialSample:
    values: tuple
    interval: int
    fraction: float


class MaterialTable:
    def __init__(self,rows,*,low_scale=1.0,low_min=0.0,high_scale=1.0,high_max=1.0):
        """Rows are(temperature, six source properties).

        Extrapolation options are native axis parameters, not a material-law
        approximation. Defaults explicitly select clamped interpolation.
        """
        self.rows=tuple(tuple(float(v) for v in row) for row in rows)
        if any(len(row)!=7 or not all(math.isfinite(v) for v in row) for row in self.rows):
            raise ValueError('Each material row must contain7 finite values')
        self.axis=Axis(tuple(row[0] for row in self.rows),low_scale,low_min,high_scale,high_max) if self.rows else None

    def sample(self,temperature):
        if not math.isfinite(temperature):raise ValueError('Finite material temperature required')
        if self.axis is None:return MaterialSample((0.,)*6,-2,0.)
        index,fraction=self.axis.interval(temperature)
        if index<0:return MaterialSample(self.rows[0][1:],index,fraction)
        a=self.rows[index][1:];b=self.rows[index+1][1:]
        return MaterialSample(tuple((bv-av)*fraction+av for av,bv in zip(a,b)),index,fraction)

    def reference_and_current(self,temperature):
        """0x1404f0350 evaluates identical material table at298.15K and state+0x60."""
        return self.sample(298.15),self.sample(temperature)
