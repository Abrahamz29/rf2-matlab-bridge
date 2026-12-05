/* Exact ordered prepared branches from runtime_bristle_{activation,trial,
   sliding,dispatch}.py. Not a complete two-bristle thermal/contact solver. */
#include "rf2_runtime_bristle.h"
#include <math.h>
#include <string.h>
#include <xmmintrin.h>
static int finite_values(const double *v,int n){
    if(!v)return 0;
    for(int i=0;i<n;++i)if(!isfinite(v[i]))return 0;
    return 1;
}
int rf2_bristle_transition_load(double current,float stored,double input,double slope,
    double intercept,double adhesion,double relaxation,double normal,rf2_bristle_load_update *out){
    const double all[8]={current,stored,input,slope,intercept,adhesion,relaxation,normal};
    if(!out||!finite_values(all,8))return -1;
    rf2_bristle_load_update r;
    r.target=(input*slope+intercept)*adhesion;
    r.halfway_history=current+((double)stored-current)*.5;
    r.updated_history=r.halfway_history+(r.target-r.halfway_history)*(relaxation*.5);
    r.stored_history=(float)r.updated_history;
    double load=normal-r.updated_history;r.effective_load=load>0.?load:0.;
    if(!isfinite(r.target)||!isfinite(r.halfway_history)||!isfinite(r.updated_history)||
       !isfinite(r.stored_history)||!isfinite(r.effective_load))return -2;
    *out=r;return 0;
}
static int valid_common(const rf2_bristle_common *c){
    return c&&finite_values(c->point,3)&&finite_values(c->center,3)&&finite_values(c->tangent0,3)&&
        finite_values(c->normal,3)&&finite_values(c->tangent1,3)&&finite_values(c->velocity,2)&&
        finite_values(c->spring,2)&&finite_values(c->damping,2)&&isfinite(c->normal_load)&&isfinite(c->static_coefficient);
}
static int set_history(rf2_bristle_result *r,double history){
    r->history=history;r->state.micro_history=(float)history;
    return isfinite(history)&&isfinite(r->state.micro_history)?0:-2;
}
static int apply_transition(rf2_bristle_result *r,const rf2_bristle_load_update *u){
    if(!u||!isfinite(u->updated_history)||!isfinite(u->stored_history)||
       !isfinite(u->effective_load)||u->effective_load<0.||(float)u->updated_history!=u->stored_history)return -1;
    r->effective_load=u->effective_load;return set_history(r,u->updated_history);
}
static void world_force(const rf2_bristle_common *c,rf2_bristle_result *r){
    double arm[3];
    for(int i=0;i<3;++i){
        r->world_force[i]=(c->normal_load*c->normal[i]+c->tangent0[i]*r->tangent_force[0])+c->tangent1[i]*r->tangent_force[1];
        arm[i]=r->state.anchor[i]-c->center[i];
    }
    r->world_torque[0]=r->world_force[2]*arm[1]-r->world_force[1]*arm[2];
    r->world_torque[1]=r->world_force[0]*arm[2]-r->world_force[2]*arm[0];
    r->world_torque[2]=r->world_force[1]*arm[0]-r->world_force[0]*arm[1];
}
static int finish(rf2_bristle_result *r,rf2_bristle_result *out){
    if(!finite_values(r->state.anchor,3)||!finite_values(r->state.history_velocity,2)||
       !isfinite(r->state.micro_history)||!finite_values(r->world_force,3)||
       !finite_values(r->world_torque,3)||!finite_values(r->tangent_force,2)||
       !isfinite(r->damping_power)||!isfinite(r->sliding_power)||!isfinite(r->effective_load)||!isfinite(r->history))return -2;
    *out=*r;return 0;
}
static int activate(const rf2_bristle_common *c,const rf2_bristle_activation *a,rf2_bristle_result *r){
    if(!a)return -1;
    double all[8]={a->normal_velocity,a->penetration,a->dt,a->static_curve,a->material_slope,a->material_intercept,a->adhesion_scale,a->relaxation};
    if(!finite_values(all,8)||a->dt<=0.)return -1;
    double fraction=1.,u0=0.,un=0.,u1=0.;
    if(a->normal_velocity*a->penetration<0.){
        double x=a->penetration/(a->normal_velocity*a->dt);if(x< -1.)x=-1.;
        double tau=x*a->dt;fraction=x+1.;u0=tau*c->velocity[0];un=tau*a->normal_velocity;u1=tau*c->velocity[1];
        for(int i=0;i<3;++i)r->state.anchor[i]=((c->tangent0[i]*u0+c->normal[i]*un)+c->tangent1[i]*u1)+c->point[i];
    }else memcpy(r->state.anchor,c->point,sizeof(r->state.anchor));
    double history=((a->static_curve*a->material_slope+a->material_intercept)*a->adhesion_scale)*(a->relaxation*fraction);
    int code=set_history(r,history);if(code)return code;
    double load=c->normal_load-history;r->effective_load=load<0.?0.:load;
    r->tangent_force[0]=u0*c->spring[0]-c->velocity[0]*c->damping[0];
    r->tangent_force[1]=u1*c->spring[1]-c->velocity[1]*c->damping[1];
    r->damping_power=(c->velocity[1]*(c->velocity[1]*c->damping[1])+c->velocity[0]*(c->velocity[0]*c->damping[0]))*(1.-fraction);
    double cap=r->effective_load*c->static_coefficient;
    double squared=r->tangent_force[1]*r->tangent_force[1]+r->tangent_force[0]*r->tangent_force[0];
    if(cap*cap<squared){double factor=cap/sqrt(squared);for(int i=0;i<2;++i)r->tangent_force[i]*=factor;r->clamped=1;}
    r->state.code=1;r->branch=RF2_BRISTLE_ACTIVATION;world_force(c,r);return 0;
}
static int trial(const rf2_bristle_common *c,rf2_bristle_result *r){
    double delta[3];for(int i=0;i<3;++i)delta[i]=r->state.anchor[i]-c->point[i];
    double disp[2]={(c->tangent0[1]*delta[1]+c->tangent0[0]*delta[0])+c->tangent0[2]*delta[2],
                    (c->tangent1[1]*delta[1]+c->tangent1[0]*delta[0])+c->tangent1[2]*delta[2]};
    double visc[2]={c->velocity[0]*c->damping[0],c->velocity[1]*c->damping[1]};
    for(int i=0;i<2;++i)r->tangent_force[i]=disp[i]*c->spring[i]-visc[i];
    r->damping_power=c->velocity[1]*visc[1]+c->velocity[0]*visc[0];
    double cap=r->effective_load*c->static_coefficient;cap=cap*cap;
    double residual=cap-(r->tangent_force[1]*r->tangent_force[1]+r->tangent_force[0]*r->tangent_force[0]);
    if(!isfinite(cap)||!isfinite(residual)||!isfinite(r->damping_power))return -2;
    return residual<=0.?1:0;
}
static void kinetic_anchor(const rf2_bristle_common *c,rf2_bristle_result *r){
    double u0=r->tangent_force[0]*c->inverse_spring[0],u1=r->tangent_force[1]*c->inverse_spring[1];
    for(int i=0;i<3;++i)r->state.anchor[i]=((c->tangent0[i]*u0+c->normal[i]*0.)+c->tangent1[i]*u1)+c->point[i];
}
int rf2_bristle_dispatch(const rf2_bristle_state *s,const rf2_bristle_common *c,double history,double load,
    const rf2_bristle_activation *a,const rf2_bristle_load_update *u,rf2_bristle_result *out){
    if(!s||!out||s->code<0||s->code>2||!finite_values(s->anchor,3)||!finite_values(s->history_velocity,2)||
       !isfinite(s->micro_history)||!isfinite(history)||!isfinite(load)||!valid_common(c))return -1;
    rf2_bristle_result r;memset(&r,0,sizeof(r));r.state=*s;r.effective_load=load;
    int code;
    if(s->code==0){code=activate(c,a,&r);return code?code:finish(&r,out);}
    code=set_history(&r,history);if(code)return code;
    if(load<=0.){r.state.code=0;r.branch=RF2_BRISTLE_CLEAR;return finish(&r,out);}
    if(s->code==1){
        code=trial(c,&r);if(code<0)return code;
        if(!code){r.branch=RF2_BRISTLE_STICK;world_force(c,&r);return finish(&r,out);}
        code=apply_transition(&r,u);if(code)return code;
    }
    if(!finite_values(c->inverse_spring,2)||!isfinite(c->kinetic_coefficient))return -1;
    float speed2=(float)((c->velocity[0]*c->velocity[0]+1.1754943508222875e-38)+c->velocity[1]*c->velocity[1]);
    float reciprocal=_mm_cvtss_f32(_mm_rsqrt_ss(_mm_set_ss(speed2)));
    if(!isfinite(speed2)||!isfinite(reciprocal)||reciprocal<=0.f)return -2;
    double scale=(-(double)reciprocal*c->kinetic_coefficient)*r.effective_load;
    for(int i=0;i<2;++i)r.tangent_force[i]=c->velocity[i]*scale;
    kinetic_anchor(c,&r);r.state.code=2;
    if(s->code==1){memcpy(r.state.history_velocity,c->velocity,sizeof(r.state.history_velocity));r.branch=RF2_BRISTLE_STICK_TO_SLIDE;}
    else {
        double dot=c->velocity[1]*s->history_velocity[1]+c->velocity[0]*s->history_velocity[0];
        if(dot>0.){
            memcpy(r.state.history_velocity,c->velocity,sizeof(r.state.history_velocity));r.branch=RF2_BRISTLE_SLIDE;
            r.sliding_power=-(c->velocity[1]*r.tangent_force[1]+c->velocity[0]*r.tangent_force[0]);
        }else{
            code=apply_transition(&r,u);if(code)return code;
            r.state.code=1;r.branch=RF2_BRISTLE_SLIDE_TO_STICK;
            for(int i=0;i<2;++i){double displacement=r.tangent_force[i]*c->inverse_spring[i];r.tangent_force[i]=displacement*c->spring[i]-c->velocity[i]*c->damping[i];}
            double cap=r.effective_load*c->static_coefficient;
            double squared=r.tangent_force[1]*r.tangent_force[1]+r.tangent_force[0]*r.tangent_force[0];
            if(cap*cap<squared){double factor=cap/sqrt(squared);for(int i=0;i<2;++i)r.tangent_force[i]*=factor;kinetic_anchor(c,&r);r.clamped=1;}
        }
    }
    world_force(c,&r);return finish(&r,out);
}
