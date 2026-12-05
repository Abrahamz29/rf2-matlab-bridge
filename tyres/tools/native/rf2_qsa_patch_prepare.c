#include "rf2_qsa_patch_prepare.h"
#include <math.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>

static int prepare_dimensions(int nodes){
 return nodes>=3&&(size_t)nodes<=SIZE_MAX/(10u*13u*4u*sizeof(double));
}
static int prepare_finite(const double *p,size_t n){
 if(!p)return 0;
 for(size_t i=0;i<n;i++)if(!isfinite(p[i]))return 0;
 return 1;
}
static size_t record_offset(int test,int node,int circum,int nodes){
 return (((size_t)test*nodes+node)*13+circum)*4;
}

RF2_PATCH_PREPARE_API int rf2_patch_raw_samples(int nodes,
 const double *prepared,const double *xyz,const double *loads,
 const double *heights,const double *normals,double *raw){
 if(!prepare_dimensions(nodes)||!raw)return -401;
 size_t samples=(size_t)10*nodes*13;
 if(!prepare_finite(prepared,samples)||!prepare_finite(xyz,samples*3)||
    !prepare_finite(loads,samples)||!prepare_finite(heights,10)||
    !prepare_finite(normals,30))return -401;
 for(int test=0;test<10;test++){
  double nx=normals[3*test],ny=normals[3*test+1],nz=normals[3*test+2];
  for(int node=0;node<nodes;node++)for(int circ=0;circ<13;circ++){
   size_t sample=((size_t)test*nodes+node)*13+circ;
   double x=xyz[sample*3],y=xyz[sample*3+1],z=xyz[sample*3+2];
   double penetration=heights[test]-((y*ny+nx*x)+z*nz);
   if(!isfinite(penetration))return -402;
   raw[sample*4]=prepared[sample];raw[sample*4+1]=penetration;
   raw[sample*4+2]=loads[sample];raw[sample*4+3]=0.;
  }
 }
 return 0;
}

RF2_PATCH_PREPARE_API int rf2_patch_prepare_records(int nodes,int sections,
 const double *profile_xy,const double *raw,double *areas,double *processed){
 if(!prepare_dimensions(nodes)||sections<13||!areas||!processed)return -401;
 size_t length=(size_t)10*nodes*13*4;
 if(!prepare_finite(profile_xy,(size_t)nodes*2)||!prepare_finite(raw,length))return -401;
 if(raw!=processed)memcpy(processed,raw,length*sizeof(double));
 for(int node=0;node<nodes;node++){
  double x=profile_xy[2*(size_t)node],y=profile_xy[2*(size_t)node+1],local=0.;
  if(node){
   double px=profile_xy[2*(size_t)(node-1)],py=profile_xy[2*(size_t)(node-1)+1];
   double dx=px-x,dy=py-y;
   local=sqrt(dy*dy+dx*dx)*0.5*(((fabs(y)+fabs(py))*0.5*6.283185307179586)/sections);
  }
  if(node+1<nodes){
   double nx=profile_xy[2*(size_t)(node+1)],ny=profile_xy[2*(size_t)(node+1)+1];
   double dx=nx-x,dy=ny-y;
   local=local+sqrt(dy*dy+dx*dx)*0.5*(((fabs(ny)+fabs(y))*0.5*6.283185307179586)/sections);
  }
  if(!isfinite(local))return -402;
  areas[node]=local;
  double inverse=local<=0.?0.:1./local;
  for(int test=9;test>=0;test--)for(int circ=0;circ<13;circ++){
   size_t here=record_offset(test,node,circ,nodes);
   double value=inverse*processed[here+2];
   if(value<=0.&&test<8){
    size_t next=record_offset(test+1,node,circ,nodes),after=record_offset(test+2,node,circ,nodes);
    double next_value=processed[next+3],after_value=processed[after+3];
    value=next_value*2.-after_value;
    double here_x=processed[here],next_x=processed[next],after_x=processed[after];
    if(here_x<next_x&&next_x<after_x)
     value=((here_x-next_x)/(after_x-next_x))*(after_value-next_value)+next_value;
    if(value>0.)value=0.;
   }
   if(!isfinite(value))return -402;
   processed[here+3]=value;
  }
 }
 for(int profile=0;profile<nodes;profile++){
  int direction=profile<nodes/2?1:-1;
  int far_endpoint=direction>0?nodes-1:0;
  for(int circum=0;circum<13;circum++){
   if(processed[record_offset(9,profile,circum,nodes)+3]!=0.)continue;
   for(int offset=0;offset<13;offset++){
    int candidate_circum=(circum+(circum<=5?offset:13-offset))%13;
    int candidate_profile=profile+direction,found=0;
    while(candidate_profile!=far_endpoint){
     if(processed[record_offset(9,candidate_profile,candidate_circum,nodes)+3]>0.){
      for(int test=0;test<10;test++){
       size_t target=record_offset(test,profile,circum,nodes);
       size_t source=record_offset(test,candidate_profile,candidate_circum,nodes);
       for(int field=0;field<4;field++)processed[target+field]=processed[source+field];
      }
      found=1;break;
     }
     candidate_profile+=direction;
    }
    if(found)break;
   }
  }
 }
 return 0;
}

RF2_PATCH_PREPARE_API int rf2_patch_materials(int nodes,
 const double *processed,double *materials){
 if(!prepare_dimensions(nodes)||!materials||
    !prepare_finite(processed,(size_t)10*nodes*13*4))return -401;
 for(int node=0;node<nodes;node++)for(int test=0;test<10;test++)for(int circ=0;circ<13;circ++){
  size_t source=record_offset(test,node,circ,nodes),target=(((size_t)node*10+test)*13+circ)*2;
  materials[target]=processed[source];materials[target+1]=processed[source+3];
 }
 return 0;
}
