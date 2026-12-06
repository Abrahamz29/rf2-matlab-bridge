#include "rf2_runtime_heat_wear.h"
#include <math.h>
#include <string.h>

static int finite_array(const double *v, size_t n) {
    size_t i;
    for (i=0;i<n;++i) if (!isfinite(v[i])) return 0;
    return 1;
}
static int finite_state(const rf2_depth_state *s) {
    return s && finite_array(s->temperatures,5) && isfinite(s->thickness) &&
        isfinite(s->reciprocal) && finite_array(s->coefficients,4);
}
int rf2_rt_depth_transfer(const rf2_depth_state *s, double dt,
                         const double m[4], rf2_depth_transfer_result *out) {
    rf2_depth_transfer_result r;
    const double *t, *c;
    double *u, *q;
    int i;
    if (!out || !m || !finite_state(s) || !isfinite(dt) || !finite_array(m,4)) return -1;
    r.state=*s;t=s->temperatures;c=s->coefficients;u=r.state.temperatures;q=r.scaled;
    for (i=0;i<4;++i) {r.differences[i]=t[i+1]-t[i];q[i]=r.differences[i]*dt;}
    u[0]=q[0]*m[0]+t[0];
    u[1]=(t[1]-q[0]*c[0])+q[1]*c[1];
    u[2]=(t[2]-q[1]*c[2])+q[2]*c[3];
    u[3]=q[3]*m[2]+(t[3]-q[2]*m[1]);
    u[4]=t[4]-q[3]*m[3];
    if (!finite_array(u,5)) return -2;
    for (i=0;i<5;++i) r.changes[i]=u[i]-t[i];
    *out=r;return 0;
}
int rf2_rt_depth_wear(const rf2_depth_state *s, double requested,
                     const double m[7], rf2_depth_wear_result *out) {
    rf2_depth_wear_result r;
    const double *t;
    double removal,denominator,reciprocal,fraction,*u;
    int i;
    if (!out || !m || !finite_state(s) || !isfinite(requested) || !finite_array(m,7)) return -1;
    r.state=*s;r.requested=requested;removal=requested;t=s->temperatures;u=r.state.temperatures;
    if (s->thickness<=removal) removal=s->thickness;
    if (m[1]<=removal) removal=m[1];
    u[4]=(removal*m[2])*(t[3]-t[4])+t[4];
    u[3]=(removal*m[0])*(t[2]-t[3])+t[3];
    r.state.thickness=s->thickness-removal;
    denominator=r.state.thickness+1.1754943508222875e-38;
    if (denominator==0.) return -2;
    reciprocal=1./denominator;r.state.reciprocal=reciprocal;
    fraction=removal*s->reciprocal;r.fraction=fraction;r.used=removal;
    u[2]=(t[1]-t[2])*fraction+t[2];
    r.uncapped[0]=reciprocal*m[3];
    r.uncapped[1]=(reciprocal*reciprocal)*m[4];
    r.uncapped[2]=(reciprocal*reciprocal)*m[5];
    r.uncapped[3]=reciprocal*m[6];
    if (!finite_array(r.uncapped,4)) return -2;
    for (i=0;i<4;++i) r.state.coefficients[i]=r.uncapped[i]<=23.4375?r.uncapped[i]:23.4375;
    if (!finite_state(&r.state)) return -2;
    *out=r;return 0;
}
int rf2_rt_pre_bristle_thermal(const rf2_pre_thermal_input *in, rf2_pre_thermal_result *out) {
    rf2_pre_thermal_result r={0};
    rf2_depth_transfer_result transfer;
    double m[4],energy,*t;
    const double *a;
    if (!in || !out || !finite_state(&in->state) || !isfinite(in->dt) ||
        !isfinite(in->remaining_time) || !isfinite(in->normal_force) || !isfinite(in->local_1898) ||
        !isfinite(in->load) || !isfinite(in->temperature) || !isfinite(in->local_1650) ||
        !isfinite(in->local_17e0) || (in->thermal_enabled!=0 && in->thermal_enabled!=1)) return -1;
    r.state=in->state;r.remaining_time=in->remaining_time;
    r.normal_power=in->normal_force*in->local_1898;
    if (!in->thermal_enabled) {*out=r;return 0;}
    a=in->material;
    if (!finite_array(a,8) || !finite_array(in->runtime,3)) return -1;
    energy=r.normal_power*in->dt;t=r.state.temperatures;
    t[0]=energy*a[RF2_TM110]+t[0];t[3]=energy*a[RF2_TM118]+t[3];
    r.old_t4=t[4];memcpy(r.stages[0],t,sizeof r.stages[0]);
    m[0]=a[RF2_TM178];m[1]=a[RF2_TM1A0];m[2]=a[RF2_TM1A8];m[3]=a[RF2_TM1B0];
    if (rf2_rt_depth_transfer(&r.state,in->dt*.5,m,&transfer)) return -2;
    r.state=transfer.state;t=r.state.temperatures;
    memcpy(r.stages[1],t,sizeof r.stages[1]);
    r.remaining_time=in->remaining_time-in->dt*.5;
    if (in->load>0.) {
        r.exchange=(((in->load*a[RF2_TM158]+in->runtime[0])+in->local_1650*in->runtime[1])+
            in->local_17e0*in->runtime[2])*(in->dt*.5)*(in->temperature-r.old_t4)*a[RF2_TM150];
        t[4]=r.exchange+t[4];
    }
    if (!finite_array(t,5)) return -2;
    memcpy(r.stages[2],t,sizeof r.stages[2]);
    *out=r;return 0;
}
int rf2_rt_post_bristle_thermal(const rf2_post_thermal_input *in, rf2_post_thermal_result *out) {
    rf2_post_thermal_result r={0};
    rf2_depth_wear_result wear;
    double coordinate,sample,product,m[7],*t;
    const double *a;
    int index,j;
    if (!in || !out || !finite_state(&in->state) || !isfinite(in->dt) ||
        !isfinite(in->sliding_power) || !isfinite(in->energy_multiplier) || !isfinite(in->damping_power) ||
        !isfinite(in->log_coordinate) || !isfinite(in->abrasion_origin) || !isfinite(in->abrasion_scale) ||
        (in->thermal_enabled!=0 && in->thermal_enabled!=1) ||
        (in->wear_enabled!=0 && in->wear_enabled!=1)) return -1;
    r.state=in->state;a=in->material;
    r.sliding_power=in->sliding_power*in->energy_multiplier;
    if (r.sliding_power>0.) {
        if (!finite_array(in->abrasion,32) || !isfinite(a[RF2_TM50])) return -1;
        coordinate=(in->log_coordinate-in->abrasion_origin)*in->abrasion_scale;
        if (!(coordinate>=-2147483648. && coordinate<2147483648.)) return -2;
        index=(int)coordinate;if (index<0) index=0;if (index>30) index=30;
        r.has_abrasion=1;r.abrasion_index=index;r.fraction=coordinate-index;
        sample=(in->abrasion[index+1]-in->abrasion[index])*r.fraction+in->abrasion[index];
        product=sample*r.sliding_power;r.abrasion_rate=a[RF2_TM50]*product;
        r.requested=(product*in->dt)*a[RF2_TM50];
        if (in->wear_enabled) {
            m[0]=a[RF2_TM80];m[1]=a[RF2_TM88];m[2]=a[RF2_TM90];m[3]=a[RF2_TM180];
            m[4]=a[RF2_TM188];m[5]=a[RF2_TM190];m[6]=a[RF2_TM198];
            if (rf2_rt_depth_wear(&r.state,r.requested,m,&wear)) return -2;
            r.state=wear.state;r.used=wear.used;
            memcpy(r.stages[0],r.state.temperatures,sizeof r.stages[0]);r.stage_mask|=1;
            if (!finite_array(in->wear_grip,32) || !isfinite(a[RF2_TM68]) || !isfinite(a[RF2_TM70])) return -1;
            coordinate=(a[RF2_TM68]-r.state.thickness)*a[RF2_TM70]*30.999999;
            /* Truncation admits (-1,0) as index zero; avoid undefined C casts. */
            if (!(coordinate>-1. && coordinate<31.)) return -2;
            j=(int)coordinate;
            r.wear_grip=(in->wear_grip[j+1]-in->wear_grip[j])*(coordinate-j)+in->wear_grip[j];
            r.has_grip=1;
        }
        if (in->thermal_enabled) {
            if (!isfinite(a[RF2_TM100])) return -1;
            t=r.state.temperatures;t[4]=r.sliding_power*in->dt*a[RF2_TM100]+t[4];
            memcpy(r.stages[1],t,sizeof r.stages[1]);r.stage_mask|=2;
        }
    }
    if (in->thermal_enabled) {
        if (!finite_array(a,2)) return -1;
        t=r.state.temperatures;
        t[0]=in->damping_power*in->dt*a[RF2_TM110]+t[0];
        t[3]=in->damping_power*in->dt*a[RF2_TM118]+t[3];
        memcpy(r.stages[2],t,sizeof r.stages[2]);r.stage_mask|=4;
    }
    if (!finite_array(r.state.temperatures,5) || !isfinite(r.sliding_power) ||
        !isfinite(r.abrasion_rate) || !isfinite(r.requested) || !isfinite(r.used)) return -2;
    *out=r;return 0;
}
