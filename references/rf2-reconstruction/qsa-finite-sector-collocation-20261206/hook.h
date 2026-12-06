/* Always evaluate the complete oracle in this falsification executable. */
static struct {
 int s,d,ns,enabled,checks,ready,hold,mode,last_projected;
 const int *idx,*selection;const double *w,*cs,*sn;
 double *anchor,*delta,*x0,*v0;
 unsigned long long approximate,exact,rejected,missed,passes;
 double worst_ratio,worst_omitted;
} sp;
static struct {
 uint32_t *indices,*keep_cells,ends[8],cells,capacity,nodes;unsigned bucket;int ready;
 double *records,*prepared;unsigned long long calls,cells_done;
} packed;
void lab_compact_stats(unsigned long long *out){out[0]=packed.calls;out[1]=packed.cells_done;}
static int prepare_compact(const rf2_patch_config *cfg,const double *record,const double *prepared,unsigned frame){
 if(packed.ready && packed.bucket==frame/32)return 0;
 uint32_t total=cfg->cell_count;
 if(!packed.capacity){
  packed.indices=malloc((size_t)total*8*sizeof(uint32_t));packed.keep_cells=malloc(total*sizeof(uint32_t));
  packed.records=malloc((size_t)total*230*sizeof(double));packed.prepared=malloc((size_t)total*RF2_HEX_PREPARED_CELL*sizeof(double));
  if(!packed.indices||!packed.keep_cells||!packed.records||!packed.prepared)return -302;
  packed.capacity=total;
 }
 int s=sp.s,spn=cfg->N*cfg->L;
 unsigned char *need=calloc(s,1);if(!need)return -302;
 for(int i=0;i<sp.ns;i++)need[sp.selection[i]]=1;
 int slot=(frame/32)%(sp.ns/2),k0=sp.selection[2*slot]/2,k1=sp.selection[2*((slot+1)%(sp.ns/2))]/2;
 int hold0=2*((k0+((k1-k0+s/2)%(s/2))/2)%(s/2));need[hold0]=need[hold0+1]=1;
 packed.cells=0;
 for(int color=0;color<8;color++){
  uint32_t start=color?cfg->ends[color-1]:0;
  for(uint32_t i=start;i<cfg->ends[color];i++){
   const uint32_t *corners=cfg->indices+8*i;int keep=0;
   for(int k=0;k<8&&!keep;k++)keep=need[corners[k]/spn];
   if(!keep)continue;
   uint32_t j=packed.cells++;packed.keep_cells[j]=i;
   memcpy(packed.indices+8*j,corners,8*sizeof(uint32_t));
   memcpy(packed.records+(size_t)j*230,record+(size_t)i*230,230*sizeof(double));
   memcpy(packed.prepared+(size_t)j*RF2_HEX_PREPARED_CELL,prepared+(size_t)i*RF2_HEX_PREPARED_CELL,RF2_HEX_PREPARED_CELL*sizeof(double));
  }packed.ends[color]=packed.cells;
 }
 free(need);packed.ready=1;packed.bucket=frame/32;return 0;
}
void lab_begin(int s,int d,int ns,const int *idx,const double *w,const int *selection,const double *cs,const double *sn,int mode) {
 memset(&sp,0,sizeof(sp));sp.s=s;sp.d=d;sp.ns=ns;sp.idx=idx;sp.w=w;sp.selection=selection;
 sp.cs=cs;sp.sn=sn;sp.mode=mode;sp.anchor=calloc(4*(size_t)s*d,sizeof(double));sp.delta=sp.anchor+(size_t)s*d;
 sp.x0=sp.delta+(size_t)s*d;sp.v0=sp.x0+(size_t)s*d;
}
void lab_close(unsigned long long *counts,double *err){
 counts[0]=sp.exact;counts[1]=sp.approximate;counts[2]=sp.rejected;counts[3]=sp.missed;counts[4]=sp.passes;
 err[0]=sp.worst_ratio;err[1]=sp.worst_omitted;free(sp.anchor);memset(&sp,0,sizeof(sp));
 free(packed.indices);free(packed.keep_cells);free(packed.records);free(packed.prepared);memset(&packed,0,sizeof(packed));
}
static void project_forces(double *f,const double *p,const double *v,unsigned frame,double threshold) {
 const int S=sp.s,D=sp.d;
 sp.last_projected=0;
 if(!sp.anchor || !sp.mode || frame%32==0 || !sp.ready) {
  if(sp.anchor){memcpy(sp.anchor,f,(size_t)S*D*sizeof(double));sp.ready=1;sp.hold=0;
   if(sp.mode>=3){memcpy(sp.x0,p,(size_t)S*D*sizeof(double));memcpy(sp.v0,v,(size_t)S*D*sizeof(double));}
  }++sp.exact;return;
 }
 if(sp.hold || frame%100>=92){++sp.exact;return;}
 for(int i=0;i<sp.ns;i++){
  int s=sp.selection[i],offset=s*D; double c=sp.cs[s],sn=sp.sn[s];
  for(int j=0;j<D;j+=3){int a=offset+j;
   double x=f[a]-sp.anchor[a],y=f[a+1]-sp.anchor[a+1],z=f[a+2]-sp.anchor[a+2];
   sp.delta[a]=x;sp.delta[a+1]=y*c+z*sn;sp.delta[a+2]=z*c-y*sn;
  }
 }
 /* Reserve a distinct pair of sectors between sampled sectors at each refresh.
    In this oracle-only version every other sector remains an independent held-out comparison. */
 int slot=(frame/32)%(sp.ns/2),k0=sp.selection[2*slot]/2;
 int k1=sp.selection[2*((slot+1)%(sp.ns/2))]/2;
 int hold0=2*((k0+((k1-k0+S/2)%(S/2))/2)%(S/2));
 double center_error=0,center_peak=0,global_error=0,global_peak=0;
 for(int s=0;s<S;s++){
  if(sp.w[4*s]==1.||sp.w[4*s+1]==1.||sp.w[4*s+2]==1.||sp.w[4*s+3]==1.)continue;
  double c=sp.cs[s],sn=sp.sn[s];const int *id=sp.idx+4*s;const double *w=sp.w+4*s;
  for(int j=0;j<D;j+=3){
   double local[3];
   for(int a=0;a<3;++a)local[a]=w[0]*sp.delta[id[0]*D+j+a]+w[1]*sp.delta[id[1]*D+j+a]+w[2]*sp.delta[id[2]*D+j+a]+w[3]*sp.delta[id[3]*D+j+a];
   int b=s*D+j;double fx=sp.anchor[b]+local[0],fy=sp.anchor[b+1]+local[1]*c-local[2]*sn,fz=sp.anchor[b+2]+local[2]*c+local[1]*sn;
   double x=fx-f[b],y=fy-f[b+1],z=fz-f[b+2];
   double err=x*x+y*y+z*z,peak=f[b]*f[b]+f[b+1]*f[b+1]+f[b+2]*f[b+2];
   if(sp.mode!=4){if(err>global_error)global_error=err;if(peak>global_peak)global_peak=peak;}
   if(s==hold0||s==hold0+1){if(err>center_error)center_error=err;if(peak>center_peak)center_peak=peak;}
   sp.delta[b]=fx;sp.delta[b+1]=fy;sp.delta[b+2]=fz;
  }
 }
 double lim=.1*threshold+.0001*sqrt(center_peak);
 double worstlim=.1*threshold+.0001*sqrt(global_peak);
 double r=sqrt(center_error)/lim,global=sqrt(global_error)/worstlim;
 if(r>sp.worst_ratio)sp.worst_ratio=r;if(global>sp.worst_omitted)sp.worst_omitted=global;
 if(sp.mode>=2 && r>1.){sp.hold=1;++sp.rejected;++sp.exact;return;}
 if(global>1.)++sp.missed;
 for(int s=0;s<S;s++)
  if(sp.w[4*s]!=1.&&sp.w[4*s+1]!=1.&&sp.w[4*s+2]!=1.&&sp.w[4*s+3]!=1.)
   memcpy(f+s*D,sp.delta+s*D,D*sizeof(double));
 ++sp.approximate;sp.last_projected=1;
}
static void project_delta(double *u,const double *ref){
 int D=sp.d;
 for(int i=0;i<sp.ns;i++){
  int s=sp.selection[i],offset=s*D; double c=sp.cs[s],sn=sp.sn[s];
  for(int j=0;j<D;j+=3){int a=offset+j;
   double x=u[a]-ref[a],y=u[a+1]-ref[a+1],z=u[a+2]-ref[a+2];
   sp.delta[a]=x;sp.delta[a+1]=y*c+z*sn;sp.delta[a+2]=z*c-y*sn;
  }
 }
 for(int s=0;s<sp.s;s++){
  const int *id=sp.idx+4*s;const double *w=sp.w+4*s;
  if(w[0]==1.||w[1]==1.||w[2]==1.||w[3]==1.)continue;
  double c=sp.cs[s],sn=sp.sn[s];
  for(int j=0;j<D;j+=3){
   double z[3];
   for(int a=0;a<3;++a)z[a]=w[0]*sp.delta[id[0]*D+j+a]+w[1]*sp.delta[id[1]*D+j+a]+w[2]*sp.delta[id[2]*D+j+a]+w[3]*sp.delta[id[3]*D+j+a];
   int b=s*D+j;u[b]=ref[b]+z[0];u[b+1]=ref[b+1]+z[1]*c-z[2]*sn;u[b+2]=ref[b+2]+z[2]*c+z[1]*sn;
  }
 }
}
