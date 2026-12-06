/* Ordered whole-mesh wrapper around the independently checked hex kernel.
   Rotation formulas follow qsa_bulk.py. Compile without reassociation/FMA. */
#include <stdint.h>
#include <xmmintrin.h>
#include "rf2_bulk.c"

static void cross3(const double*a,const double*b,double*out){
 out[0]=a[1]*b[2]-a[2]*b[1];out[1]=a[2]*b[0]-a[0]*b[2];out[2]=a[0]*b[1]-a[1]*b[0];
}
static double norm9(const double*a){
 double n=a[0]*a[0];for(int j=1;j<9;j++)n=n+a[j]*a[j];return n;
}
static int polar9(double*a){
 double n=norm9(a);
 for(int k=0;k<100;k++){
  if(!isfinite(n)||n<=0.)return -1;
  double b[9]={a[8]*a[4]-a[7]*a[5],a[6]*a[5]-a[3]*a[8],a[3]*a[7]-a[6]*a[4],
   a[2]*a[7]-a[1]*a[8],a[0]*a[8]-a[6]*a[2],a[6]*a[1]-a[0]*a[7],
   a[5]*a[1]-a[4]*a[2],a[3]*a[2]-a[0]*a[5],a[0]*a[4]-a[3]*a[1]};
  double divisor=b[0]*a[0]+b[1]*a[1]+b[2]*a[2];
  if(!isfinite(divisor)||divisor==0.)return -2;
  double reciprocal=1./divisor;for(int j=0;j<9;j++)b[j]=b[j]*reciprocal;
  double ratio=norm9(b)/n;if(!isfinite(ratio)||ratio<=0.)return -3;
  double factor=sqrt(sqrt(ratio)),invfactor=.5/factor,direct=factor*.5;
  a[0]=direct*a[0]+invfactor*b[0];
  for(int j=1;j<9;j++)a[j]=invfactor*b[j]+direct*a[j];
  n=norm9(a);if(!isfinite(n))return -4;
  if(!(1.430511474609375e-6<fabs(n-3.)))return 0;
 }
 return -5;
}
static int mirror_matrix(double p[4][3],const double*g,double*a){
 double edges[3][3],v[2][3],raw[4][3],normal[4][3],height[4];
 for(int i=0;i<3;i++)for(int c=0;c<3;c++)edges[i][c]=p[i+1][c]-p[0][c];
 for(int c=0;c<3;c++){v[0][c]=p[2][c]-p[1][c];v[1][c]=p[3][c]-p[1][c];}
 cross3(v[0],v[1],raw[0]);cross3(edges[2],edges[1],raw[1]);
 cross3(edges[0],edges[2],raw[2]);cross3(edges[1],edges[0],raw[3]);
 for(int f=0;f<4;f++){
  float x=(float)raw[f][0],y=(float)raw[f][1],z=(float)raw[f][2];
  float xx=x*x,yy=y*y,zz=z*z;
  float n=(f==1?yy+xx:xx+yy)+zz;
  double r=(double)_mm_cvtss_f32(_mm_rsqrt_ss(_mm_set_ss(n)));
  if(!isfinite(r)||r<=0.)return -6;
  for(int c=0;c<3;c++)normal[f][c]=r*raw[f][c];
 }
 for(int f=0;f<4;f++){
  const double*e=edges[f<2?0:f-1];const double*n=normal[f];
  double h=(n[1]*e[1]+n[0]*e[0])+e[2]*n[2];height[f]=f==0?-h:h;
 }
 int selected=0;for(int i=1;i<4;i++)if(height[i]<height[selected])selected=i;
 double scale=(height[selected]+1.1920928955078125e-7)*2.;
 for(int c=0;c<3;c++)p[selected][c]=p[selected][c]-scale*normal[selected][c];
 for(int c=0;c<3;c++)for(int col=0;col<3;col++){
  double v=p[1][c]*g[3+col]+p[0][c]*g[col];v=v+p[2][c]*g[6+col];
  a[3*c+col]=v+p[3][c]*g[9+col];
 }
 return 0;
}
static int rotation(const double*hex,const int*ix,const double*g,double*a){
 double p[4][3];for(int i=0;i<4;i++)for(int c=0;c<3;c++)p[i][c]=hex[3*ix[i]+c];
 for(int c=0;c<3;c++)for(int col=0;col<3;col++){
  int first=c==0?0:1,second=c==0?1:0;
  double v=p[first][c]*g[3*first+col];v=v+p[second][c]*g[3*second+col];
  v=v+p[2][c]*g[6+col];a[3*c+col]=v+p[3][c]*g[9+col];
 }
 double det=(a[3]*a[2]-a[0]*a[5])*a[7]+(a[5]*a[1]-a[4]*a[2])*a[6]+(a[0]*a[4]-a[3]*a[1])*a[8];
 if(!isfinite(det))return -7;
 if(det<=0.){int error=mirror_matrix(p,g,a);if(error)return error;}
 return polar9(a);
}

/* Cells arrive in color0..7/insertion order; shared nodes accumulate serially.
   records: 10*(rotation9,gradients12,lambda,mu) per cell; maps:10*12. */

typedef struct {
 uint32_t node_count;
 const uint32_t *indices;
 const double *positions,*reference,*scales,*maps,*prepared;
 double *records,*out;
 int refresh;
} rf2_bulk_job;

static inline int rf2_bulk_cell(const rf2_bulk_job *j,uint32_t cell){
 const uint32_t node_count=j->node_count;
 const uint32_t *indices=j->indices;
 const double *positions=j->positions,*reference=j->reference,*scales=j->scales;
 const double *maps=j->maps,*prepared=j->prepared;
 double *records=j->records,*out=j->out;
 int refresh=j->refresh;
  double p[24],old[24],f[24];const uint32_t*ix=indices+8*cell;
  for(int i=0;i<8;i++){
   if(ix[i]>=node_count)return -8;
   for(int c=0;c<3;c++){p[3*i+c]=positions[3*ix[i]+c];old[3*i+c]=out[3*ix[i]+c];}
  }
  double*r=records+230*cell;
  if(refresh)for(int t=0;t<10;t++){int e=rotation(p,tet[t],maps+120*cell+12*t,r+23*t);if(e)return e;}
  int e=prepared?rf2_hex_force_impl(p,0,0.,r,old,f,prepared+(size_t)RF2_HEX_PREPARED_CELL*cell,1):
                 rf2_hex_force(p,reference+24*cell,scales[cell],r,old,f);
  if(e)return -9;
  for(int i=0;i<8;i++)for(int c=0;c<3;c++)out[3*ix[i]+c]=f[3*i+c];
 return 0;
}

typedef struct rf2_bulk_workers rf2_bulk_workers;
#if defined(RF2_PATCH_WINDOWS_WORKERS)
#include "rf2_bulk_windows_workers.h"
#endif

static int rf2_bulk_batch_impl(uint32_t node_count,uint32_t cell_count,
 const uint32_t*indices,const double*positions,const double*reference,
 const double*scales,double*records,const double*maps,const double*initial,
 double*out,int refresh,const uint32_t*group_ends,double*snapshots,
 const double*prepared,rf2_bulk_workers*workers){
 for(uint32_t j=0;j<3*node_count;j++)out[j]=initial[j];
 const rf2_bulk_job job = {
  node_count,indices,positions,reference,scales,maps,prepared,records,out,refresh
 };
#if defined(RF2_PATCH_WINDOWS_WORKERS)
 if(workers && !snapshots) return rf2_bulk_parallel(workers,&job,group_ends);
#else
 (void)workers;
#endif
 int color=0;
 for(uint32_t cell=0;cell<cell_count;cell++){
  int error=rf2_bulk_cell(&job,cell);
  if(error)return error;
  while(color<8 && cell+1==group_ends[color]){
   if(snapshots)for(uint32_t j=0;j<3*node_count;j++)snapshots[(size_t)color*3*node_count+j]=out[j];
   color++;
  }
 }
 return 0;
}

__declspec(dllexport) int rf2_bulk_batch(uint32_t node_count,uint32_t cell_count,
 const uint32_t*indices,const double*positions,const double*reference,
 const double*scales,double*records,const double*maps,const double*initial,
 double*out,int refresh,const uint32_t*group_ends,double*snapshots){
 return rf2_bulk_batch_impl(node_count,cell_count,indices,positions,reference,scales,records,maps,
                            initial,out,refresh,group_ends,snapshots,0,NULL);
}
