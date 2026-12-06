#include "rf2_runtime_force_contact.h"
#include "rf2_runtime_friction_prepare.h"
#include <math.h>
#include <string.h>

static double minv(double a,double b) { return b<a?b:a; }
static double maxv(double a,double b) { return b>a?b:a; }
static double curve(const double *b,double x) {
    double t,c2,c3,y;
    if(x>=b[0]) { if(!(x<b[5])) return b[6]; t=x-b[5];c2=b[7];c3=b[8];y=b[6]; }
    else { if(!(b[1]<x)) return b[2];t=x-b[1];c2=b[3];c3=b[4];y=b[2]; }
    return (t*c3+c2)*(t*t)+y;
}
static int channels(const rf2_fc_context *c,const rf2_fc_terrain *t,
                    const rf2_contact_geometry_result *g,double out[4]) {
    double x=(g->offsets[2][0]+c->ring_center[0])+g->normal[0]*g->depths[2];
    double z=(g->offsets[2][2]+c->ring_center[2])+g->normal[2]*g->depths[2];
    double dx=x-t->origin_xz[0],dz=z-t->origin_xz[1];
    double q1=dz*t->barycentric[3]+dx*t->barycentric[2];
    double q2=dz*t->barycentric[1]+dx*t->barycentric[0];
    uint32_t w0,w1,w2;int k;
    if(!isfinite(q1)||!isfinite(q2)) return -1;
    w1=(uint32_t)nearbyint(maxv(0.,minv(16843009.,q1)));
    w2=(uint32_t)nearbyint(maxv(0.,minv(16843009.,q2)));
    w0=16843009u-w1-w2;
    for(k=0;k<4;k++) {
        uint32_t word=t->vertex_rgba[1][k]*w1+t->vertex_rgba[0][k]*w0+t->vertex_rgba[2][k]*w2;
        out[k]=word*2.3283064370807974e-10;
    }
    return 0;
}
static double separating(const double q[3],const rf2_fc_context *c,const double n[3]) {
    double vx=(q[2]*c->omega[1]-q[1]*c->omega[2])+c->linear_velocity[0];
    double vy=(q[0]*c->omega[2]-q[2]*c->omega[0])+c->linear_velocity[1];
    double vz=(q[1]*c->omega[0]-q[0]*c->omega[1])+c->linear_velocity[2];
    return (vy*n[1]+vx*n[0])+vz*n[2];
}
int rf2_rt_force_contact(const rf2_fc_shared *s,const rf2_fc_material *m,
    const rf2_fc_context *c,const rf2_fc_terrain *t,const rf2_contact_geometry_result *g,
    const rf2_fc_state *input,rf2_fc_output *out) {
    rf2_fc_output r;double compliance[4],spring[2],inverse[2],damping[2],ch[4];
    double count,water,saturation,low,damp,wet,ground,groove,area,weights[4],surface[3];
    double degradation,rs,rk;int j,k,index;
    if(!s||!m||!c||!t||!g||!input||!out||!(c->dt>0)||!isfinite(c->dt)) return -1;
    memset(&r,0,sizeof(r));r.state=*input;
    for(j=0;j<2;j++) if(input->states[j].code<0||input->states[j].code>2||
        ((input->packed_states>>(2*j))&3)!=input->states[j].code) return -1;
    if(input->packed_states==0&&g->positive_depth_count==0) { *out=r;return 0; }
    if(!m->patch_table||t->surface_index<0||t->surface_index>=7) return -1;
    if(!isfinite(input->degradation_coordinate)||input->degradation_coordinate<=-1.||input->degradation_coordinate>=31.) return -1;
    count=c->previous_f88?c->previous_f88:1;
    for(k=0;k<4;k++) {
        const double *a=m->spring_affine[k];
        double v=((c->gauge_pressure*a[1]+a[0])+c->carcass_temperature*a[2])+c->rotation_squared*a[3];
        compliance[k]=maxv(.01*a[0],v);
        if(!isfinite(compliance[k])||compliance[k]==0) return -2;
    }
    inverse[0]=m->spring_denominators[2]*(1./compliance[2])+count/compliance[0];
    inverse[1]=m->spring_denominators[2]*(1./compliance[3])+count/compliance[1];
    for(k=0;k<2;k++) {
        double denominator=count*m->spring_denominators[k]+m->spring_denominators[3+k];
        if(inverse[k]==0||denominator==0) return -2;
        spring[k]=1./inverse[k];damping[k]=1./denominator;
        if(!isfinite(spring[k])||!isfinite(damping[k])) return -2;
    }
    if(channels(c,t,g,ch)) return -3;
    water=minv(1.,(ch[0]*.4+1.)*ch[2]);saturation=minv(1.,water*4.);
    low=minv(water,.15000000596046448);damp=low*6.666666401757145;
    wet=(water-low)*1.176470596485072;ground=ch[3]*85.+265.1499938964844;
    groove=(1.-saturation)*ch[0];area=((1.-saturation)*ch[1])*s->friction[0]+1.;
    weights[0]=(((groove*s->friction[5]+s->friction[4])*groove+1.)*
        ((double)t->terrain[4]*s->friction[3]+1.))*(damp*s->friction[6]+1.);
    for(k=1;k<4;k++) { int a=7+(k-1)*3;
        weights[k]=((groove*s->friction[a+1]+s->friction[a])*groove+1.)*(damp*s->friction[a+2]+1.);
    }
    index=(int)input->degradation_coordinate;
    degradation=(s->degradation[index+1]-s->degradation[index])*(input->degradation_coordinate-index)+s->degradation[index];
    for(k=0;k<3;k++) surface[k]=(t->surface_index==0&&wet!=0.)?
        (s->surfaces[1][k]-s->surfaces[0][k])*wet+s->surfaces[0][k]:s->surfaces[t->surface_index][k];
    rs=minv(1.,c->dt*s->rates[0]);rk=minv(1.,c->dt*s->rates[1]);
    for(j=0;j<2;j++) {
        const rf2_bristle_state *bs=&input->states[j];rf2_fc_bristle_output *b=&r.bristles[j];
        rf2_patch_load_result patch;rf2_normal_contact_input ni;rf2_normal_contact_result n;
        rf2_logspeed_result log;rf2_pressure_factor_result pressure;
        rf2_pre_thermal_input pre;rf2_pre_thermal_result pr;
        rf2_post_thermal_input post;rf2_post_thermal_result po;
        rf2_bristle_common common;rf2_bristle_activation activation;rf2_bristle_load_update transition;
        double base,adhs,adhk,S,K,C,D,target,history,load,effective,normal,heat,G,mixbase,term0,term1,term2,mix;
        int accepted,status;
        if(rf2_rt_patch_half_load(g->depths[j],bs->code,g->tangent1,g->directions[j],
            &c->patch_controls,m->patch_table,c->patch_indices,c->patch_weights,&patch)) return -10;
        memset(&ni,0,sizeof(ni));
        memcpy(ni.projected_point,g->projected_points[j],24);memcpy(ni.ring_center,c->ring_center,24);
        memcpy(ni.angular_velocity,c->omega,24);memcpy(ni.linear_velocity,c->linear_velocity,24);
        memcpy(ni.tangent0,g->tangent0,24);memcpy(ni.normal,g->normal,24);memcpy(ni.tangent1,g->tangent1,24);
        ni.patch_half_load=patch.half_load;ni.runtime_1260=c->runtime1260;ni.material_220=m->normal_damper;ni.state_code=bs->code;
        if(rf2_rt_normal_contact_load(&ni,&n)) return -11;
        b->has_normal=1;b->diagnostic12d8=n.diagnostic_12d8;b->diagnostic12e0=n.diagnostic_12e0;
        if(!n.enter_dispatch) { b->status=RF2_FC_NEGATIVE_NEW_NOOP;continue; }
        base=(((double)t->terrain[5]*(1.-wet*s->friction[2]))*degradation)*r.state.wear_grip;
        adhs=((double)t->terrain[0]*base)*weights[0];adhk=((double)t->terrain[0]*base)*weights[1];
        if(rf2_runtime_logspeed_wlf(n.velocity0,n.velocity1,r.state.depth.temperatures[4],ground,
            s->wlf[0],s->wlf[1],s->wlf[2],s->wlf[3],s->log_table,&log)) return -12;
        S=curve(s->curves[0],log.mixed_temperature);K=curve(s->curves[1],log.coordinate);
        if(bs->code<2) {
            target=(S*m->adhesion[1]+m->adhesion[0])*adhs;
            history=bs->code==0?(rs*.5)*target:(double)bs->micro_history+(target-(double)bs->micro_history)*rs;
        } else {
            target=(K*m->adhesion[3]+m->adhesion[2])*adhk;
            history=(double)bs->micro_history+(target-(double)bs->micro_history)*rk;
        }
        accepted=history<=n.normal_load;load=accepted?n.normal_load-history:0.;effective=load*area;
        normal=accepted?n.normal_load:0.;heat=accepted?n.damping_force:0.;
        b->history_count=accepted;b->auxiliary_normal=accepted?patch.half_load:0.;
        memset(&pre,0,sizeof(pre));pre.state=r.state.depth;pre.dt=c->dt;pre.remaining_time=r.state.remaining_time;
        pre.normal_force=heat;pre.local_1898=n.normal_velocity;pre.load=load;pre.temperature=ground;
        pre.local_1650=damp;pre.local_17e0=wet;memcpy(pre.material,m->thermal,sizeof(pre.material));
        memcpy(pre.runtime,s->thermal,sizeof(pre.runtime));pre.thermal_enabled=c->thermal_enabled;
        if(rf2_rt_pre_bristle_thermal(&pre,&pr)) return -13;
        r.state.depth=pr.state;r.state.remaining_time=pr.remaining_time;r.normal_power+=pr.normal_power;
        if(rf2_runtime_pressure_factor(effective,m->inverse_area,s->pressure[0],s->pressure[1],s->pressure[2],s->pressure_coefficients,&pressure)) return -14;
        C=curve(s->curves[2],log.coordinate);D=curve(s->curves[3],log.coordinate);
        G=base*(double)pressure.factor;mixbase=weights[0]*G*S;
        term0=(double)t->terrain[2]*weights[2]*C;term1=(double)t->terrain[1]*K*weights[1];term2=weights[3]*D*(double)t->terrain[3];
        mix=(term0+term1+term2)*G-mixbase;
        memset(&common,0,sizeof(common));memcpy(common.point,g->projected_points[j],24);memcpy(common.center,c->ring_center,24);
        memcpy(common.tangent0,g->tangent0,24);memcpy(common.normal,g->normal,24);memcpy(common.tangent1,g->tangent1,24);
        common.velocity[0]=n.velocity0;common.velocity[1]=n.velocity1;memcpy(common.spring,spring,16);
        memcpy(common.inverse_spring,inverse,16);memcpy(common.damping,damping,16);
        common.normal_load=normal;common.static_coefficient=surface[0]*mix+mixbase;common.kinetic_coefficient=surface[1]*mix+mixbase;
        activation.normal_velocity=n.normal_velocity;activation.penetration=g->depths[j];activation.dt=c->dt;
        activation.static_curve=S;activation.material_slope=m->adhesion[1];activation.material_intercept=m->adhesion[0];
        activation.adhesion_scale=adhs;activation.relaxation=rs;
        status=rf2_bristle_dispatch(bs,&common,history,effective,&activation,NULL,&b->dispatch);
        if(status==-1&&bs->code!=0&&effective>0.) {
            int kinetic=bs->code==1;
            if(rf2_bristle_transition_load(history,bs->micro_history,kinetic?K:S,
                m->adhesion[kinetic?3:1],m->adhesion[kinetic?2:0],kinetic?adhk:adhs,
                kinetic?rk:rs,normal,&transition)) return -15;
            status=rf2_bristle_dispatch(bs,&common,history,effective,&activation,&transition,&b->dispatch);
        }
        if(status) return -16;
        b->status=RF2_FC_DISPATCH;b->has_dispatch=1;b->has_log=1;b->log_coordinate=log.coordinate;
        r.state.states[j]=b->dispatch.state;
        if(b->dispatch.branch==RF2_BRISTLE_CLEAR&&bs->code!=0&&!r.removed&&input->active_index>=0) {
            int other=j==0?input->incoming_j1_scratch:r.state.states[0].code;
            if(other<0||other>2) return -17;
            if(other==0&&separating(g->offsets[0],c,g->normal)>0.&&separating(g->offsets[2],c,g->normal)>0.) r.removed=1;
        }
        memset(&post,0,sizeof(post));post.state=r.state.depth;post.dt=c->dt;post.sliding_power=b->dispatch.sliding_power;
        post.energy_multiplier=surface[2];post.damping_power=b->dispatch.damping_power;post.log_coordinate=log.coordinate;
        post.abrasion_origin=s->abrasion_origin;post.abrasion_scale=s->abrasion_scale;
        memcpy(post.abrasion,s->abrasion,sizeof(post.abrasion));memcpy(post.wear_grip,s->wear_grip,sizeof(post.wear_grip));
        memcpy(post.material,m->thermal,sizeof(post.material));post.thermal_enabled=c->thermal_enabled;post.wear_enabled=c->wear_enabled;
        if(rf2_rt_post_bristle_thermal(&post,&po)) return -18;
        r.state.depth=po.state;if(po.has_grip) r.state.wear_grip=po.wear_grip;
        r.damping_power+=b->dispatch.damping_power;r.sliding_power+=po.sliding_power;r.abrasion_rate+=po.abrasion_rate;
    }
    r.state.packed_states=(uint8_t)(r.state.states[0].code+4*r.state.states[1].code);
    r.has_scratch=1;r.outgoing_j1_scratch=r.state.states[1].code;*out=r;return 0;
}
