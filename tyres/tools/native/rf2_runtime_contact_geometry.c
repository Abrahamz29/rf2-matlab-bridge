/* Ordered arithmetic from runtime_contact_geometry.py and
   runtime_contact_load.normal_contact_load. No collision/patch interpolation. */
#include "rf2_runtime_contact_geometry.h"
#include <math.h>
#include <string.h>

static int finite_array(const double *v,int n){
    for(int i=0;i<n;++i)if(!isfinite(v[i]))return 0;
    return 1;
}

int rf2_rt_contact_geometry(const rf2_contact_geometry_input *in,
                            rf2_contact_geometry_result *out){
    if(!in||!out||!finite_array(in->axis_a,3)||!finite_array(in->axis_b,3)||
       !finite_array(in->axis_c,3)||!finite_array(in->ring_center,3)||
       !finite_array(in->normal,3)||!finite_array(in->profile,4)||
       !isfinite(in->plane_constant)||!isfinite(in->material_thickness)||
       !isfinite(in->remaining_thickness))return -1;
    for(int j=0;j<3;++j)if(!finite_array(in->geometry_pairs[j],2))return -1;
    rf2_contact_geometry_result r;
    memset(&r,0,sizeof(r));
    for(int i=0;i<4;++i){
        r.profile[i]=(float)in->profile[i];
        if(!isfinite(r.profile[i]))return -1;
    }
    const double *a=in->axis_a,*b=in->axis_b,*c=in->axis_c;
    const double *center=in->ring_center,*n=in->normal;
    r.wear_depth=in->material_thickness-in->remaining_thickness;
    r.lateral=(double)r.profile[0]-(double)r.profile[2]*r.wear_depth;
    r.radial=(double)r.profile[1]-(double)r.profile[3]*r.wear_depth;
    double center_depth=in->plane_constant-((n[1]*center[1]+n[0]*center[0])+n[2]*center[2]);
    for(int j=0;j<3;++j){
        double u=in->geometry_pairs[j][0],v=in->geometry_pairs[j][1];
        for(int i=0;i<3;++i)r.directions[j][i]=u*b[i]+v*c[i];
        r.offsets[j][0]=r.lateral*a[0]+r.radial*r.directions[j][0];
        r.offsets[j][1]=r.radial*r.directions[j][1]+r.lateral*a[1];
        r.offsets[j][2]=r.radial*r.directions[j][2]+r.lateral*a[2];
        const double *q=r.offsets[j];
        double depth=center_depth-((n[1]*q[1]+n[0]*q[0])+n[2]*q[2]);
        r.depths[j]=depth;
        r.positive_depth_count+=depth>0.;
        r.projected_points[j][0]=(q[0]+center[0])+depth*n[0];
        r.projected_points[j][1]=depth*n[1]+(q[1]+center[1]);
        r.projected_points[j][2]=depth*n[2]+(q[2]+center[2]);
    }
    double raw[3]={n[2]*a[1]-a[2]*n[1],n[0]*a[2]-n[2]*a[0],a[0]*n[1]-n[0]*a[1]};
    r.tangent_norm=sqrt(((raw[1]*raw[1]+raw[0]*raw[0])+raw[2]*raw[2])+1.1754943508222875e-38);
    double inverse=1./r.tangent_norm;
    for(int i=0;i<3;++i){r.tangent1[i]=raw[i]*inverse;r.normal[i]=n[i];}
    r.tangent0[0]=n[1]*r.tangent1[2]-n[2]*r.tangent1[1];
    r.tangent0[1]=n[2]*r.tangent1[0]-n[0]*r.tangent1[2];
    r.tangent0[2]=n[0]*r.tangent1[1]-n[1]*r.tangent1[0];
    if(!isfinite(r.wear_depth)||!isfinite(r.lateral)||!isfinite(r.radial)||
       !finite_array(r.depths,3)||!finite_array(r.tangent0,3)||
       !finite_array(r.tangent1,3)||!isfinite(r.tangent_norm))return -2;
    for(int j=0;j<3;++j)
        if(!finite_array(r.directions[j],3)||!finite_array(r.offsets[j],3)||
           !finite_array(r.projected_points[j],3))return -2;
    *out=r;
    return 0;
}

int rf2_rt_normal_contact_load(const rf2_normal_contact_input *in,
                               rf2_normal_contact_result *out){
    if(!in||!out||in->state_code<0||in->state_code>2||
       !finite_array(in->projected_point,3)||!finite_array(in->ring_center,3)||
       !finite_array(in->angular_velocity,3)||!finite_array(in->linear_velocity,3)||
       !finite_array(in->tangent0,3)||!finite_array(in->normal,3)||!finite_array(in->tangent1,3)||
       !isfinite(in->patch_half_load)||!isfinite(in->runtime_1260)||!isfinite(in->material_220))return -1;
    rf2_normal_contact_result r;
    memset(&r,0,sizeof(r));
    for(int i=0;i<3;++i)r.projected_offset[i]=in->projected_point[i]-in->ring_center[i];
    const double *q=r.projected_offset,*w=in->angular_velocity,*linear=in->linear_velocity;
    r.world_velocity[0]=(w[1]*q[2]-w[2]*q[1])+linear[0];
    r.world_velocity[1]=(w[2]*q[0]-w[0]*q[2])+linear[1];
    r.world_velocity[2]=(w[0]*q[1]-w[1]*q[0])+linear[2];
    const double *bases[3]={in->tangent0,in->normal,in->tangent1};
    double velocities[3];
    for(int i=0;i<3;++i){
        const double *basis=bases[i],*world=r.world_velocity;
        velocities[i]=(basis[0]*world[0]+basis[1]*world[1])+basis[2]*world[2];
    }
    r.velocity0=velocities[0];r.normal_velocity=velocities[1];r.velocity1=velocities[2];
    double vn=r.normal_velocity;
    r.clamped_normal_velocity=vn>1.?1.:vn< -1.?-1.:vn;
    r.damping_force=(vn+r.clamped_normal_velocity*in->runtime_1260)*in->material_220;
    r.normal_load=in->patch_half_load-r.damping_force;
    r.diagnostic_12d8=in->patch_half_load>0.?in->patch_half_load:0.;
    r.diagnostic_12e0=r.normal_load>0.?r.normal_load:0.;
    r.enter_dispatch=in->state_code!=0||r.normal_load>=0.;
    if(!finite_array(r.world_velocity,3)||!finite_array(velocities,3)||
       !isfinite(r.damping_force)||!isfinite(r.normal_load))return -2;
    *out=r;
    return 0;
}
