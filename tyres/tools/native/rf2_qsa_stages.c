/* Ordered full-state link and pressure stages; arithmetic mirrors Python reference. */
#include <math.h>
static int idx(int s,int l,int n,int N,int L,int S){return ((s%S+S)%S*L+l)*N+n;}
static inline __attribute__((always_inline)) int rf2_link_range(const double*p,const double*v,double*f,const double*q,int N,int L,int S,
 int lo,int hi,int partitioned){
 const int dn[4]={0,1,1,1};
 const int stride=3*N*L;
 for(int s=0;s<S;s++){
  const int current=s*stride;
  const int next=(s+1==S?0:s+1)*stride;
  const int previous=(s==0?S-1:s-1)*stride;
  const int offsets[4]={next,next,current,previous};
  /* Ownership is by target sector. Wrapped neighboring sectors retain their
     original ascending contribution order, including at the mesh seam. */
  const int own=!partitioned||(s>=lo&&s<hi);
  const int own_next=!partitioned||(next>=lo*stride&&next<hi*stride);
  const int own_previous=!partitioned||(previous>=lo*stride&&previous<hi*stride);
  const int target_owned[4]={own_next,own_next,own,own_previous};
  if(!(own||own_next||own_previous))continue;
  for(int n=0;n<N;n++)for(int k=0;k<4;k++){
   if(n+dn[k]>=N||!(own||target_owned[k]))continue;
   int a=current+3*n,b=offsets[k]+3*(n+dn[k]);const double*c=q+8*(4*n+k);
   double dx=p[b]-p[a],dy=p[b+1]-p[a+1],dz=p[b+2]-p[a+2];
   double len=sqrt(dy*dy+dx*dx+dz*dz);if(len==0.||!isfinite(len))return -1;
   double inv=1./len,normal[3]={inv*dx,dy*inv,dz*inv},ext=len-c[0];
   int compression=ext<0.;double stiff=compression?c[2]:c[1],frac=compression?c[4]:c[3],e;
   if(c[6]!=0.||frac==0.)e=ext*stiff;
   else {double threshold=c[0]*frac,middle=(c[1]-c[2])*c[5]+c[2];
    if(threshold==0.)return -2;
    if(compression?ext>=threshold:ext<=threshold)e=(((ext*.5)/threshold)*(stiff-middle)+middle)*ext;
    else e=(stiff+middle)*threshold*.5+(ext-threshold)*stiff;
   }
   for(int j=0;j<3;j++){if(own)f[a+j]=e*normal[j]+f[a+j];if(target_owned[k])f[b+j]=f[b+j]-e*normal[j];}
   double rx=v[b]-v[a],ry=v[b+1]-v[a+1],rz=v[b+2]-v[a+2];
   double viscous=((rx*normal[0]+ry*normal[1])+rz*normal[2])*c[7];
   for(int j=0;j<3;j++){if(own)f[a+j]=viscous*normal[j]+f[a+j];if(target_owned[k])f[b+j]=f[b+j]-viscous*normal[j];}
  }
 }
 for(int i=lo*stride;i<hi*stride;i++)if(!isfinite(f[i]))return -3;
 return 0;
}
__declspec(dllexport) int rf2_link_stage(const double*p,const double*v,double*f,const double*q,int N,int L,int S){
 return rf2_link_range(p,v,f,q,N,L,S,0,S,0);
}
static inline __attribute__((always_inline)) int rf2_pressure_range(const double*p,double*f,int N,int L,int S,
 double inner,double outer,int lo,int hi,int partitioned){
 const int targets[4][3]={{0,1,2},{0,2,3},{0,1,3},{1,2,3}};
 const int stride=3*N*L;
 for(int s=0;s<S;s++){
  const int current=s*stride,next=(s+1==S?0:s+1)*stride;
  const int own=!partitioned||(s>=lo&&s<hi);
  const int own_next=!partitioned||(next>=lo*stride&&next<hi*stride);
  if(!(own||own_next))continue;
  const int target_owned[4]={own,own_next,own_next,own};
  for(int side=0;side<2;side++)for(int n=0;n<N-1;n++){
   const int offset=3*(n+(side==0?0:L-1)*N);
   int ids[4]={current+offset,next+offset,next+offset+3,current+offset+3};
   double ab[3],ac[3],ad[3],bc[3],bd[3];
   for(int j=0;j<3;j++){ab[j]=p[ids[1]+j]-p[ids[0]+j];ac[j]=p[ids[2]+j]-p[ids[0]+j];ad[j]=p[ids[3]+j]-p[ids[0]+j];bc[j]=p[ids[2]+j]-p[ids[1]+j];bd[j]=p[ids[3]+j]-p[ids[1]+j];}
   const double*us[4]={ab,ac,ab,bc};const double*vs[4]={ac,ad,ad,bd};
   double factor=(side==0?-inner:outer)*0.08333333333333333;
   for(int t=0;t<4;t++){const double*u=us[t],*v=vs[t];double c[3]={factor*(v[2]*u[1]-u[2]*v[1]),factor*(u[2]*v[0]-v[2]*u[0]),factor*(v[1]*u[0]-u[1]*v[0])};
    for(int a=0;a<3;a++)if(target_owned[targets[t][a]])for(int j=0;j<3;j++){int i=ids[targets[t][a]]+j;f[i]=c[j]+f[i];}
   }
  }
 }
 for(int i=lo*stride;i<hi*stride;i++)if(!isfinite(f[i]))return -1;
 return 0;
}

__declspec(dllexport) int rf2_pressure_stage(const double*p,double*f,int N,int L,int S,double inner,double outer){
 return rf2_pressure_range(p,f,N,L,S,inner,outer,0,S,0);
}
