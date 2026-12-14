/* Additive persistent workspace. The legacy block entry point is retained
   unchanged through this include. Build with the same strict scalar flags. */
#include "rf2_qsa_patch_workspace.h"
#ifdef _WIN32
#define RF2_PATCH_WINDOWS_WORKERS
#endif
#include "rf2_qsa_fast_block_v4.c"
#ifdef RF2_PATCH_WINDOWS_WORKERS
#undef RF2_PATCH_WINDOWS_WORKERS
#endif
#include <limits.h>

/* Six xyz buffers, contact loads and per-node norms for ordered reduction. */
#define PATCH_WORDS_PER_NODE 20u

struct rf2_patch_workspace {
 rf2_patch_config config;
 rf2_patch_initial current;
 int count,capacity_count,error,complete;
 uint32_t capacity_cells;
 double *storage,*records,*prepared;
 rf2_bulk_workers *workers;
 double *p,*v,*old,*next_p,*next_v,*next_f,*contact;
 double metric[5];
 int status[6];
};

static int patch_finite(const double *p,size_t n){
 if(!p)return 0;
 for(size_t i=0;i<n;i++)if(!isfinite(p[i]))return 0;
 return 1;
}

RF2_PATCH_API void rf2_patch_destroy(rf2_patch_workspace *w){
 if(!w)return;
#ifdef _WIN32
 rf2_bulk_workers_destroy(w->workers);
#endif
 free(w->storage);free(w->records);free(w->prepared);free(w);
}

static int patch_validate(const rf2_patch_config *c,
 const rf2_patch_initial *s,const double *p,const double *v,const double *f,
 const double *contact,const double *records,int *count_out){
 if(!c||!s||c->N<2||c->L<2||c->S<4||(c->S&1)||
    c->N>INT_MAX/c->L||c->N*c->L>INT_MAX/c->S)return -301;
 int count=c->N*c->L*c->S;
 if(count>INT_MAX/3||(size_t)count>SIZE_MAX/(PATCH_WORDS_PER_NODE*sizeof(double))||
    !c->cell_count||(size_t)c->cell_count>SIZE_MAX/(230*sizeof(double))||
    (size_t)c->cell_count>SIZE_MAX/(RF2_HEX_PREPARED_CELL*sizeof(double))||
    c->stagnant_limit<0||(c->getters_per_block!=0&&c->getters_per_block!=2)||
    s->steps<0||!isfinite(c->cutoff)||!isfinite(c->fraction)||
    !isfinite(c->plane_offset)||!isfinite(c->inner_pressure)||
    !isfinite(c->outer_pressure)||!isfinite(c->step_factor)||
    !isfinite(c->time_scale)||!isfinite(c->threshold)||
    c->step_factor<0.||c->time_scale<0.||c->threshold<0.||
    !isfinite(s->ramp)||s->ramp<0.||s->ramp>1.||!isfinite(s->damping)||
    !isfinite(s->previous_mean)||!isfinite(s->previous_previous_mean)||
    !isfinite(s->reference_mean)||!c->indices||!c->ends)return -301;
 size_t cells=c->cell_count,length=(size_t)count*3;
 if(!patch_finite(c->m,count)||!patch_finite(c->g,c->N)||
    !patch_finite(c->loads,10)||!patch_finite(c->reference,cells*24)||
    !patch_finite(c->scales,cells)||!patch_finite(c->maps,cells*120)||
    !patch_finite(c->links,(size_t)c->N*32)||
    !patch_finite(c->anchor_targets,length)||!patch_finite(c->anchor_k,c->N)||
    !patch_finite(c->plane_k,c->N)||!patch_finite(c->normal,3)||
    !patch_finite(p,length)||!patch_finite(v,length)||!patch_finite(f,length)||
    !patch_finite(contact,count)||!patch_finite(records,cells*230))return -301;
 for(int i=0;i<count;i++)if(c->m[i]<=0.)return -301;
 for(size_t i=0;i<cells*8;i++)if(c->indices[i]>=(uint32_t)count)return -301;
 for(int i=0;i<8;i++)if(c->ends[i]>c->cell_count||
       (i&&c->ends[i]<c->ends[i-1]))return -301;
 if(c->ends[0]==0||c->ends[7]!=c->cell_count)return -301;
 *count_out=count;return 0;
}

static void patch_initialize(rf2_patch_workspace *w,const rf2_patch_config *c,
 const rf2_patch_initial *s,const double *p,const double *v,const double *f,
 const double *contact,const double *records,int count){
 size_t cells=c->cell_count,length=(size_t)count*3;
 w->config=*c;w->current=*s;w->count=count;
 w->error=0;w->complete=0;
 memset(w->metric,0,sizeof(w->metric));memset(w->status,0,sizeof(w->status));
 /* Advance swaps these pointers. Always restore the original layout before
    loading the next test, including after an odd number of integrated steps. */
 w->p=w->storage;w->v=w->p+length;w->old=w->v+length;
 w->next_p=w->old+length;w->next_v=w->next_p+length;
 w->next_f=w->next_v+length;w->contact=w->next_f+length;
 memcpy(w->p,p,length*sizeof(double));memcpy(w->v,v,length*sizeof(double));
 memcpy(w->old,f,length*sizeof(double));memcpy(w->contact,contact,(size_t)count*sizeof(double));
 memcpy(w->records,records,cells*230*sizeof(double));
 for(size_t cell=0;cell<cells;cell++)
  rf2_hex_prepare(c->reference+24*cell,c->scales[cell],records+230*cell,
                 w->prepared+RF2_HEX_PREPARED_CELL*cell);
 w->status[0]=s->steps;w->status[4]=(int)s->step_counter;
}

RF2_PATCH_API int rf2_patch_create(const rf2_patch_config *c,
 const rf2_patch_initial *s,const double *p,const double *v,const double *f,
 const double *contact,const double *records,rf2_patch_workspace **out){
 if(!out)return -301;
 *out=NULL;
 int count=0,code=patch_validate(c,s,p,v,f,contact,records,&count);
 if(code)return code;
 size_t cells=c->cell_count;
 rf2_patch_workspace *w=(rf2_patch_workspace*)calloc(1,sizeof(*w));
 if(!w)return -302;
 w->storage=(double*)malloc((size_t)count*PATCH_WORDS_PER_NODE*sizeof(double));
 w->records=(double*)malloc(cells*230*sizeof(double));
 w->prepared=(double*)malloc(cells*RF2_HEX_PREPARED_CELL*sizeof(double));
 if(!w->storage||!w->records||!w->prepared){rf2_patch_destroy(w);return -302;}
 w->capacity_count=count;w->capacity_cells=c->cell_count;
 patch_initialize(w,c,s,p,v,f,contact,records,count);
 *out=w;return 0;
}

static int patch_overlap(const void *p,size_t bytes,const void *base,size_t extent){
 uintptr_t a=(uintptr_t)p,b=(uintptr_t)base;
 return a>=b ? a-b<extent : b-a<bytes;
}

static int patch_owned(const rf2_patch_workspace *w,const void *p,size_t bytes){
 return patch_overlap(p,bytes,w->storage,(size_t)w->capacity_count*PATCH_WORDS_PER_NODE*sizeof(double))||
        patch_overlap(p,bytes,w->records,(size_t)w->capacity_cells*230*sizeof(double))||
        patch_overlap(p,bytes,w->prepared,(size_t)w->capacity_cells*RF2_HEX_PREPARED_CELL*sizeof(double));
}

RF2_PATCH_API unsigned rf2_patch_max_worker_count(void){
#ifdef _WIN32
 return RF2_PATCH_MAX_WORKER_LANES;
#else
 return 1u;
#endif
}

RF2_PATCH_API int rf2_patch_set_worker_count(rf2_patch_workspace *w,unsigned lanes){
 if(!w||lanes<1||lanes>rf2_patch_max_worker_count())return -308;
#ifdef _WIN32
 if(w->workers&&w->workers->lanes==lanes&&!w->workers->unusable)return 0;
 rf2_bulk_workers *next=NULL;
 if(lanes>1){
  int code=rf2_bulk_workers_create(lanes,(uint32_t)w->capacity_count,(uint32_t)w->count,
                                   w->config.cell_count,w->config.indices,w->config.ends,&next);
  if(code)return code;
 }
 rf2_bulk_workers_destroy(w->workers);
 w->workers=next;
 return 0;
#else
 return lanes==1?0:-308;
#endif
}

RF2_PATCH_API int rf2_patch_reset(rf2_patch_workspace *w,const rf2_patch_config *c,
 const rf2_patch_initial *s,const double *p,const double *v,const double *f,
 const double *contact,const double *records){
 if(!w)return -301;
 /* Reject incompatible dimensions before traversing caller arrays. No part of
    the previous test changes until all validation and alias checks pass. */
 if(!c||!s||c->N<2||c->L<2||c->S<4||(c->S&1)||
    c->N>INT_MAX/c->L||c->N*c->L>INT_MAX/c->S)return -301;
 if(c->N*c->L*c->S>w->capacity_count||c->cell_count>w->capacity_cells)return -305;
 int count=0,code=patch_validate(c,s,p,v,f,contact,records,&count);
 if(code)return code;
 size_t cells=c->cell_count,n=(size_t)count;
 if(patch_owned(w,c,sizeof(*c))||patch_owned(w,s,sizeof(*s))||
    patch_owned(w,p,n*3*sizeof(double))||patch_owned(w,v,n*3*sizeof(double))||
    patch_owned(w,f,n*3*sizeof(double))||patch_owned(w,contact,n*sizeof(double))||
    patch_owned(w,records,cells*230*sizeof(double))||
    patch_owned(w,c->m,n*sizeof(double))||patch_owned(w,c->g,(size_t)c->N*sizeof(double))||
    patch_owned(w,c->indices,cells*8*sizeof(uint32_t))||
    patch_owned(w,c->reference,cells*24*sizeof(double))||
    patch_owned(w,c->scales,cells*sizeof(double))||patch_owned(w,c->maps,cells*120*sizeof(double))||
    patch_owned(w,c->ends,8*sizeof(uint32_t))||patch_owned(w,c->links,(size_t)c->N*32*sizeof(double))||
    patch_owned(w,c->anchor_targets,n*3*sizeof(double))||
    patch_owned(w,c->anchor_k,(size_t)c->N*sizeof(double))||
    patch_owned(w,c->plane_k,(size_t)c->N*sizeof(double)))return -305;
#ifdef _WIN32
 if(w->workers){
  if(w->workers->unusable)return -307;
  if(!rf2_bulk_disjoint(w->workers->topology_stamps,(uint32_t)count,c->cell_count,
                       c->indices,c->ends))return -308;
 }
#endif
 patch_initialize(w,c,s,p,v,f,contact,records,count);
 return 0;
}

#ifdef _WIN32
typedef struct {
 double speed_squared;
 int norm_error;
} patch_lane_result;

typedef struct {
 const double *p,*v,*old,*force,*mass;
 double *next_p,*next_v,*norms;
 double dt,damping;
 int count,sample;
 unsigned lanes;
 patch_lane_result *results;
} patch_relax_job;

static int patch_relax_lanes(const void *opaque,uint32_t first,uint32_t last){
 const patch_relax_job *job=opaque;
 for(uint32_t lane=first;lane<last;lane++){
  int begin=(int)((uint64_t)job->count*lane/job->lanes);
  int end=(int)((uint64_t)job->count*(lane+1)/job->lanes);
  int code=rf2_relax_range(begin,end,job->p,job->v,job->old,job->force,job->mass,
                           job->dt,job->damping,job->next_p,job->next_v);
  if(code)return code;
  /* The next damping calculation sees exactly these velocities. Getters
     only replace forces. Maxima compose exactly; sums do not. */
  double speed=rf2_max_speed_squared(job->next_v+3*begin,end-begin);
  int error=0;
  for(int i=begin;i<end;i++){
   double square=rf2_length_squared(job->force+3*i);
   if(!isfinite(square)){error=-203;break;}
   if(job->sample)job->norms[i]=sqrt(square);
  }
  job->results[lane]=(patch_lane_result){speed,error};
 }
 return 0;
}
#endif

RF2_PATCH_API int rf2_patch_advance(rf2_patch_workspace *w,int max_steps){
 if(!w||max_steps<1||max_steps>100||w->current.steps>INT_MAX-max_steps)return -303;
 if(w->error)return w->error;
 if(w->complete)return -304;
 const rf2_patch_config *c=&w->config;
 int N=c->N,L=c->L,S=c->S,count=w->count,steps=w->current.steps;
 const double *m=c->m,*g=c->g,*loads=c->loads,*reference=c->reference;
 const double *scales=c->scales,*maps=c->maps,*links=c->links;
 const double *anchor_targets=c->anchor_targets,*anchor_k=c->anchor_k,*plane_k=c->plane_k;
 const double *normal=c->normal;
 const uint32_t *indices=c->indices,*ends=c->ends;
 uint32_t edge=c->edge,cell_count=c->cell_count;
 double cutoff=c->cutoff,fraction=c->fraction,plane_offset=c->plane_offset;
 double inner_pressure=c->inner_pressure,outer_pressure=c->outer_pressure;
 double step_factor=c->step_factor,time_scale=c->time_scale,threshold=c->threshold;
 int stagnant_limit=c->stagnant_limit,getters_per_block=c->getters_per_block;
 double *p=w->p,*v=w->v,*old=w->old,*next_p=w->next_p,*next_v=w->next_v;
 double *next_f=w->next_f,*contact=w->contact,*records=w->records;
 double ramp=w->current.ramp,damping=w->current.damping,controls[3],reciprocals[8];
 uint32_t history_counter=w->current.history_counter,stagnant_samples=w->current.stagnant_samples;
 double previous_mean=w->current.previous_mean,previous_previous_mean=w->current.previous_previous_mean;
 double reference_mean=w->current.reference_mean;
 double summed=0.,maximum=0.,mean=0.,error=0.,progress=0.;
 double boundary_summed=0.,boundary_maximum=0.,boundary_mean=0.;
 double boundary_error=0.,boundary_progress=0.;
 int complete=0,metric_valid=0,getters=0,refreshes=0,code=0;
 uint32_t step_counter=w->current.step_counter;
#ifdef _WIN32
 rf2_bulk_workers *team=w->workers;
 double speed=team?rf2_max_speed_squared(v,count):0.;
#endif
 for(int iteration=0;iteration<max_steps;iteration++){
  step_counter=(step_counter+1)&0xffffffffu;
  int refresh=(step_counter&31u)==0u;
  code=rf2_qsa_fast_force_impl(N,L,S,p,v,m,g,cutoff,edge,fraction,loads,
       cell_count,indices,reference,scales,records,maps,ends,links,
       anchor_targets,anchor_k,plane_k,normal,plane_offset,
       inner_pressure,outer_pressure,refresh,next_f,contact,reciprocals,w->prepared,w->workers);
  if(code)break;
  refreshes+=refresh;
  int sample=((history_counter+1u)&3u)==0u||(steps+1)%100==0;
  double *norms=NULL;
#ifdef _WIN32
  if(team){
   patch_lane_result results[RF2_PATCH_MAX_WORKER_LANES];
   rf2_relax_controls(step_factor,time_scale,ramp,damping,1,speed,controls);
   norms=contact+count;
   patch_relax_job job={p,v,old,next_f,m,next_p,next_v,norms,
                        controls[1],controls[2],count,sample,team->lanes,results};
   team->mxcsr=_mm_getcsr();
   team->section_job=&job;
   team->section_range=patch_relax_lanes;
   code=rf2_worker_dispatch(team,0,team->lanes);
   team->section_range=NULL;
   team->section_job=NULL;
   if(code)break;
   speed=0.;
   for(unsigned lane=0;lane<team->lanes;lane++){
    if(speed<results[lane].speed_squared)speed=results[lane].speed_squared;
    if(results[lane].norm_error)code=-203;
   }
  }else
#endif
  {
   code=rf2_qsa_fast_relax(count,p,v,old,next_f,m,step_factor,time_scale,
        ramp,damping,1,next_p,next_v,controls);
   if(code)break;
  }
  ramp=controls[0];damping=controls[2];
  double *swap=p;p=next_p;next_p=swap;
  swap=v;v=next_v;next_v=swap;
  swap=old;old=next_f;next_f=swap;
  steps++;
  /* Overflow in the norm is reported after integration and before history
     advances, even on steps without an observation or controller sample. */
  if(code)break;
  if(sample||!norms){
   summed=0.;maximum=0.;
   for(int i=0;i<count;i++){
    double norm=norms?norms[i]:sqrt(rf2_length_squared(old+3*i));
    if(!isfinite(norm)){code=-203;break;}
    if(maximum<=norm)maximum=norm;
    summed=summed+norm;
   }
   if(code)break;
   mean=summed/(double)count;
   error=maximum+mean;
  }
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
   if(getters_per_block){
    code=rf2_qsa_fast_force_impl(N,L,S,p,v,m,g,cutoff,edge,fraction,loads,
         cell_count,indices,reference,scales,records,maps,ends,links,
         anchor_targets,anchor_k,plane_k,normal,plane_offset,
         inner_pressure,outer_pressure,0,next_f,contact,reciprocals,w->prepared,w->workers);
    if(code)break;
    /* Both getters see identical inputs and leave the rotation records
       untouched. Copy the first result into the second getter's buffer. */
    memcpy(old,next_f,(size_t)count*3*sizeof(*old));
    getters+=getters_per_block;
   }
  }
 }

 w->p=p;w->v=v;w->old=old;w->next_p=next_p;w->next_v=next_v;w->next_f=next_f;
 w->current.steps=steps;w->current.step_counter=step_counter;
 w->current.history_counter=history_counter;w->current.stagnant_samples=stagnant_samples;
 w->current.previous_mean=previous_mean;w->current.previous_previous_mean=previous_previous_mean;
 w->current.reference_mean=reference_mean;w->current.ramp=ramp;w->current.damping=damping;
 w->metric[0]=boundary_summed;w->metric[1]=boundary_maximum;w->metric[2]=boundary_mean;
 w->metric[3]=boundary_error;w->metric[4]=boundary_progress;
 w->status[0]=steps;w->status[1]=complete;w->status[2]=metric_valid;
 w->status[3]=getters;w->status[4]=(int)step_counter;w->status[5]=refreshes;
 w->error=code;w->complete=complete;
 return code;
}

RF2_PATCH_API int rf2_patch_get_view(const rf2_patch_workspace *w,rf2_patch_view *out){
 if(!w||!out)return -303;
 out->count=w->count;out->cell_count=w->config.cell_count;
 out->positions=w->p;out->velocities=w->v;out->forces=w->old;
 out->contact=w->contact;out->records=w->records;
 out->control[0]=w->current.ramp;out->control[1]=w->current.damping;
 out->history[0]=(double)w->current.history_counter;out->history[1]=w->current.previous_mean;
 out->history[2]=w->current.previous_previous_mean;out->history[3]=w->current.reference_mean;
 out->history[4]=(double)w->current.stagnant_samples;
 for(int i=0;i<5;i++)out->metric[i]=w->metric[i];
 for(int i=0;i<6;i++)out->status[i]=w->status[i];
 out->error=w->error;return 0;
}
