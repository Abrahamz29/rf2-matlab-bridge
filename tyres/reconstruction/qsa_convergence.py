"""ModMode completion/progress metric from0x1409a46b0 and0x1409a44c0.

The scalar is a convergence score, not elapsed-time completion or an independent
proof that the structural model is physically valid. No force recomputation.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class CompletionMetric:
    active_force_sum: float
    scaled_force_sum: float
    maximum_force_norm: float
    mean_force_norm: float
    combined_error: float
    threshold: float
    progress_percent: float
    complete: bool
    full_state_count: int
    axisymmetric: bool


def native_total_mass(masses):
    """9a59b0: left-associative binary64 sum in node-record order.

    Modern Python's built-in sum compensates floating-point error and can
    produce a different cached QSA TotalMass from the same node masses.
    """
    total = 0.0
    for mass in masses:
        total = total + mass
    return total


def completion_metric(forces,*,total_mass,full_state_count,section_count=1,axisymmetric=False):
    """forces are active nodes: one sector for axisym, all states otherwise.

    Native axisym multiplies SUM by section_count; MAX remains unscaled.
    Both modes divide the scaled sum by the FULL allocated state count.
    Caller must supply complete active state forces in native traversal order.
    """
    values=tuple(tuple(float(v) for v in row) for row in forces)
    if any(len(row)!=3 or not all(math.isfinite(v) for v in row) for row in values):raise ValueError('Finite force3-vectors required')
    if not isinstance(full_state_count,int) or full_state_count<1:raise ValueError('Positive full_state_count required')
    if not isinstance(section_count,int) or section_count<1:raise ValueError('Positive section_count required')
    if not math.isfinite(total_mass) or total_mass<0:raise ValueError('Nonnegative finite total mass required')
    expected=len(values)*section_count if axisymmetric else len(values)
    if full_state_count!=expected:raise ValueError('Active forces do not cover the declared full state count')
    summed=0.0;maximum=0.0
    for x,y,z in values:
        norm=math.sqrt((x*x+y*y)+z*z)
        if not math.isfinite(norm):raise ValueError('Force norm overflow')
        if maximum<=norm:maximum=norm
        summed=summed+norm
    scaled=summed*section_count if axisymmetric else summed
    mean=scaled/full_state_count
    error=maximum+mean
    threshold=(total_mass+8.0)*(1e-5 if axisymmetric else .001)
    complete=error<=threshold
    progress=100.0 if complete else math.sqrt(threshold/error)*100.0
    return CompletionMetric(summed,scaled,maximum,mean,error,threshold,progress,complete,full_state_count,axisymmetric)
