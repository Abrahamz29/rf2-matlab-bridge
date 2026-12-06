#include "rf2_runtime_step_finish.h"
#include <math.h>
#include <string.h>

static double rd(const uint8_t *p,size_t offset) { double v;memcpy(&v,p+offset,8);return v; }
static int finite_values(const double *p,size_t n) {
    size_t i;for(i=0;i<n;i++) if(!isfinite(p[i])) return 0;return 1;
}
static int valid_ring(const rf2_rt_ring *s) {
    return s&&finite_values(s->position,3)&&finite_values(s->velocity,3)&&
        finite_values(s->orientation,9)&&finite_values(s->momentum,3)&&
        finite_values(s->angular_velocity,3)&&isfinite(s->inverse_mass)&&
        finite_values(s->principal_inertia,3)&&finite_values(s->inverse_principal_inertia,3)&&
        finite_values(s->inverse_world_inertia,6);
}
int rf2_rt_pack_ring_header(uint8_t *h,size_t size,const rf2_rt_ring *s) {
    if(!h||size!=RF2_RUNTIME_HEADER_SIZE||!valid_ring(s)) return -1;
    memcpy(h+0xe50,s->position,24);memcpy(h+0xe38,s->velocity,24);
    memcpy(h+0xea0,s->orientation,72);memcpy(h+0xf20,s->momentum,24);
    memcpy(h+0xef0,s->angular_velocity,24);memcpy(h+0xe68,&s->inverse_mass,8);
    memcpy(h+0xf50,s->principal_inertia,24);memcpy(h+0xf08,s->inverse_principal_inertia,24);
    memcpy(h+0xe70,s->inverse_world_inertia,48);memcpy(h+0xee8,&s->rotation_counter,4);
    return 0;
}
static void world(const double *o,const double *local,double *out) {
    int k;for(k=0;k<3;k++) out[k]=(local[1]*o[k*3+1]+local[0]*o[k*3])+local[2]*o[k*3+2];
}
int rf2_rt_step_finish(const rf2_step_finish_config *c,const rf2_step_finish_input *in,
                       rf2_step_finish_result *out) {
    rf2_step_finish_result r;rf2_rt_gas gas;rf2_rt_body body;
    float coefficients[12];double heat[8],mass;uint32_t count;int i,k;
    if(!c||!in||!out||!in->header||in->header_size!=RF2_RUNTIME_HEADER_SIZE||
       !in->force||!c->lookup||!c->cp||!valid_ring(&in->ring)||
       !isfinite(c->dt)||c->dt<=0||in->force->active_count>RF2_FORCE_POOL_COUNT) return -1;
    memset(&r,0,sizeof(r));memcpy(r.header,in->header,RF2_RUNTIME_HEADER_SIZE);r.ring=in->ring;
    count=(uint32_t)in->force->active_count;memcpy(r.header+0xd68,&count,4);
    memcpy(r.header+0xdd2,&in->force->cache_active_count,2);
    memcpy(r.header+0xe20,in->force->force,24);memcpy(r.header+0xf38,in->force->tail.torque_after_tail,24);
    memcpy(r.header+0xf88,&in->force->tail.f88,4);
    memcpy(r.header+0x12d8,&in->force->tail.load,8);memcpy(r.header+0x12e0,&in->force->tail.damped_load,8);
    memcpy(r.header+0x12e8,&in->force->tail.axial_force,8);memcpy(r.header+0x12f0,&in->force->tail.third_force,8);
    gas=in->gas;gas.temperature=in->sector_gas_temperature;
    if(rf2_rt_gas_update(&gas,r.header[0x13d0]!=0,c->cp,c->gas_factor,c->lookup,
        in->carcass_temperature,in->rotation_squared,in->force->tail.load,&r.gas)) return -2;
    memcpy(r.header+0x12b0,&r.gas.volume,8);memcpy(r.header+0x12b8,&r.gas.amount,8);
    memcpy(r.header+0x12c0,&r.gas.temperature,8);memcpy(r.header+0x12c8,&r.gas.absolute_pressure,8);
    memcpy(body.position,in->ring.position,24);memcpy(body.velocity,in->ring.velocity,24);
    memcpy(body.orientation,in->ring.orientation,72);memcpy(body.angular_velocity,in->ring.angular_velocity,24);
    memcpy(body.force,in->force->force,24);memcpy(body.torque,in->force->tail.torque_after_tail,24);
    memcpy(coefficients,r.header+0x1020+12*4,sizeof(coefficients));
    for(i=0;i<8;i++) heat[i]=rd(r.header,0x458+i*0x60);
    if(rf2_rt_ring_couple(&body,in->hub,c->dt,coefficients,c->stiffness,c->damping,heat,
        in->previous_damping_power,&r.coupling)) return -3;
    r.has_hub=in->hub!=NULL;
    for(i=0;i<8;i++) memcpy(r.header+0x458+i*0x60,&r.coupling.sector_heat[i],8);
    memcpy(r.force,r.coupling.ring.force,24);memcpy(r.torque,r.coupling.ring.torque,24);
    if(r.header[0x13d2]) {
        double x,y,z,fx=r.force[0],fy=r.force[1],fz=r.force[2];
        mass=rd(r.header,0xe18);
        if(!isfinite(mass)||!finite_values(c->external_acceleration,3)) return -4;
        for(k=0;k<3;k++) {
            double first=rd(r.header,0x420+k*8),total=k==0?-first:0.-first;
            for(i=1;i<8;i++) total=total-rd(r.header,0x420+i*0x60+k*8);
            r.local_mass_offset[k]=total*in->ring.inverse_mass;
        }
        if(!finite_values(r.local_mass_offset,3)) return -4;
        world(in->ring.orientation,r.local_mass_offset,r.old_world_offset);
        x=r.old_world_offset[0];y=r.old_world_offset[1];z=r.old_world_offset[2];
        r.torque[0]=r.torque[0]-(y*fz-z*fy);
        r.torque[1]=r.torque[1]-(z*fx-x*fz);
        r.torque[2]=r.torque[2]-(x*fy-y*fx);
        for(k=0;k<3;k++) r.force[k]=mass*c->external_acceleration[k]+r.force[k];
        if(rf2_rt_ring_step(&in->ring,c->dt,r.force,r.torque,&r.ring)) return -5;
        world(r.ring.orientation,r.local_mass_offset,r.new_world_offset);
        for(k=0;k<3;k++) r.ring.position[k]=(r.old_world_offset[k]-r.new_world_offset[k])+r.ring.position[k];
        r.ring_integrated=1;
    }
    if(rf2_rt_pack_ring_header(r.header,sizeof(r.header),&r.ring)) return -6;
    memcpy(r.header+0xe20,r.force,24);memcpy(r.header+0xf38,r.torque,24);*out=r;return 0;
}
