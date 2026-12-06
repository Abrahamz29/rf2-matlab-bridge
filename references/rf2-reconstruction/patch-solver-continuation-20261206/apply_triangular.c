#include <stdint.h>
/* Apply strict-column lower and upper triangular factors with unit diagonal.
   Upper was normalized by its actual diagonal during packing. No shared scratch. */
__declspec(dllexport) void triangular(
    uint32_t n,const int *lp,const int *li,const float *lv,
    const int *up,const int *ui,const float *uv,const double *inv_diag,double *x) {
    for(uint32_t j=0;j<n;++j) {
        double value=x[j];
        for(int p=lp[j];p<lp[j+1];++p) x[li[p]]-=value*lv[p];
    }
    for(uint32_t j=n;j-->0;) {
        double value=x[j];
        for(int p=up[j];p<up[j+1];++p) x[ui[p]]-=value*uv[p];
    }
    for(uint32_t j=0;j<n;++j) x[j]*=inv_diag[j];
}
