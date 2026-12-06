/* Source references: reconstruction/{lookup_runtime,runtime_rigid_ring,
   runtime_ring_coupling,runtime_gas_pressure}.py. General libm calls retain
   host CRT behavior; cross-CRT bit equality is not claimed. */
#include "rf2_runtime_core.h"
#include <math.h>
#include <string.h>
#include <stdint.h>

static int finite_array(const double *v,size_t n){
    if(!v)return 0;
    for(size_t i=0;i<n;++i)if(!isfinite(v[i]))return 0;
    return 1;
}
static int shape(const rf2_rt_lookup *l){
    if(!l||!l->runtime52)return 0;
    size_t n=1;
    for(int a=0;a<3;++a){
        if(!l->axes[a].values||!l->axes[a].count||n>SIZE_MAX/l->axes[a].count)return 0;
        n*=l->axes[a].count;
    }
    return n==l->rows && n<=SIZE_MAX/52;
}
int rf2_rt_lookup_validate(const rf2_rt_lookup *l){
    if(!shape(l))return -1;
    for(int a=0;a<3;++a){
        const rf2_rt_axis *x=&l->axes[a];
        if(!finite_array(x->values,x->count)||!isfinite(x->low_scale)||
           !isfinite(x->low_min)||!isfinite(x->high_scale)||!isfinite(x->high_max))return -1;
        for(size_t i=1;i<x->count;++i)if(x->values[i-1]>=x->values[i])return -1;
    }
    for(size_t i=0;i<l->rows*52;++i)if(!isfinite(l->runtime52[i]))return -1;
    return 0;
}
static void interval(const rf2_rt_axis *a,double x,size_t *i,double *t){
    if(a->count==1){*i=0;*t=0.;return;}
    size_t lo=0,hi=a->count;
    while(lo<hi){size_t m=lo+(hi-lo)/2;if(x<a->values[m])hi=m;else lo=m+1;}
    *i=lo?lo-1:0;if(*i>a->count-2)*i=a->count-2;
    *t=(x-a->values[*i])*(1./(a->values[*i+1]-a->values[*i]));
    if(*t<0.)*t=fmax(a->low_min,a->low_scale*(*t));
    else if(*t>1.)*t=fmin(a->high_max,(*t-1.)*a->high_scale+1.);
}
int rf2_rt_lookup_query(const rf2_rt_lookup *l,const double q[3],float out[52],double c[4]){
    if(!shape(l)||!finite_array(q,3)||(!out&&!c))return -1;
    size_t base[3],index[8];double f[3],weights[8];
    for(int a=0;a<3;++a)interval(&l->axes[a],q[a],&base[a],&f[a]);
    double p=f[0],t=f[1],r=f[2],a=(1.-t)*(1.-p),b=(1.-p)*t,d=(1.-t)*p;
    weights[0]=a*(1.-r);weights[1]=a*r;weights[2]=b*(1.-r);weights[3]=b*r;
    weights[4]=d*(1.-r);weights[5]=d*r;weights[6]=(t*p)*(1.-r);weights[7]=(t*p)*r;
    for(int n=0;n<8;++n){
        size_t ip=base[0]+(l->axes[0].count>1?((n>>2)&1):0);
        size_t it=base[1]+(l->axes[1].count>1?((n>>1)&1):0);
        size_t ir=base[2]+(l->axes[2].count>1?(n&1):0);
        index[n]=(ip*l->axes[1].count+it)*l->axes[2].count+ir;
    }
    for(int j=0;out&&j<52;++j){
        float w=(float)weights[0];float v=w*l->runtime52[index[0]*52+j];
        for(int n=1;n<8;++n){w=(float)weights[n];float product=w*l->runtime52[index[n]*52+j];v=v+product;}
        out[j]=v;if(!isfinite(v))return -2;
    }
    for(int j=0;c&&j<4;++j){
        c[j]=(double)l->runtime52[index[0]*52+8+j]*weights[0];
        for(int n=1;n<8;++n)c[j]=c[j]+(double)l->runtime52[index[n]*52+8+j]*weights[n];
        if(!isfinite(c[j]))return -2;
    }
    return 0;
}
static int valid_ring(const rf2_rt_ring *s){
    return s&&finite_array(s->position,3)&&finite_array(s->velocity,3)&&
        finite_array(s->orientation,9)&&finite_array(s->momentum,3)&&
        finite_array(s->angular_velocity,3)&&isfinite(s->inverse_mass)&&
        finite_array(s->principal_inertia,3)&&finite_array(s->inverse_principal_inertia,3)&&
        finite_array(s->inverse_world_inertia,6);
}
static void cross(const double a[3],const double b[3],double o[3]){
    o[0]=a[1]*b[2]-a[2]*b[1];o[1]=a[2]*b[0]-a[0]*b[2];o[2]=a[0]*b[1]-a[1]*b[0];
}
static void jmul(const double j[6],const double v[3],int first_y,int last_y,double o[3]){
    double x=v[0],y=v[1],z=v[2];
    o[0]=(first_y?(y*j[1]+x*j[0]):(x*j[0]+y*j[1]))+z*j[3];
    o[1]=(y*j[2]+x*j[1])+z*j[4];
    o[2]=(last_y?(y*j[4]+x*j[3]):(x*j[3]+y*j[4]))+z*j[5];
}
int rf2_rt_ring_impulse(const rf2_rt_ring *s,double dt,const double f[3],const double t[3],rf2_rt_ring *out){
    if(!valid_ring(s)||!isfinite(dt)||!finite_array(f,3)||!finite_array(t,3)||!out)return -1;
    rf2_rt_ring z=*s;double scale=dt*s->inverse_mass;
    for(int i=0;i<3;++i){z.velocity[i]=scale*f[i]+s->velocity[i];z.momentum[i]=dt*t[i]+s->momentum[i];}
    jmul(s->inverse_world_inertia,z.momentum,0,0,z.angular_velocity);
    if(!valid_ring(&z))return -2;
    *out=z;return 0;
}
static void orthogonalize(double o[9]){
    double a=o[0],b=o[1],c=o[2],d=o[3],e=o[4],f=o[5],g=o[6],h=o[7],i=o[8];
    double x=a+(i*e-h*f),y=(g*f-d*i)+b,z=(d*h-g*e)+c;
    double scale=.75-((x*x+y*y)+z*z)*.0625;x=x*scale;y=scale*y;z=scale*z;
    double u=(c*h-b*i)+d,v=(a*i-c*g)+e,w=(b*g-a*h)+f;
    scale=.75-((v*v+u*u)+w*w)*.0625;u=u*scale;v=v*scale;w=w*scale;
    o[0]=x;o[1]=y;o[2]=z;o[3]=u;o[4]=v;o[5]=w;o[6]=w*y-v*z;o[7]=z*u-w*x;o[8]=v*x-y*u;
}
static void rotate(double o[9],const double axis[3],double angle){
    double si,co,omc;
    if(fabs(angle)<.0377){double q=angle*angle;omc=((q*.001388888888888889-.041666666666666664)*q+.5)*q;
        co=1.-omc;si=(((q*-.0001984126984126984+.008333333333333333)*q-.16666666666666666)*q+1.)*angle;
    }else{si=sin(angle);co=cos(angle);omc=1.-co;}
    double x=axis[0],y=axis[1],z=axis[2],xm=x*omc,ym=y*omc,xz=z*xm,xy=x*ym,yz=z*ym;
    double r[9]={x*xm+co,xy-z*si,xz+y*si,xy+z*si,y*ym+co,yz-x*si,xz-y*si,yz+x*si,(z*omc)*z+co};
    double n[9];
    for(int i=0;i<3;++i)for(int j=0;j<3;++j){
        double a=r[i*3]*o[j],b=r[i*3+1]*o[j+3],c=r[i*3+2]*o[j+6];
        int swap=(i==0&&j==1)||(i==1&&j==0)||(i==1&&j==2)||(i==2&&j==2);
        n[i*3+j]=(swap?(b+a):(a+b))+c;
    }memcpy(o,n,sizeof(n));
}
int rf2_rt_ring_drift(const rf2_rt_ring *s,double dt,rf2_rt_ring *out){
    if(!valid_ring(s)||!isfinite(dt)||!out)return -1;
    rf2_rt_ring z=*s;const double *o=s->orientation,*omega=s->angular_velocity,*j=s->inverse_world_inertia;
    double wx=omega[0],wy=omega[1],wz=omega[2];
    double local[3]={(wx*o[0]+wy*o[3])+wz*o[6],(wy*o[4]+o[1]*wx)+wz*o[7],(wy*o[5]+o[2]*wx)+wz*o[8]};
    double u=local[0]*s->principal_inertia[0],v=local[1]*s->principal_inertia[1],w=local[2]*s->principal_inertia[2];
    z.momentum[0]=(o[1]*v+o[0]*u)+o[2]*w;z.momentum[1]=(v*o[4]+u*o[3])+w*o[5];z.momentum[2]=(v*o[7]+u*o[6])+w*o[8];
    double cr[3],acc[3],left[3],right[3],second[3],projected[3],correction[3],delta[3],turn[3],eff[3];
    cross(omega,z.momentum,cr);jmul(j,cr,0,1,acc);cross(acc,z.momentum,left);cross(omega,cr,right);
    for(int i=0;i<3;++i)second[i]=left[i]+right[i];
    jmul(j,second,1,1,projected);cross(acc,omega,correction);double third=dt*.3333333333333333;
    for(int i=0;i<3;++i)delta[i]=(correction[i]+projected[i])*third-acc[i];
    cross(delta,omega,turn);double sixth=dt*.16666666666666666,half=dt*.5;
    for(int i=0;i<3;++i)eff[i]=(delta[i]+sixth*turn[i])*half+omega[i];
    double squared=(eff[1]*eff[1]+eff[0]*eff[0])+eff[2]*eff[2];
    if(squared!=0.){double mag=sqrt(squared),inv=1./mag,axis[3]={inv*eff[0],eff[1]*inv,eff[2]*inv};
        rotate(z.orientation,axis,dt*mag);z.rotation_counter--;if((z.rotation_counter&127u)==0)orthogonalize(z.orientation);}
    double scaled[9];for(int i=0;i<3;++i)for(int k=0;k<3;++k)scaled[i*3+k]=z.orientation[i*3+k]*s->inverse_principal_inertia[k];
    const int rr[6]={0,0,1,0,1,2},ss[6]={0,1,1,2,2,2};
    for(int k=0;k<6;++k){int a=rr[k]*3,b=ss[k]*3;z.inverse_world_inertia[k]=(scaled[a+1]*z.orientation[b+1]+scaled[a]*z.orientation[b])+scaled[a+2]*z.orientation[b+2];}
    jmul(z.inverse_world_inertia,z.momentum,0,0,z.angular_velocity);
    for(int i=0;i<3;++i)z.position[i]=dt*s->velocity[i]+s->position[i];
    if(!valid_ring(&z))return -2;
    *out=z;return 0;
}
int rf2_rt_ring_step(const rf2_rt_ring *s,double dt,const double f[3],const double t[3],rf2_rt_ring *out){
    rf2_rt_ring z;int code=rf2_rt_ring_impulse(s,dt,f,t,&z);return code?code:rf2_rt_ring_drift(&z,dt,out);
}
static int valid_body(const rf2_rt_body *b){return b&&finite_array(b->position,3)&&finite_array(b->velocity,3)&&finite_array(b->orientation,9)&&finite_array(b->angular_velocity,3)&&finite_array(b->force,3)&&finite_array(b->torque,3);}
static void local_vector(const double B[9],const double v[3],double r[3]){
    double x=v[0],y=v[1],z=v[2];r[0]=(x*B[0]+y*B[3])+z*B[6];r[1]=(y*B[4]+x*B[1])+z*B[7];r[2]=(y*B[5]+x*B[2])+z*B[8];
}
static void world_vector(const double B[9],const double v[3],double r[3]){
    double x=v[0],y=v[1],z=v[2];r[0]=(B[1]*y+B[0]*x)+B[2]*z;r[1]=(B[3]*x+B[4]*y)+B[5]*z;r[2]=(B[6]*x+B[7]*y)+B[8]*z;
}
int rf2_rt_ring_couple(const rf2_rt_body *ring,const rf2_rt_body *body,double dt,const float kf[12],const double s[6],const double d[6],const double heat[8],double old_power,rf2_rt_coupling *out){
    if(!out||!valid_body(ring)||!finite_array(heat,8)||!isfinite(old_power))return -1;
    rf2_rt_coupling z;memset(&z,0,sizeof(z));z.ring=*ring;memcpy(z.sector_heat,heat,sizeof(z.sector_heat));z.damping_power=old_power;
    if(!body){*out=z;return 0;}
    if(!valid_body(body)||!isfinite(dt)||!kf||!finite_array(s,6)||!finite_array(d,6))return -1;
    double k[12];for(int i=0;i<12;++i){k[i]=kf[i];if(!isfinite(k[i]))return -1;}z.body=*body;
    const double *O=ring->orientation,*B=body->orientation;double A[9];
    for(int i=0;i<3;++i)for(int j=0;j<3;++j){double x=O[3*i]*B[3*j],y=O[3*i+1]*B[3*j+1],v=O[3*i+2]*B[3*j+2];
        int swap=(i==0&&j==1)||(i==0&&j==2)||(i==1&&j==0)||(i==2&&j==0);A[i*3+j]=(swap?(y+x):(x+y))+v;}
    double cosine=((A[4]+A[0])+A[8]-1.)*.5;
    if(fabs(cosine)<1.){double theta=acos(cosine),scale=theta/(sin(theta)*2.);z.rotation_vector[0]=(A[7]-A[5])*scale;z.rotation_vector[1]=(A[2]-A[6])*scale;z.rotation_vector[2]=(A[3]-A[1])*scale;}
    else if(cosine<=0.)z.rotation_vector[0]=3.141592653589793;
    double delta[3],vel[3],om[3],u[3],v[3],w[3],a[3],dv[3],dw[3];
    for(int i=0;i<3;++i){delta[i]=ring->position[i]-body->position[i];vel[i]=ring->velocity[i]-body->velocity[i];om[i]=ring->angular_velocity[i]-body->angular_velocity[i];}
    local_vector(B,delta,u);local_vector(B,vel,v);local_vector(B,om,w);local_vector(B,z.rotation_vector,a);
    for(int i=0;i<3;++i){dv[i]=v[i]*d[i];dw[i]=w[i]*d[i+3];}
    double *f=z.local_force,*t=z.local_torque;
    f[0]=(k[1]*a[0]+k[0]*u[0])*s[0]+dv[0];f[1]=(((k[2]*u[1]+k[3]*u[2])+k[4]*a[1])+k[5]*a[2])*s[1]+dv[1];f[2]=(((-k[3]*u[1]+k[2]*u[2])+(-k[5])*a[1])+k[4]*a[2])*s[2]+dv[2];
    t[0]=(k[7]*a[0]+k[6]*u[0])*s[3]+dw[0];t[1]=(((k[8]*u[1]+k[9]*u[2])+k[10]*a[1])+k[11]*a[2])*s[4]+dw[1];t[2]=(((-k[9]*u[1]+k[8]*u[2])+(-k[11])*a[1])+k[10]*a[2])*s[5]+dw[2];
    z.damping_power=((w[0]*dw[0]+dw[1]*w[1])+dw[2]*w[2])+((v[0]*dv[0]+dv[1]*v[1])+dv[2]*v[2]);
    world_vector(B,f,z.world_force);world_vector(B,t,z.world_torque);
    double x=delta[0],y=delta[1],zz=delta[2],fx=z.world_force[0],fy=z.world_force[1],fz=z.world_force[2];
    double corr[3]={(zz*fy-y*fz)+z.world_torque[0],(x*fz-zz*fx)+z.world_torque[1],(y*fx-x*fy)+z.world_torque[2]};
    for(int i=0;i<3;++i){z.ring.force[i]=ring->force[i]-z.world_force[i];z.ring.torque[i]=ring->torque[i]-corr[i];z.body.force[i]=z.world_force[i]+body->force[i];z.body.torque[i]=z.world_torque[i]+body->torque[i];}
    double energy=z.damping_power*dt;for(int i=0;i<8;++i)z.sector_heat[i]=energy+heat[i];
    if(!valid_body(&z.ring)||!valid_body(&z.body)||!finite_array(z.sector_heat,8)||!isfinite(z.damping_power))return -2;
    *out=z;return 0;
}
static double pressure_power(double base,double exponent){
    double x=base-1.;
    if(fabs(x)<.00072&&fabs(exponent)<10.){
        double z=((1.-(.5-(.3333333333333333-(.25-x*.2)*x)*x)*x)*x)*exponent;
        return ((((z*.008333333333333333+.041666666666666664)*z+.16666666666666666)*z+.5)*z+1.)*z+1.;
    }return base>=0.?pow(base,exponent):-pow(-base,exponent);
}
static int cv_valid(const rf2_rt_heat_capacity *c){
    if(!c||!c->count||c->count>SIZE_MAX/2||!finite_array(c->axis_pairs,c->count*2)||!finite_array(c->values,c->count)||!finite_array(c->boundary,4))return 0;
    for(size_t i=1;i<c->count;++i)if(c->axis_pairs[(i-1)*2]>=c->axis_pairs[i*2])return 0;
    return 1;
}
static double cv_eval(const rf2_rt_heat_capacity *c,double t){
    if(c->count==1)return c->values[0];
    size_t i=0;
    while(i+1<c->count&&c->axis_pairs[(i+1)*2]<=t)++i;
    if(i>c->count-2)i=c->count-2;
    double f=(t-c->axis_pairs[i*2])*c->axis_pairs[i*2+1];
    if(f<0.)f=fmax(c->boundary[1],c->boundary[0]*f);else if(f>1.)f=fmin(c->boundary[3],(f-1.)*c->boundary[2]+1.);
    return (c->values[i+1]-c->values[i])*f+c->values[i];
}
int rf2_rt_heat_capacity_query(const rf2_rt_heat_capacity *table, double temperature, double *out) {
    if (!out || !isfinite(temperature) || !cv_valid(table)) return -1;
    double value = cv_eval(table, temperature);
    if (!isfinite(value) || value <= 0.) return -2;
    *out = value;
    return 0;
}
static int lookup_volume(const rf2_rt_lookup *l,double p,double t,double w,double load,double *v){
    double q[3]={p-101325.,t,w},c[4];int code=rf2_rt_lookup_query(l,q,NULL,c);if(code)return code;
    *v=((c[3]*load+c[2])*load+c[1])*load+c[0];return isfinite(*v)&&*v>0.?0:-2;
}
int rf2_rt_gas_update(const rf2_rt_gas *s,int thermal,const rf2_rt_heat_capacity *cv,double factor,const rf2_rt_lookup *l,double carcass,double rotation,double load,rf2_rt_gas *out){
    if(!s||!out||(thermal!=0&&thermal!=1)||!isfinite(s->volume)||!isfinite(s->amount)||!isfinite(s->temperature)||!isfinite(s->absolute_pressure)||
       s->volume<=0.||s->amount<=0.||s->temperature<=0.||s->absolute_pressure<=0.||!isfinite(factor)||!isfinite(carcass)||!isfinite(rotation)||!isfinite(load))return -1;
    if(!thermal){*out=*s;return 0;}if(!cv_valid(cv)||!shape(l))return -1;
    double initial=((s->amount*8.31447215)*s->temperature)/s->volume,inv=1./initial,p=initial,temp=s->temperature;
    for(int i=0;i<4;++i){
        double specific=cv_eval(cv,(s->temperature+temp)*.5);if(!isfinite(specific)||specific<=0.)return -2;
        double gamma=(specific+factor*8.31447215)/specific;if(!isfinite(gamma)||gamma<=0.)return -2;
        double exp=-1./gamma,v,v1;int code=lookup_volume(l,p,carcass,rotation,load,&v);if(code)return code;
        double residual=v-pressure_power(inv*p,exp)*s->volume,probe=p+1.;
        code=lookup_volume(l,probe,carcass,rotation,load,&v1);if(code)return code;
        double slope=(v1-pressure_power(probe*inv,exp)*s->volume)-residual;if(!isfinite(slope)||slope==0.)return -2;
        p=p-residual/slope;if(!isfinite(p)||p<=0.)return -2;
        temp=pressure_power(p*inv,(1.-gamma)*exp)*s->temperature;
        if(!isfinite(temp)||temp<=0.)return -2;
    }
    double vol;int code=lookup_volume(l,p,carcass,rotation,load,&vol);if(code)return code;
    rf2_rt_gas z={vol,s->amount,temp,p};*out=z;return 0;
}
