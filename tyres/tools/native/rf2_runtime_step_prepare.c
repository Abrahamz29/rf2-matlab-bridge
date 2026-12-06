/* Ordered prefix of runtime_r1_engine.advance and runtime_caller_prepare.py.
 * Strict binary64/binary32 arithmetic; no fast-math, reassociation or FMA. */
#include "rf2_runtime_step_prepare.h"
#include "rf2_runtime_step_finish.h"
#include <math.h>
#include <string.h>

static double get_double(const uint8_t *p) {
    double value; memcpy(&value,p,sizeof(value)); return value;
}
static void put_double(uint8_t *p,double value) { memcpy(p,&value,sizeof(value)); }
static int finite_array(const double *v,size_t n) {
    if(!v)return 0;
    for(size_t i=0;i<n;++i)if(!isfinite(v[i]))return 0;
    return 1;
}
static int valid_ring(const rf2_rt_ring *s) {
    return s && finite_array(s->position,3) && finite_array(s->velocity,3)
        && finite_array(s->orientation,9) && finite_array(s->momentum,3)
        && finite_array(s->angular_velocity,3) && isfinite(s->inverse_mass)
        && finite_array(s->principal_inertia,3) && finite_array(s->inverse_principal_inertia,3)
        && finite_array(s->inverse_world_inertia,6);
}
static int inertia_update(const float runtime[52],const double cached[3],
    const double o[9],const double momentum[3],double principal[3],double reciprocal[3],
    double world[6],double omega[3]) {
    static const int rows[6]={0,0,1,0,1,2},cols[6]={0,1,1,2,2,2};
    for(int k=0;k<3;++k) {
        principal[k]=(double)runtime[5+k]-cached[k];
        if(!isfinite(principal[k]) || principal[k]==0.)return -2;
        reciprocal[k]=1./principal[k];
    }
    for(int i=0;i<6;++i) {
        int r=rows[i],s=cols[i];
        double t0=o[s*3]*(o[r*3]*reciprocal[0]);
        double t1=o[s*3+1]*(o[r*3+1]*reciprocal[1]);
        double t2=o[s*3+2]*(o[r*3+2]*reciprocal[2]);
        world[i]=(t1+t0)+t2;
    }
    double x=momentum[0],y=momentum[1],z=momentum[2];
    omega[0]=(x*world[0]+y*world[1])+z*world[3];
    omega[1]=(y*world[2]+x*world[1])+z*world[4];
    omega[2]=(x*world[3]+y*world[4])+z*world[5];
    return finite_array(reciprocal,3) && finite_array(world,6) && finite_array(omega,3)?0:-2;
}
int rf2_rt_step_prepare(const rf2_rt_lookup *lookup,double base_mass,
    const rf2_rt_ring *prior,const rf2_rt_gas *gas,const uint8_t *header,
    size_t header_size,rf2_step_prepared *out) {
    if(!out || !header || header_size!=RF2_STEP_PREPARE_HEADER_SIZE || !valid_ring(prior)
        || !gas || !isfinite(gas->absolute_pressure) || !isfinite(base_mass))return -1;
    double sectors[8][3],removed[8],old[3];
    for(int i=0;i<8;++i) {
        removed[i]=get_double(header+0x418+i*0x60);
        for(int k=0;k<3;++k)sectors[i][k]=get_double(header+0x438+i*0x60+k*8);
        if(!isfinite(removed[i]) || !finite_array(sectors[i],3))return -1;
    }
    for(int k=0;k<3;++k)old[k]=get_double(header+0xf70+k*8);
    if(!finite_array(old,3))return -1;
    rf2_step_prepared r;
    memset(&r,0,sizeof(r));r.ring=*prior;
    r.carcass_temperature=get_double(header+0x450);
    for(int i=1;i<8;++i)r.carcass_temperature=r.carcass_temperature+get_double(header+0x450+i*0x60);
    r.carcass_temperature=r.carcass_temperature*get_double(header+0x3f0);
    const double *omega=prior->angular_velocity;
    r.rotation_squared=(omega[0]*omega[0]+omega[1]*omega[1])+omega[2]*omega[2];
    if(!isfinite(r.carcass_temperature) || !isfinite(r.rotation_squared))return -2;
    double query[3]={gas->absolute_pressure-101325.,r.carcass_temperature,r.rotation_squared};
    if(rf2_rt_lookup_query(lookup,query,r.runtime52,NULL))return -3;
    double first_principal[3],first_reciprocal[3],first_world[6],second_omega[3];
    if(inertia_update(r.runtime52,old,prior->orientation,prior->momentum,
            first_principal,first_reciprocal,first_world,r.ring.angular_velocity))return -2;
    for(int k=0;k<3;++k) {
        r.cached_inertia[k]=sectors[0][k]+0.;
        for(int i=1;i<8;++i)r.cached_inertia[k]=r.cached_inertia[k]+sectors[i][k];
    }
    if(inertia_update(r.runtime52,r.cached_inertia,prior->orientation,prior->momentum,
            r.ring.principal_inertia,r.ring.inverse_principal_inertia,
            r.ring.inverse_world_inertia,second_omega))return -2;
    const double *o=prior->orientation;
    double wx=r.ring.angular_velocity[0],wy=r.ring.angular_velocity[1],wz=r.ring.angular_velocity[2];
    double local[3]={(wx*o[0]+wy*o[3])+wz*o[6],
        (wy*o[4]+o[1]*wx)+wz*o[7],(wy*o[5]+o[2]*wx)+wz*o[8]};
    double u=local[0]*r.ring.principal_inertia[0],v=local[1]*r.ring.principal_inertia[1],w=local[2]*r.ring.principal_inertia[2];
    r.ring.momentum[0]=(o[1]*v+o[0]*u)+o[2]*w;
    r.ring.momentum[1]=(v*o[4]+u*o[3])+w*o[5];
    r.ring.momentum[2]=(v*o[7]+u*o[6])+w*o[8];
    r.mass=base_mass;
    for(int i=0;i<8;++i)r.mass=r.mass-removed[i];
    if(!(r.mass>0.) || !isfinite(r.mass))return -2;
    r.ring.inverse_mass=1./r.mass;
    if(!valid_ring(&r.ring))return -2;
    memcpy(r.header,header,header_size);
    if(rf2_rt_pack_ring_header(r.header,header_size,&r.ring))return -2;
    put_double(r.header+0xe18,r.mass);
    memcpy(r.header+0xf70,r.cached_inertia,sizeof(r.cached_inertia));
    memcpy(r.header+0xe20,r.force,sizeof(r.force));
    memcpy(r.header+0xf38,r.torque,sizeof(r.torque));
    put_double(r.header+0x12d0,r.carcass_temperature);
    memcpy(r.header+0x1020,r.runtime52,sizeof(r.runtime52));
    *out=r;
    return 0;
}
