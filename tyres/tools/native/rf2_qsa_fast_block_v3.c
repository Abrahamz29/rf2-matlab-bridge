/* Optional fixed-control Patch block. Native force/relax kernels are included
   unchanged. Compile with strict scalar FP and no FMA/reassociation. */
#include "rf2_qsa_fast.c"
#include <stdlib.h>
#include <string.h>

/* Only fixed-pressure, target=0, patch-force=0, width=-1, goal<=0 Patch
   cases are admitted by the Python wrapper. All dynamic arrays remain in C
   throughout this bounded block; caller materializes checkpoint tuples once. */
__declspec(dllexport) int rf2_qsa_fast_patch_block_v3(
 int N,int L,int S,const double*m,const double*g,double cutoff,
 uint32_t edge,double fraction,const double*loads,uint32_t cell_count,
 const uint32_t*indices,const double*reference,const double*scales,
 double*records,const double*maps,const uint32_t*ends,const double*links,
 const double*anchor_targets,const double*anchor_k,const double*plane_k,
 const double*normal,double plane_offset,double inner_pressure,
 double outer_pressure,double step_factor,double time_scale,
 double threshold,int stagnant_limit,int start_steps,int max_steps,
 uint32_t initial_step_counter,uint32_t history_counter,
 double previous_mean,double previous_previous_mean,double reference_mean,
 uint32_t stagnant_samples,double initial_ramp,double initial_damping,
 int getters_per_block,const double*initial_p,const double*initial_v,
 const double*initial_force,double*out_p,double*out_v,double*out_force,
 double*out_contact,double*out_control,double*out_history,
 double*out_metric,int*out_status){
 if(N<2||L<2||S<4||(S&1)||max_steps<1||max_steps>100||
    getters_per_block!=0&&getters_per_block!=2||
    start_steps<0||start_steps+max_steps>30000||
    !isfinite(plane_offset)||!isfinite(inner_pressure)||
    !isfinite(outer_pressure)||!isfinite(step_factor)||
    !isfinite(time_scale)||!isfinite(threshold)||
    !isfinite(initial_ramp)||!isfinite(initial_damping)||
    step_factor<0.||time_scale<0.||threshold<0.||
    initial_ramp<0.||initial_ramp>1.)return -201;
 int count=N*L*S, length=3*count, steps=start_steps;
 double *p=(double*)malloc((size_t)length*sizeof(double));
 double *v=(double*)malloc((size_t)length*sizeof(double));
 double *old=(double*)malloc((size_t)length*sizeof(double));
 double *next_p=(double*)malloc((size_t)length*sizeof(double));
 double *next_v=(double*)malloc((size_t)length*sizeof(double));
 double *next_f=(double*)malloc((size_t)length*sizeof(double));
 double *contact=(double*)malloc((size_t)count*sizeof(double));
 if(!p||!v||!old||!next_p||!next_v||!next_f||!contact){
  free(p);free(v);free(old);free(next_p);free(next_v);free(next_f);free(contact);
  return -202;
 }
 memcpy(p,initial_p,(size_t)length*sizeof(double));
 memcpy(v,initial_v,(size_t)length*sizeof(double));
 memcpy(old,initial_force,(size_t)length*sizeof(double));
 double ramp=initial_ramp,damping=initial_damping,controls[3],reciprocals[8];
 double summed=0.,maximum=0.,mean=0.,error=0.,progress=0.;
 double boundary_summed=0.,boundary_maximum=0.,boundary_mean=0.;
 double boundary_error=0.,boundary_progress=0.;
 int complete=0,metric_valid=0,getters=0,refreshes=0,code=0;
 uint32_t step_counter=initial_step_counter;
 for(int iteration=0;iteration<max_steps;iteration++){
  step_counter=(step_counter+1)&0xffffffffu;
  int refresh=(step_counter&31u)==0u;
  code=rf2_qsa_fast_force(N,L,S,p,v,m,g,cutoff,edge,fraction,loads,
       cell_count,indices,reference,scales,records,maps,ends,links,
       anchor_targets,anchor_k,plane_k,normal,plane_offset,
       inner_pressure,outer_pressure,refresh,next_f,contact,reciprocals);
  if(code)break;
  refreshes+=refresh;
  code=rf2_qsa_fast_relax(count,p,v,old,next_f,m,step_factor,time_scale,
       ramp,damping,1,next_p,next_v,controls);
  if(code)break;
  ramp=controls[0];damping=controls[2];
  double *swap=p;p=next_p;next_p=swap;
  swap=v;v=next_v;next_v=swap;
  swap=old;old=next_f;next_f=swap;
  steps++;
  summed=0.;maximum=0.;
  for(int i=0;i<count;i++){
   int j=3*i;double x=old[j],y=old[j+1],z=old[j+2];
   double norm=sqrt((x*x+y*y)+z*z);
   if(!isfinite(norm)){code=-203;break;}
   if(maximum<=norm)maximum=norm;
   summed=summed+norm;
  }
  if(code)break;
  mean=summed/(double)count;
  error=maximum+mean;
  history_counter=(history_counter+1)&0xffffffffu;
  if((history_counter&3u)==0u){
   int reset=mean>1000.&&previous_mean<mean&&
             previous_previous_mean<previous_mean;
   if(reset)ramp=.5;
   double ratio=reference_mean<=0.?0.:mean/reference_mean;
   if(reference_mean<=0.||ratio<=.995||1.005<=ratio){
    stagnant_samples=0;reference_mean=mean;
   }else{
    stagnant_samples=(stagnant_samples+1)&0xffffffffu;
    uint32_t limit=((uint32_t)stagnant_limit+25u)&0xffffffffu;
    if(limit<=stagnant_samples&&ramp>.75)ramp=.75;
   }
   previous_previous_mean=previous_mean;previous_mean=mean;
  }
  if(steps%100==0){
   metric_valid=1;complete=error<=threshold;
   progress=complete?100.:sqrt(threshold/error)*100.;
   boundary_summed=summed;boundary_maximum=maximum;
   boundary_mean=mean;boundary_error=error;
   boundary_progress=progress;
   if(complete)break;
   for(int getter=0;getter<getters_per_block;getter++){
    code=rf2_qsa_fast_force(N,L,S,p,v,m,g,cutoff,edge,fraction,loads,
         cell_count,indices,reference,scales,records,maps,ends,links,
         anchor_targets,anchor_k,plane_k,normal,plane_offset,
         inner_pressure,outer_pressure,0,next_f,contact,reciprocals);
    if(code)break;
    swap=old;old=next_f;next_f=swap;getters++;
   }
   if(code)break;
  }
 }
 if(!code){
  memcpy(out_p,p,(size_t)length*sizeof(double));
  memcpy(out_v,v,(size_t)length*sizeof(double));
  memcpy(out_force,old,(size_t)length*sizeof(double));
  memcpy(out_contact,contact,(size_t)count*sizeof(double));
  out_control[0]=ramp;out_control[1]=damping;
  out_history[0]=(double)history_counter;
  out_history[1]=previous_mean;
  out_history[2]=previous_previous_mean;
  out_history[3]=reference_mean;
  out_history[4]=(double)stagnant_samples;
  out_metric[0]=boundary_summed;out_metric[1]=boundary_maximum;
  out_metric[2]=boundary_mean;out_metric[3]=boundary_error;
  out_metric[4]=boundary_progress;
  out_status[0]=steps;out_status[1]=complete;
  out_status[2]=metric_valid;out_status[3]=getters;
  out_status[4]=(int)step_counter;out_status[5]=refreshes;
 }
 free(p);free(v);free(old);free(next_p);free(next_v);free(next_f);free(contact);
 return code;
}
