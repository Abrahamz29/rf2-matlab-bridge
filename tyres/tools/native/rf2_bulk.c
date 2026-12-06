/* Reconstructed 998380/998880/998e90. No reassociation, fastmath or FMA. */
#include <math.h>
static const int tet[10][4]={{0,1,4,2},{1,2,3,7},{1,2,7,4},{1,4,7,5},{2,4,6,7},{3,5,6,7},{0,5,4,6},{0,3,5,6},{0,3,6,2},{1,0,3,5}};
static double dot(const double u[4][3],const double*g,int a,int b){
 double v=u[0][a]*g[b];for(int i=1;i<4;i++)v=v+g[3*i+b]*u[i][a];return v;
}

/* Per tetrahedron, retain twelve scaled reference offsets followed by 2*mu.
   The arithmetic order matches the original unprepared force expression. */
enum { RF2_HEX_PREPARED_TET=13, RF2_HEX_PREPARED_CELL=10*RF2_HEX_PREPARED_TET };

static inline void rf2_hex_prepare(const double*ref,double scale,const double*records,double*prepared){
 for(int t=0;t<10;t++){
  const int*ix=tet[t];double*values=prepared+t*RF2_HEX_PREPARED_TET;
  for(int c=0;c<3;c++){
   double center=(((ref[3*ix[1]+c]+ref[3*ix[0]+c])+ref[3*ix[2]+c])+ref[3*ix[3]+c])*.25;
   for(int i=0;i<4;i++)values[3*i+c]=(ref[3*ix[i]+c]-center)*scale;
  }
  values[12]=records[23*t+22]*2.;
 }
}

static inline __attribute__((always_inline)) int rf2_hex_force_impl(const double*p,const double*ref,double scale,const double*records,const double*old,double*out,const double*prepared,int use_prepared){
 for(int i=0;i<24;i++)out[i]=old[i];
 for(int t=0;t<10;t++){
  const int*ix=tet[t];const double*r=records+23*t;const double*g=r+9;
  double center[3],refcenter[3],u[4][3];
  const double*values=use_prepared?prepared+t*RF2_HEX_PREPARED_TET:0;
  for(int c=0;c<3;c++){
   center[c]=(((p[3*ix[0]+c]+p[3*ix[1]+c])+p[3*ix[2]+c])+p[3*ix[3]+c])*.25;
   if(!use_prepared)refcenter[c]=(((ref[3*ix[1]+c]+ref[3*ix[0]+c])+ref[3*ix[2]+c])+ref[3*ix[3]+c])*.25;
  }
  for(int i=0;i<4;i++){
   double x=p[3*ix[i]]-center[0],y=p[3*ix[i]+1]-center[1],z=p[3*ix[i]+2]-center[2];
   for(int c=0;c<3;c++){
    double offset=use_prepared?values[3*i+c]:(ref[3*ix[i]+c]-refcenter[c])*scale;
    u[i][c]=(r[c]*x+r[3+c]*y+r[6+c]*z)-offset;
   }
  }
  double xx=dot(u,g,0,0),yy=dot(u,g,1,1),zz=dot(u,g,2,2);
  double xy=dot(u,g,0,1),yx=dot(u,g,1,0),yz=dot(u,g,1,2),zy=dot(u,g,2,1),zx=dot(u,g,2,0),xz=dot(u,g,0,2);
  double twice_mu=use_prepared?values[12]:r[22]*2.,trace=(yy+xx+zz)*r[21];
  double szz=twice_mu*zz+trace,sxx=twice_mu*xx+trace,syy=twice_mu*yy+trace;
  double syz=r[22]*(zy+yz),sxy=r[22]*(yx+xy),sxz=r[22]*(xz+zx);
  for(int i=0;i<4;i++){
   double gx=g[3*i],gy=g[3*i+1],gz=g[3*i+2];
   double x=gy*sxy+gx*sxx+gz*sxz,y=sxy*gx+syy*gy+syz*gz,z=syz*gy+szz*gz+sxz*gx;
   int j=3*ix[i];double fx,fz;
   if(i<2){fx=y*r[1]+x*r[0]+z*r[2]+out[j];fz=y*r[7]+x*r[6]+z*r[8]+out[j+2];}
   else{fx=x*r[0]+y*r[1]+z*r[2]+out[j];fz=x*r[6]+y*r[7]+z*r[8]+out[j+2];}
   double fy=x*r[3]+y*r[4]+z*r[5]+out[j+1];out[j]=fx;out[j+1]=fy;out[j+2]=fz;
  }
 }
 for(int i=0;i<24;i++)if(!isfinite(out[i]))return -1;
 return 0;
}

__declspec(dllexport) int rf2_hex_force(const double*p,const double*ref,double scale,const double*records,const double*old,double*out){
 return rf2_hex_force_impl(p,ref,scale,records,old,out,0,0);
}
