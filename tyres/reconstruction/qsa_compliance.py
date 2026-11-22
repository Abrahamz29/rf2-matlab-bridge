"""Observed matrix assignments in ModMode automated tests 0..4, 14099f260.

Inputs are outputs of the native ring-center/rotation observers, not arbitrary
node averages. Native reset 1409ac190 initializes the matrix to identity.
"""
from dataclasses import dataclass
import math
try:
    from .gaussian_solver import solve_augmented
except ImportError:
    from gaussian_solver import solve_augmented


@dataclass(frozen=True)
class RingObservation:
    center: tuple
    rotation: tuple


PACKED_INVERSE_INDICES = (0,3,7,8,10,11,18,21,25,26,28,29)


def initial_compliance():
    """Native reset 1409ac190: identity, not an all-zero matrix."""
    return [[float(r==c) for c in range(6)] for r in range(6)]


def compliance_from_tests(initial_matrix, total_mass, baseline, force_x, torque_x, force_y, torque_y, *, through_test=4):
    """Native row-major layout: load-test rows, response-component columns.

Only X center/rotation subtract baseline. Y/Z responses are used directly.
Z-load rows are generated from Y rows using native sign/permutation symmetry.
No generic finite-difference or reciprocal-symmetry correction is applied.
"""
    if through_test not in (0,1,2,3,4):raise ValueError('Test stage must be0..4')
    if len(initial_matrix)!=6 or any(len(row)!=6 for row in initial_matrix):
        raise ValueError('Explicit 6x6 initial matrix required')
    matrix=[[float(x) for x in row] for row in initial_matrix]
    if not math.isfinite(total_mass) or total_mass<=0 or any(not math.isfinite(x) for row in matrix for x in row):
        raise ValueError('Positive finite mass and finite matrix required')
    for observation in (baseline,force_x,torque_x,force_y,torque_y):
        if len(observation.center)!=3 or len(observation.rotation)!=3 or not all(math.isfinite(x) for x in (*observation.center,*observation.rotation)):
            raise ValueError('Finite three-component center and rotation required')
    force=total_mass*40.0;torque=total_mass*12.5
    inv_force=1.0/force;inv_torque=1.0/torque
    if through_test>=1:
        matrix[0][0]=(force_x.center[0]-baseline.center[0])*inv_force
        matrix[0][3]=(force_x.rotation[0]-baseline.rotation[0])*inv_force
    if through_test>=2:
        matrix[3][0]=(torque_x.center[0]-baseline.center[0])*inv_torque
        matrix[3][3]=(torque_x.rotation[0]-baseline.rotation[0])*inv_torque
    for stage,row,observation,scale in ((3,1,force_y,inv_force),(4,4,torque_y,inv_torque)):
        if through_test<stage:continue
        matrix[row][1]=scale*observation.center[1]
        matrix[row][2]=scale*observation.center[2]
        matrix[row][4]=scale*observation.rotation[1]
        matrix[row][5]=scale*observation.rotation[2]
        matrix[row+1][1]=-matrix[row][2]
        matrix[row+1][2]=matrix[row][1]
        matrix[row+1][4]=-(scale*observation.rotation[2])
        matrix[row+1][5]=matrix[row][4]
    return {'matrix':matrix,'test_force':force,'test_torque':torque,
            'layout':'native load-test rows; center_x,y,z,rotation_x,y,z columns',
            'initialization':'caller supplied; unassigned slots preserved'}


def structural_reduction_history(total_mass, observations):
    """Four observed matrix updates and six solves after each test.

    Observations must contain baseline,Fx,Mx,Fy,My in that order. Geometry
    equilibrium and measurement extraction remain the caller's responsibility.
    """
    if len(observations)!=5:raise ValueError('Five native ring observations required')
    history=[]
    for stage in range(1,5):
        step=compliance_from_tests(initial_compliance(),total_mass,*observations,through_test=stage)
        step.update(test=stage,initialization='native reset identity',reduction=invert_compliance(step['matrix']))
        history.append(step)
    return history


def pack_inverse_header(inverse):
    """Lookup header doubles12..23 from the native inverse row-major storage."""
    if len(inverse)!=6 or any(len(row)!=6 for row in inverse):raise ValueError('6x6 inverse required')
    flat=[x for row in inverse for x in row]
    if not all(math.isfinite(x) for x in flat):raise ValueError('Finite inverse required')
    return [flat[i] for i in PACKED_INVERSE_INDICES]


def invert_compliance(matrix):
    """Six native solves C*v=e_i; fail explicitly instead of keeping stale output.

    Native only writes a solution column when its solve returns zero. Its
    unsuccessful-column initialization is not established. This offline API
    therefore returns no purported inverse on failure, while retaining traces.
    """
    if len(matrix)!=6 or any(len(row)!=6 for row in matrix):raise ValueError('6x6 compliance required')
    traces=[]
    inverse=[[0.0]*6 for _ in range(6)]
    for column in range(6):
        result=solve_augmented([list(row)+[float(index==column)] for index,row in enumerate(matrix)])
        traces.append(result)
        if result.status!=0:
            return {'status':'singular','failed_column':column,'inverse':None,
                    'header12_23':None,'solves':traces}
        for row in range(6):inverse[row][column]=result.solution[row]
    residual=[[sum(matrix[r][k]*inverse[k][c] for k in range(6))-float(r==c)
               for c in range(6)] for r in range(6)]
    return {'status':'solved','failed_column':None,'inverse':inverse,
            'header12_23':pack_inverse_header(inverse),'solves':traces,
            'diagnostic_max_identity_residual':max(abs(x) for row in residual for x in row)}


def inverse_entries_from_header(header):
    """Recover only stored entries; None marks the 24 unspecified inverse slots."""
    if len(header)!=24 or not all(math.isfinite(x) for x in header):raise ValueError('24 finite header doubles required')
    matrix=[[None]*6 for _ in range(6)]
    for index,value in zip(PACKED_INVERSE_INDICES,header[12:24]):
        matrix[index//6][index%6]=value
    return matrix
