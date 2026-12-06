/* runtime_force_feedback.py and runtime_contact_torque_tail.py, ordered double
 * arithmetic. Compile without contraction, fast-math or reassociation. */
#include "rf2_runtime_force_tail.h"
#include <math.h>
#include <string.h>

static int finite_values(const double *v, int n) {
    if (!v) return 0;
    for (int i=0;i<n;++i) if (!isfinite(v[i])) return 0;
    return 1;
}
static int valid_acc(const rf2_force_tail_accumulator *a) {
    return a && isfinite(a->load) && isfinite(a->damped_load)
        && finite_values(a->normal_torque,3);
}
int rf2_rt_force_tail_add(rf2_force_tail_accumulator *acc,
    int has_normal, double load, double damped, int increments_f88,
    int include_torque, double auxiliary, const double normal[3],
    const double anchor[3], const double center[3]) {
    if (!valid_acc(acc) || (has_normal!=0 && has_normal!=1)
        || (increments_f88!=0 && increments_f88!=1)
        || (include_torque!=0 && include_torque!=1)
        || (has_normal && (!isfinite(load) || !isfinite(damped)))
        || (increments_f88 && acc->f88==UINT32_MAX)
        || (include_torque && (!isfinite(auxiliary) || !finite_values(normal,3)
            || !finite_values(anchor,3) || !finite_values(center,3)))) return -1;
    rf2_force_tail_accumulator r=*acc;
    if (has_normal) {
        r.load=load+r.load;
        r.damped_load=damped+r.damped_load;
    }
    r.f88+=(uint32_t)increments_f88;
    if (include_torque) {
        double x=anchor[0]-center[0], y=anchor[1]-center[1], z=anchor[2]-center[2];
        double nx=auxiliary*normal[0], ny=auxiliary*normal[1], nz=auxiliary*normal[2];
        double increment[3]={nz*y-ny*z,nx*z-nz*x,ny*x-nx*y};
        if (!finite_values(increment,3)) return -2;
        for (int i=0;i<3;++i) r.normal_torque[i]=r.normal_torque[i]+increment[i];
    }
    if (!valid_acc(&r)) return -2;
    *acc=r;
    return 0;
}
int rf2_rt_force_tail_finish(const rf2_force_tail_accumulator *acc,
    const double o[9], const double initial_force[3], const double force[3],
    const double torque[3], const double axis[3], rf2_force_tail_result *out) {
    if (!out || !valid_acc(acc) || !finite_values(o,9)
        || !finite_values(initial_force,3) || !finite_values(force,3)
        || !finite_values(torque,3) || !finite_values(axis,3)) return -1;
    rf2_force_tail_result r;
    memset(&r,0,sizeof(r));
    r.f88=acc->f88;r.load=acc->load;r.damped_load=acc->damped_load;
    double x=force[0]-initial_force[0], y=force[1]-initial_force[1], z=force[2]-initial_force[2];
    r.axial_force=(y*o[3]+x*o[0])+z*o[6];
    r.third_force=(x*o[2]+y*o[5])+z*o[8];
    for (int i=0;i<3;++i) r.normal_torque[i]=acc->normal_torque[i];
    r.axial_normal_torque=(r.normal_torque[0]*axis[0]+axis[1]*r.normal_torque[1])+axis[2]*r.normal_torque[2];
    for (int i=0;i<3;++i) r.torque_after_tail[i]=torque[i]-r.axial_normal_torque*axis[i];
    if (!isfinite(r.axial_force) || !isfinite(r.third_force)
        || !isfinite(r.axial_normal_torque) || !finite_values(r.torque_after_tail,3)) return -2;
    *out=r;
    return 0;
}
