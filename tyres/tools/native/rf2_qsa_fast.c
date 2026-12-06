/* Optional complete fixed-pressure force pass. Existing ordered kernels are
   included unchanged. Scalar expressions mirror the Python reference;
   compile without reassociation, vectorization or fused operations. */
#include "rf2_bulk_batch.c"
#include "rf2_qsa_stages.c"

#ifdef RF2_PATCH_WINDOWS_WORKERS
static int rf2_ordered_section_range(const rf2_section_job *job, uint32_t first, uint32_t last)
{
 int n=job->profile_count, l=job->layers, s=job->sections;
 if(rf2_link_range(job->positions,job->velocities,job->forces,job->links,n,l,s,first,last,1))
  return -101;
 if(rf2_pressure_range(job->positions,job->forces,n,l,s,job->inner_pressure,
      job->outer_pressure,first,last,1)) return -102;
 return 0;
}
#endif

static int patch_weight(int s,int S,uint32_t edge,double fraction,double*w){
 uint32_t other=(uint32_t)S-edge;
 if((uint32_t)s<=edge||other<=(uint32_t)s){
  *w=((uint32_t)s==edge||(uint32_t)s==other)?fraction:1.;return 1;
 }
 return 0;
}

static int rf2_qsa_fast_force_impl(int N,int L,int S,
 const double*p,const double*v,const double*m,const double*g,
 double cutoff,uint32_t edge,double fraction,const double*loads,
 uint32_t cell_count,const uint32_t*indices,const double*reference,
 const double*scales,double*records,const double*maps,const uint32_t*ends,
 const double*links,const double*anchor_targets,const double*anchor_k,
 const double*plane_k,const double*normal,double plane_offset,
 double inner_pressure,double outer_pressure,int refresh,
 double*f,double*contact,double*reciprocals,const double*prepared,rf2_bulk_workers*workers){
 if(N<2||L<2||S<4||(S&1))return -100;
 int count=N*L*S;
 double sums[8]={0.,0.,0.,0.,0.,0.,0.,0.};
 for(int s=0;s<S;s++){
  double weight=0.;int selected=patch_weight(s,S,edge,fraction,&weight);
  for(int n=0;n<N;n++){
   if(!(g[n]<cutoff))continue;
   int i=idx(s,L-1,n,N,L,S),j=3*i;
   double x=p[j],y=p[j+1],z=p[j+2],mass=m[i];
   double values[4]={(y*y+z*z)*mass,(x*x+z*z)*mass,(x*x+y*y)*mass,mass};
   for(int c=0;c<4;c++){
    if(selected){double term=c==3?weight*mass:values[c]*weight;sums[c]=sums[c]+term;}
    sums[c+4]=sums[c+4]+values[c];
   }
  }
 }
 for(int c=0;c<8;c++)reciprocals[c]=1./sums[c];
 double angular=loads[0],blend=loads[1];
 double angular_discrete=(angular*(double)S)*0.15915494309189535;
 for(int i=0;i<count;i++){
  int s=i/(L*N),l=(i/N)%L,n=i%N,j=3*i;
  double x=p[j],y=p[j+1],z=p[j+2],mass=m[i];
  int neighbors[4]={idx(s+2,l,n,N,L,S),idx(s+1,l,n,N,L,S),
                    idx(s-1,l,n,N,L,S),idx(s-2,l,n,N,L,S)};
  double centrifugal=(angular*angular)*mass;
  double discrete=-(angular_discrete*angular_discrete)*mass,stencil[3];
  for(int c=0;c<3;c++){
   double a=p[3*neighbors[0]+c],b=p[3*neighbors[1]+c];
   double d=p[3*neighbors[2]+c],e=p[3*neighbors[3]+c];
   stencil[c]=a*0.16666666666666666+b*0.3333333333333333+
             ((d*0.3333333333333333+e*0.16666666666666666)-p[j+c]);
  }
  double fy=centrifugal*y,fz=centrifugal*z;
  double fx=(discrete*stencil[0])*blend;
  fy=(stencil[1]*discrete-fy)*blend+fy;
  fz=(stencil[2]*discrete-fz)*blend+fz;
  if(l==L-1&&g[n]<cutoff){
   double weight=0.;
   if(patch_weight(s,S,edge,fraction,&weight)){
    double scale=(weight*mass)*reciprocals[3];
    fz=fz+scale*loads[3];fy=fy+scale*0.;fx=scale*loads[2]+fx;
   }
   double scale=mass*reciprocals[7];
   fx=fx+loads[4]*scale;fy=fy+loads[5]*scale;fz=fz+loads[6]*scale;
   double xx=x*x;
   if((y*y+z*z)*mass>0.){
    scale=(loads[7]*reciprocals[4])*mass;
    fx=fx+scale*0.;fy=fy+scale*-z;fz=fz+scale*y;
   }
   if((xx+z*z)*mass>0.){
    scale=(loads[8]*reciprocals[5])*mass;
    fx=fx+scale*z;fy=fy+scale*0.;fz=fz+scale*-x;
   }
   if((xx+y*y)*mass>0.){
    scale=(loads[9]*reciprocals[6])*mass;
    fz=fz+scale*0.;fx=fx+scale*-y;fy=fy+scale*x;
   }
  }
  f[j]=fx;f[j+1]=fy;f[j+2]=fz;contact[i]=0.;
 }
 /* The bulk wrapper permits initial==out: its first copy is elementwise. */
 int error=rf2_bulk_batch_impl(count,cell_count,indices,p,reference,scales,records,
                               maps,f,f,refresh,ends,0,prepared,workers);
 if(error)return error;
#ifdef RF2_PATCH_WINDOWS_WORKERS
 if(workers){
  workers->section_job=(rf2_section_job){p,v,links,f,N,L,S,inner_pressure,outer_pressure};
  workers->section_range=rf2_ordered_section_range;
  error=rf2_worker_dispatch(workers,0,(uint32_t)S);
  workers->section_range=NULL;
  if(error){
   if(workers->unusable)return -307;
   /* Reproduce the original public failure code and partial output. This
      path is exceptional; recomputing also resolves errors across sectors
      in their original stage order. Inputs and material remain unchanged. */
   return rf2_qsa_fast_force_impl(N,L,S,p,v,m,g,cutoff,edge,fraction,loads,cell_count,indices,
     reference,scales,records,maps,ends,links,anchor_targets,anchor_k,plane_k,normal,
     plane_offset,inner_pressure,outer_pressure,refresh,f,contact,reciprocals,prepared,NULL);
  }
 }else
#endif
 {
 error=rf2_link_stage(p,v,f,links,N,L,S);if(error)return -101;
 error=rf2_pressure_stage(p,f,N,L,S,inner_pressure,outer_pressure);if(error)return -102;
 }
 for(int s=0;s<S;s++)for(int n=0;n<N;n++)if(anchor_k[n]!=0.){
  double k=anchor_k[n];
  for(int l=0;l<L;l++){
   int j=3*idx(s,l,n,N,L,S);
   f[j]=(anchor_targets[j]-p[j])*k+f[j];
   f[j+1]=k*(anchor_targets[j+1]-p[j+1])+f[j+1];
   f[j+2]=k*(anchor_targets[j+2]-p[j+2])+f[j+2];
  }
 }
 for(int s=0;s<S;s++)for(int n=0;n<N;n++){
  int i=idx(s,L-1,n,N,L,S),j=3*i;
  double depth=plane_offset-((p[j+1]*normal[1]+p[j]*normal[0])+p[j+2]*normal[2]);
  if(depth>0.){
   double magnitude=depth*plane_k[n];contact[i]=magnitude;
   for(int c=0;c<3;c++)f[j+c]=magnitude*normal[c]+f[j+c];
  }
 }
 for(int j=0;j<3*count;j++)if(!isfinite(f[j]))return -103;
 return 0;
}

__declspec(dllexport) int rf2_qsa_fast_force(int N,int L,int S,
 const double*p,const double*v,const double*m,const double*g,
 double cutoff,uint32_t edge,double fraction,const double*loads,
 uint32_t cell_count,const uint32_t*indices,const double*reference,
 const double*scales,double*records,const double*maps,const uint32_t*ends,
 const double*links,const double*anchor_targets,const double*anchor_k,
 const double*plane_k,const double*normal,double plane_offset,
 double inner_pressure,double outer_pressure,int refresh,
 double*f,double*contact,double*reciprocals){
 return rf2_qsa_fast_force_impl(N,L,S,p,v,m,g,cutoff,edge,fraction,loads,cell_count,indices,reference,
    scales,records,maps,ends,links,anchor_targets,anchor_k,plane_k,normal,plane_offset,
    inner_pressure,outer_pressure,refresh,f,contact,reciprocals,0,NULL);
}

__declspec(dllexport) int rf2_qsa_fast_relax(int count,const double*p,const double*v,
 const double*old,const double*f,const double*m,double step_factor,double time_scale,
 double ramp,double damping,int automatic,double*out_p,double*out_v,double*controls){
 double updated_ramp=ramp+0.0002;if(updated_ramp>1.)updated_ramp=1.;
 if(automatic){
  double maximum_squared=0.;
  for(int i=0;i<count;i++){
   int j=3*i;double square=(v[j]*v[j]+v[j+1]*v[j+1])+v[j+2]*v[j+2];
   if(maximum_squared<square)maximum_squared=square;
  }
  damping=.9994-sqrt(maximum_squared)*.001;if(damping<.99)damping=.99;
 }
 double dt=(step_factor*time_scale)*updated_ramp;
 for(int i=0;i<count;i++){
  if(!isfinite(m[i])||m[i]<=0.)return -110;
  double factor=(1./m[i])*dt;
  for(int c=0;c<3;c++){
   int j=3*i+c;
   out_v[j]=damping*v[j]+(f[j]+(f[j]-old[j])*.1)*factor;
   out_p[j]=dt*out_v[j]+p[j];
   if(!isfinite(out_p[j])||!isfinite(out_v[j]))return -111;
  }
 }
 controls[0]=updated_ramp;controls[1]=dt;controls[2]=damping;return 0;
}
