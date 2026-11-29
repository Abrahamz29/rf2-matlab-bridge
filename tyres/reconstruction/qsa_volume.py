"""Native load→gas-volume cubic generation, ModMode99f260/ab0270.

Independent variable F is summed native contact-normal force (N), not tyre
deflection. Test records+b88/b90 below mean record offsets88/90, strideb8.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class CubicSolve:
    status: int
    coefficients: tuple | None
    reduced_rows: tuple
    pivot_rows: tuple


def solve_cubic_rows(rows):
    """Specialized ab0270 4x5 solver; second-stage tied candidates prefer row3.

    Preserve subtract(product) arithmetic; generic ab09e0's negative-add and
    tie selection are not silently substituted.
    """
    a=[list(map(float,row)) for row in rows]
    if len(a)!=4 or any(len(row)!=5 or not all(math.isfinite(v) for v in row) for row in a):raise ValueError('Finite4x5 system required')
    pivots=[]
    def result(status):return CubicSolve(status,tuple(row[4] for row in a) if status==0 else None,tuple(map(tuple,a)),tuple(pivots))
    for k in range(4):
        if k==1:
            candidate=3 if abs(a[2][1])<=abs(a[3][1]) else 2
            best=candidate if abs(a[candidate][1])>abs(a[1][1]) else 1
        else:
            best=k
            for j in range(k+1,4):
                if abs(a[best][k])<abs(a[j][k]):best=j
        pivots.append(best)
        for c in range(k,5):a[k][c],a[best][c]=a[best][c],a[k][c]
        if a[k][k]==0:return result(-1)
        reciprocal=1./a[k][k]
        for c in range(k+1,5):a[k][c]=reciprocal*a[k][c]
        for j in range(k+1,4):
            for c in range(k+1,5):a[j][c]=a[j][c]-a[k][c]*a[j][k]
    for k in range(2,-1,-1):
        for j in range(k+1,4):a[k][4]=a[k][4]-a[j][4]*a[k][j]
    return result(0)


def sum_contact_normal_force(node_state_90):
    """1409a4d50 sequential sum of all state-node+90 values, in newtons."""
    result=0.
    for value in node_state_90:
        if not math.isfinite(value):raise ValueError('Finite contact forces required')
        result=result+value
    return result


def fit_patch_volume(samples):
    """Ten native(load_N,volume_m3) test pairs for one PatchR case.

    Retains two-point quadratic fallback and four cubic interpolation rows;
    this is interpolation of native tests, not least-squares calibration.
    """
    samples=tuple(tuple(map(float,row)) for row in samples)
    if len(samples)!=10 or any(len(row)!=2 or not all(math.isfinite(v) for v in row) for row in samples):raise ValueError('Ten finite load/volume pairs required')
    first,last=samples[0],samples[9]
    fallback=(0.,0.,0.,0.)
    if first[0]<last[0]:
        quadratic=(last[1]-first[1])/(last[0]*last[0]-first[0]*first[0])
        fallback=(first[1]-quadratic*first[0]*first[0],0.,quadratic,0.)
    selected=(0,2,4,6);rows=[]
    for index in selected:
        force,volume=samples[index];square=force*force
        rows.append((1.,force,square,force*square,volume))
    solved=solve_cubic_rows(rows)
    return {'sample_indices':selected,'augmented_rows':tuple(rows),'fallback':fallback,'solve':solved,
            'patch_r10_13':solved.coefficients if solved.status==0 else fallback,
            'independent_variable':'summed contact normal force [N]','dependent_variable':'gas volume [m^3]'}


def patch_r_from_test_records(first16,last16,first_center_x,last_center_x,load_volume_samples):
    """Assemble one PatchR 16-double case from native test0/test9 summaries.

    Center sequences are the state-record +0xc0 values from each test's
    0x1a0-stride vector. The native midpoint averages indices (n-1)//2 and
    n//2. All other PatchR values are copied from test0 before correction.
    """
    first16=tuple(first16);last16=tuple(last16)
    first_center_x=tuple(first_center_x);last_center_x=tuple(last_center_x)
    if len(first16)!=16 or len(last16)!=16 or not all(map(math.isfinite,(*first16,*last16))):
        raise ValueError('Two finite 16-double PatchR source records required')
    n=len(first_center_x)
    if not n or len(last_center_x)!=n or not all(map(math.isfinite,(*first_center_x,*last_center_x))):
        raise ValueError('Equal nonempty finite Patch state center vectors required')
    lo=(n-1)//2;hi=n//2
    middle0=(first_center_x[lo]+first_center_x[hi])*0.5
    middle9=(last_center_x[lo]+last_center_x[hi])*0.5
    delta=middle9-middle0
    result=list(first16)
    if delta>0.:
        inverse=1./delta
        slope0=(last16[0]-first16[0])*inverse
        slope6=(last16[6]-first16[6])*inverse
        result[14]=slope0;result[15]=slope6
        result[0]=result[0]-middle0*slope0
        result[6]=result[6]-middle0*slope6
    volume=fit_patch_volume(load_volume_samples)
    result[10:14]=volume['patch_r10_13']
    return {'patch_r16':tuple(result),'center_pair_indices':(lo,hi),
            'middle_x0':middle0,'middle_x9':middle9,'middle_delta':delta,
            'linear_correction_applied':delta>0.,'volume_fit':volume}


@dataclass(frozen=True)
class VolumeCase:
    pressure: float
    temperature: float
    rotation: float
    coefficients: tuple


def lookup_volume_coefficients(cases,query,lookup_v0):
    """MID,Plo,Phi,Tlo,Thi,Rlo,Rhi → header8..11, additive case differences.

    Query uses native case coordinate scales; rotation is not silently squared.
    Existing header8 is preserved; only9..11 receive normalized coefficients.
    """
    cases=tuple(cases);query=tuple(query)
    if len(cases)!=7 or len(query)!=3:raise ValueError('Seven cases andP/T/R query required')
    if any(len(c.coefficients)!=4 for c in cases):raise ValueError('Four case coefficients required')
    values=(*query,lookup_v0,*(v for c in cases for v in (c.pressure,c.temperature,c.rotation,*c.coefficients)))
    if not all(math.isfinite(v) for v in values):raise ValueError('Finite case inputs required')
    base=cases[0];coefficients=list(base.coefficients);steps=[]
    if base.coefficients[0]<=0:
        return {'header8_11':(lookup_v0,0.,0.,0.),'blended':None,'normalization':None,'steps':()}
    for axis,name in enumerate(('pressure','temperature','rotation')):
        midpoint=getattr(base,name);selected=1+2*axis+int(midpoint<=query[axis]);case=cases[selected]
        fraction=None
        if case.coefficients[0]>0:
            fraction=(query[axis]-midpoint)/(getattr(case,name)-midpoint)
            coefficients=[current+(other-original)*fraction for current,other,original in zip(coefficients,case.coefficients,base.coefficients)]
        steps.append({'axis':name,'case_index':selected,'fraction':fraction,'coefficients':tuple(coefficients)})
    if coefficients[0]==0:raise ValueError('Zero blended volume normalization denominator')
    scale=lookup_v0/coefficients[0]
    return {'header8_11':(lookup_v0,*(v*scale for v in coefficients[1:])),
            'blended':tuple(coefficients),'normalization':scale,'steps':tuple(steps)}
