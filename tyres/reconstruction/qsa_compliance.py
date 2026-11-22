"""Observed matrix assignments in ModMode automated tests 0..4, 14099f260.

Inputs are outputs of the native ring-center/rotation observers, not arbitrary
node averages. Initial matrix is explicit until its initialization is evidenced.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class RingObservation:
    center: tuple
    rotation: tuple


PACKED_INVERSE_INDICES = (0,3,7,8,10,11,18,21,25,26,28,29)


def compliance_from_tests(initial_matrix, total_mass, baseline, force_x, torque_x, force_y, torque_y):
    """Native row-major layout: load-test rows, response-component columns.

Only X center/rotation subtract baseline. Y/Z responses are used directly.
Z-load rows are generated from Y rows using native sign/permutation symmetry.
No generic finite-difference or reciprocal-symmetry correction is applied.
"""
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
    matrix[0][0]=(force_x.center[0]-baseline.center[0])*inv_force
    matrix[0][3]=(force_x.rotation[0]-baseline.rotation[0])*inv_force
    matrix[3][0]=(torque_x.center[0]-baseline.center[0])*inv_torque
    matrix[3][3]=(torque_x.rotation[0]-baseline.rotation[0])*inv_torque
    for row,observation,scale in ((1,force_y,inv_force),(4,torque_y,inv_torque)):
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


def pack_inverse_header(inverse):
    """Lookup header doubles12..23 from the native inverse row-major storage."""
    if len(inverse)!=6 or any(len(row)!=6 for row in inverse):raise ValueError('6x6 inverse required')
    flat=[x for row in inverse for x in row]
    if not all(math.isfinite(x) for x in flat):raise ValueError('Finite inverse required')
    return [flat[i] for i in PACKED_INVERSE_INDICES]
