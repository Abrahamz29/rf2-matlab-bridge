/* Optional derivative of the native static Patch force. All borrowed inputs
   are read-only and use the admitted rf2_patch_config layout. The single call
   owns no persistent state. Its output is discarded on any nonzero return.
   The caller still verifies an independent directional derivative and uses the
   original native controller to accept a candidate. */
#include "rf2_qsa_patch_workspace.h"
#include "rf2_bulk.c"  /* Original tetrahedron order for the ten packed records. */
#include <float.h>
#include <limits.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    int profile, sections, width;
    double *blocks;
} tangent_grid;

static int node(const tangent_grid *grid, int section, int layer, int profile)
{
    if (section < 0) section += grid->sections;
    if (section >= grid->sections) section -= grid->sections;
    return (2*section + layer)*grid->profile + profile;
}

/* For the bulk, link and pressure terms all 3×3 blocks lie in the same or
   neighboring sector/profile. The caller verifies the actual incidence first. */
static double *neighbor_block(const tangent_grid *grid, int row, int col)
{
    int n = grid->profile;
    int ds = col/(2*n) - row/(2*n);
    if (ds == grid->sections-1) ds = -1;
    if (ds == 1-grid->sections) ds = 1;
    int slot = (ds+1)*6 + (col/n%2)*3 + (col%n-row%n+1);
    return grid->blocks + 9*((size_t)row*grid->width + slot);
}

static int valid_cells(const rf2_patch_config *c, int count)
{
    unsigned char *seen = calloc(c->cell_count, 1);
    if (!seen) return 0;
    int valid = 1;
    for (size_t cell = 0; valid && cell < c->cell_count; ++cell) {
        const uint32_t *ids = c->indices + 8*cell;
        int low_s = c->S, high_s = -1, low_n = c->N;
        for (int i = 0; i < 8; ++i) {
            if (ids[i] >= (uint32_t)count) { valid = 0; break; }
            int s = (int)ids[i]/(2*c->N), n = (int)ids[i]%c->N;
            if (s < low_s) low_s = s;
            if (s > high_s) high_s = s;
            if (n < low_n) low_n = n;
        }
        if (!valid || low_n >= c->N-1) { valid = 0; break; }
        if (low_s == 0 && high_s == c->S-1) low_s = c->S-1;
        unsigned corners = 0;
        for (int i = 0; i < 8; ++i) {
            int ds = (int)ids[i]/(2*c->N)-low_s, dn = (int)ids[i]%c->N-low_n;
            if (ds < 0) ds += c->S;
            if (ds > 1 || dn > 1) { valid = 0; break; }
            int layer = ((int)ids[i]/c->N)%2;
            corners |= 1u << (4*ds + 2*layer + dn);
        }
        size_t key = (size_t)low_s*(c->N-1) + low_n;
        if (corners != 255 || seen[key]) valid = 0;
        else seen[key] = 1;
    }
    free(seen);
    return valid;
}

static int all_finite(const double *v, size_t count)
{
    if (!v) return 0;
    for (size_t i = 0; i < count; ++i)
        if (!isfinite(v[i])) return 0;
    return 1;
}

static int overlap(const void *a, size_t alen, const void *b, size_t blen)
{
    uintptr_t x = (uintptr_t)a, y = (uintptr_t)b;
    return x >= y ? x-y < blen : y-x < alen;
}

static void cross_matrix(const double v[3], double a[9])
{
    a[0]=0.; a[1]=-v[2]; a[2]=v[1];
    a[3]=v[2]; a[4]=0.; a[5]=-v[0];
    a[6]=-v[1]; a[7]=v[0]; a[8]=0.;
}

static void multiply(const double a[9], const double b[9], double out[9])
{
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j)
            out[3*i+j] = a[3*i]*b[j]+a[3*i+1]*b[3+j]+a[3*i+2]*b[6+j];
}

static double determinant(const double a[9])
{
    return a[0]*(a[4]*a[8]-a[5]*a[7]) + a[1]*(a[5]*a[6]-a[3]*a[8])
         + a[2]*(a[3]*a[7]-a[4]*a[6]);
}

static int inverse(const double a[9], double out[9])
{
    double det = determinant(a);
    if (!(det > 1e-12) || !isfinite(det)) return 0;
    double adj[9] = {
        a[4]*a[8]-a[5]*a[7], a[2]*a[7]-a[1]*a[8], a[1]*a[5]-a[2]*a[4],
        a[5]*a[6]-a[3]*a[8], a[0]*a[8]-a[2]*a[6], a[2]*a[3]-a[0]*a[5],
        a[3]*a[7]-a[4]*a[6], a[1]*a[6]-a[0]*a[7], a[0]*a[4]-a[1]*a[3]
    };
    for (int i = 0; i < 9; ++i) out[i] = adj[i]/det;
    return 1;
}

static void stress(const double a[9], double mu, double lambda, double sigma[9])
{
    double trace = (a[0]+a[4]+a[8])*lambda;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j)
            sigma[3*i+j] = mu*(a[3*i+j]+a[3*j+i]) + (i == j ? trace : 0.);
}

/* The current native polar iteration stops at |norm(R)^2 - 3| <= 1.43e-6.
   Check its orientation and the defining positive symmetric stretch R^T F.
   These checks also reject a stale rotation or a mirrored/degenerate cell.
   The independent full-force direction check remains necessary near branches. */
static int polar_system(const double R[9], const double Rt[9], const double F[9], double inv[9])
{
    if (!(determinant(F) > 1e-12) || !(determinant(R) > 0.)) return 0;
    double orthogonal[9], stretch[9], system[9], scale = 1.;
    multiply(Rt,R,orthogonal);
    multiply(Rt,F,stretch);
    for (int k = 0; k < 9; ++k) {
        if (fabs(orthogonal[k] - (k%4 == 0)) > 2e-6) return 0;
        scale = fmax(scale,fabs(stretch[k]));
    }
    if (fabs(stretch[1]-stretch[3]) > 1e-8*scale ||
        fabs(stretch[2]-stretch[6]) > 1e-8*scale ||
        fabs(stretch[5]-stretch[7]) > 1e-8*scale ||
        !(stretch[0] > 0.) || !(stretch[0]*stretch[4]-stretch[1]*stretch[3] > 0.))
        return 0;
    double trace = stretch[0]+stretch[4]+stretch[8];
    for (int k = 0; k < 9; ++k) system[k] = (k%4 == 0 ? trace : 0.)-stretch[k];
    return inverse(system,inv);
}

/* First term in d(R sigma g): hold R fixed and differentiate the centred
   local displacement. Use the actual elastic gradients, which are distinct
   from the frame gradients used in the polar system. */
static void fixed_frame(const double R[9], const double *g, double mu, double lambda,
                        const int corners[4], double local[64][9])
{
    double h[4][3], rg[4][3], rh[4][3], rr[9];
    for (int b = 0; b < 3; ++b) {
        double mean = .25*(g[b]+g[3+b]+g[6+b]+g[9+b]);
        for (int j = 0; j < 4; ++j) h[j][b] = g[3*j+b]-mean;
    }
    for (int a = 0; a < 3; ++a) {
        const double *row = R+3*a;
        for (int j = 0; j < 4; ++j) {
            rg[j][a] = row[0]*g[3*j]+row[1]*g[3*j+1]+row[2]*g[3*j+2];
            rh[j][a] = row[0]*h[j][0]+row[1]*h[j][1]+row[2]*h[j][2];
        }
        for (int b = 0; b < 3; ++b)
            rr[3*a+b] = row[0]*R[3*b]+row[1]*R[3*b+1]+row[2]*R[3*b+2];
    }
    for (int i = 0; i < 4; ++i)
        for (int j = 0; j < 4; ++j) {
            double coeff = mu*(g[3*i]*h[j][0]+g[3*i+1]*h[j][1]+g[3*i+2]*h[j][2]);
            double *block = local[8*corners[i]+corners[j]];
            for (int a = 0; a < 3; ++a)
                for (int b = 0; b < 3; ++b)
                    block[3*a+b] += coeff*rr[3*a+b] + mu*rh[j][a]*rg[i][b]
                                                      + lambda*rg[i][a]*rh[j][b];
        }
}

static int bulk_tangent(const rf2_patch_config *c, const tangent_grid *grid,
                        const double *p, const double *records)
{
    for (size_t cell = 0; cell < c->cell_count; ++cell) {
        const uint32_t *ids = c->indices+8*cell;
        const double *ref = c->reference+24*cell;
        double local[64][9] = {{0}};
        for (int t = 0; t < 10; ++t) {
            const int *corner = tet[t];
            const double *R = records+230*cell+23*t, *g = R+9;
            const double *map = c->maps+120*cell+12*t;
            double mu = R[22], lambda = R[21];
            double F[9]={0}, Rt[9], center[3]={0}, ref_center[3]={0}, inv[9];
            for (int i = 0; i < 4; ++i) {
                const double *x = p+3*ids[corner[i]], *r = ref+3*corner[i];
                for (int a = 0; a < 3; ++a) {
                    center[a] += .25*x[a];
                    ref_center[a] += .25*r[a];
                    for (int b = 0; b < 3; ++b) F[3*a+b] += x[a]*map[3*i+b];
                }
            }
            for (int a = 0; a < 3; ++a)
                for (int b = 0; b < 3; ++b) Rt[3*a+b] = R[3*b+a];
            if (!polar_system(R,Rt,F,inv)) return 0;
            fixed_frame(R,g,mu,lambda,corner,local);

            double current[9]={0}, strain[9]={0}, sigma[9], H[4][9];
            for (int i = 0; i < 4; ++i) {
                const double *x = p+3*ids[corner[i]], *r = ref+3*corner[i];
                for (int a = 0; a < 3; ++a) {
                    double v = Rt[3*a]*(x[0]-center[0])+Rt[3*a+1]*(x[1]-center[1])
                             + Rt[3*a+2]*(x[2]-center[2]);
                    double u = v-(r[a]-ref_center[a])*c->scales[cell];
                    for (int b = 0; b < 3; ++b) {
                        current[3*a+b] += v*g[3*i+b];
                        strain[3*a+b] += u*g[3*i+b];
                    }
                }
            }
            stress(strain,mu,lambda,sigma);
            /* Holding the world positions fixed, differentiate nodal force in
               the three local angular directions e: dR=R[e]x, dR^T=-[e]x R^T. */
            for (int q = 0; q < 3; ++q) {
                double axis[3]={0}, skew[9], dstrain[9], dsigma[9], rotated[9], world[9];
                axis[q] = 1.;
                cross_matrix(axis,skew);
                multiply(skew,current,dstrain);
                for (int k = 0; k < 9; ++k) dstrain[k] = -dstrain[k];
                stress(dstrain,mu,lambda,dsigma);
                multiply(skew,sigma,rotated);
                for (int k = 0; k < 9; ++k) dsigma[k] += rotated[k];
                multiply(R,dsigma,world);
                for (int i = 0; i < 4; ++i)
                    for (int a = 0; a < 3; ++a)
                        H[i][3*a+q] = world[3*a]*g[3*i]+world[3*a+1]*g[3*i+1]
                                    + world[3*a+2]*g[3*i+2];
            }
            /* Recover the angular response for each displaced corner using
               (tr(S) I - S) dw = vee(R^T dF - dF^T R). */
            for (int j = 0; j < 4; ++j) {
                double skew[9], rhs[9], angular[9];
                cross_matrix(map+3*j,skew);
                multiply(skew,Rt,rhs);
                multiply(inv,rhs,angular);
                for (int i = 0; i < 4; ++i) {
                    double response[9], *block = local[8*corner[i]+corner[j]];
                    multiply(H[i],angular,response);
                    for (int k = 0; k < 9; ++k) block[k] += response[k];
                }
            }
        }
        for (int i = 0; i < 8; ++i)
            for (int j = 0; j < 8; ++j) {
                double *block = neighbor_block(grid,ids[i],ids[j]);
                for (int k = 0; k < 9; ++k) block[k] += local[8*i+j][k];
            }
    }
    return 1;
}

static void initial_and_contact(const rf2_patch_config *c, const tangent_grid *grid,
                                const double *p, int s, int n)
{
    const double *normal = c->normal;
    for (int l = 0; l < 2; ++l) {
        int i = node(grid,s,l,n);
        const double *v = p+3*i;
        double *self = neighbor_block(grid,i,i);
        double radial = (c->loads[0]*c->loads[0])*c->m[i]*(1.-c->loads[1]);
        for (int a = 0; a < 3; ++a)
            self[4*a] += (a ? radial : 0.)-c->anchor_k[n];
        if (grid->width == 20) {
            double omega = (c->loads[0]*(double)c->S)*0.15915494309189535;
            double k = -(omega*omega)*c->m[i]*c->loads[1];
            double *prev = neighbor_block(grid,i,node(grid,s-1,l,n));
            double *next = neighbor_block(grid,i,node(grid,s+1,l,n));
            double *prev2 = grid->blocks+9*((size_t)i*20+18), *next2 = prev2+9;
            for (int a = 0; a < 3; ++a) {
                self[4*a] -= k;
                prev[4*a] += k/3.;
                next[4*a] += k/3.;
                prev2[4*a] += k/6.;
                next2[4*a] += k/6.;
            }
        }
        double depth = c->plane_offset-((v[1]*normal[1]+v[0]*normal[0])+v[2]*normal[2]);
        if (l == 1 && depth > 0.) {
            for (int a = 0; a < 3; ++a)
                for (int b = 0; b < 3; ++b)
                    self[3*a+b] -= c->plane_k[n]*normal[a]*normal[b];
        }
    }
}

static int link_tangent(const rf2_patch_config *c, const tangent_grid *grid,
                        const double *p, int s, int n)
{
    const int ds[4]={1,1,0,-1}, dn[4]={0,1,1,1};
    int from = node(grid,s,0,n);
    for (int k = 0; k < 4; ++k) {
        if (n+dn[k] >= c->N) continue;
        int to = node(grid,s+ds[k],0,n+dn[k]);
        double unit[3];
        for (int a = 0; a < 3; ++a) unit[a] = p[3*to+a]-p[3*from+a];
        double len = sqrt(unit[1]*unit[1]+unit[0]*unit[0]+unit[2]*unit[2]);
        if (!(len > 0.) || !isfinite(len)) return 0;
        for (int a = 0; a < 3; ++a) unit[a] /= len;
        const double *q = c->links+8*(4*n+k);
        double extension = len-q[0];
        double stiff = extension < 0. ? q[2] : q[1];
        double fraction = extension < 0. ? q[4] : q[3];
        double elastic = extension*stiff, derivative = stiff;
        if (q[6] == 0. && fraction != 0.) {
            double threshold = q[0]*fraction, mid = (q[1]-q[2])*q[5]+q[2];
            if (threshold == 0.) return 0;
            if (extension < 0. ? extension >= threshold : extension <= threshold) {
                derivative = extension/threshold*(stiff-mid)+mid;
                elastic = (extension*.5/threshold*(stiff-mid)+mid)*extension;
            } else {
                elastic = (stiff+mid)*threshold*.5+(extension-threshold)*stiff;
            }
        }
        double *aa = neighbor_block(grid,from,from), *ab = neighbor_block(grid,from,to);
        double *bb = neighbor_block(grid,to,to), *ba = neighbor_block(grid,to,from);
        for (int a = 0; a < 3; ++a)
            for (int b = 0; b < 3; ++b) {
                int index = 3*a+b;
                double coeff = (derivative-elastic/len)*unit[a]*unit[b]+(a==b ? elastic/len : 0.);
                aa[index] -= coeff;
                bb[index] -= coeff;
                ab[index] += coeff;
                ba[index] += coeff;
            }
    }
    return 1;
}

static void pressure_tangent(const rf2_patch_config *c, const tangent_grid *grid,
                             const double *p, int s, int n)
{
    const int triangles[4][3]={{0,1,2},{0,2,3},{0,1,3},{1,2,3}};
    for (int l = 0; l < 2; ++l) {
        int a0 = node(grid,s,l,n), b0 = node(grid,s+1,l,n);
        int vertices[4] = {a0,b0,b0+1,a0+1};
        double k = (l ? c->outer_pressure : -c->inner_pressure)/12.;
        for (int t = 0; t < 4; ++t) {
            int ids[3];
            double vector[3][3];
            for (int i = 0; i < 3; ++i) ids[i] = vertices[triangles[t][i]];
            for (int a = 0; a < 3; ++a) {
                double u = p[3*ids[1]+a]-p[3*ids[0]+a], v = p[3*ids[2]+a]-p[3*ids[0]+a];
                vector[0][a] = (v-u)*k;
                vector[1][a] = -v*k;
                vector[2][a] = u*k;
            }
            for (int j = 0; j < 3; ++j) {
                double derivative[9];
                cross_matrix(vector[j],derivative);
                for (int i = 0; i < 3; ++i) {
                    double *block = neighbor_block(grid,ids[i],ids[j]);
                    for (int a = 0; a < 9; ++a) block[a] += derivative[a];
                }
            }
        }
    }
}

/* Buffer lengths are element counts. Config pointers follow the lengths in
   rf2_qsa_patch_workspace.h, backed by an admitted caller-owned config. */
RF2_PATCH_API int rf2_patch_tangent_v1(const rf2_patch_config *c, size_t config_bytes,
                                       const double *p, size_t coordinates,
                                       const double *records, size_t record_count,
                                       int32_t *cols, size_t block_count,
                                       double *data, size_t data_count)
{
    if (!c || config_bytes != sizeof(*c) || !p || !records || !cols || !data ||
        c->L != 2 || c->S < 6 || (c->S&1) || c->N < 2 ||
        c->N > INT_MAX/2/c->S || !c->indices) return -1;
    int count = 2*c->N*c->S, width = (c->loads[0] && c->loads[1]) ? 20 : 18;
    if (count > INT_MAX/(width*9) || c->cell_count != (uint32_t)(c->S*(c->N-1)) ||
        coordinates != 3*(size_t)count || record_count != 230*(size_t)c->cell_count ||
        block_count != width*(size_t)count || data_count != 9*block_count) return -1;
    size_t cells = c->cell_count, n = (size_t)c->N;
    size_t col_bytes = block_count*sizeof(*cols), data_bytes = data_count*sizeof(*data);
    if (overlap(cols,col_bytes,data,data_bytes)) return -1;
    const struct { const void *ptr; size_t bytes; } inputs[] = {
        {c,sizeof(*c)}, {p,coordinates*sizeof(double)}, {records,record_count*sizeof(double)},
        {c->m,count*sizeof(double)}, {c->g,n*sizeof(double)}, {c->indices,8*cells*sizeof(uint32_t)},
        {c->reference,24*cells*sizeof(double)}, {c->scales,cells*sizeof(double)},
        {c->maps,120*cells*sizeof(double)}, {c->ends,8*sizeof(uint32_t)},
        {c->links,32*n*sizeof(double)}, {c->anchor_targets,coordinates*sizeof(double)},
        {c->anchor_k,n*sizeof(double)}, {c->plane_k,n*sizeof(double)}
    };
    for (size_t i = 0; i < sizeof(inputs)/sizeof(inputs[0]); ++i)
        if (!inputs[i].ptr || overlap(cols,col_bytes,inputs[i].ptr,inputs[i].bytes) ||
                              overlap(data,data_bytes,inputs[i].ptr,inputs[i].bytes)) return -1;
    if (c->loads[7] || c->loads[8] || c->loads[9] || !valid_cells(c,count)) return -2;
    if (!all_finite(p,coordinates) || !all_finite(records,record_count) ||
        !all_finite(c->loads,10) || !all_finite(c->normal,3) ||
        !all_finite(c->m,count) || !all_finite(c->reference,24*cells) ||
        !all_finite(c->maps,120*cells) || !all_finite(c->scales,cells) ||
        !all_finite(c->links,32*n) || !all_finite(c->plane_k,n) ||
        !all_finite(c->anchor_k,n) || !isfinite(c->plane_offset) ||
        !isfinite(c->inner_pressure) || !isfinite(c->outer_pressure)) return -3;

    tangent_grid grid = {c->N,c->S,width,data};
    memset(data,0,data_bytes);
    for (int i = 0; i < count; ++i) {
        int s = i/(2*c->N), l = i/c->N%2, profile = i%c->N;
        int32_t *row = cols+(size_t)i*width;
        int k = 0;
        for (int ds = -1; ds <= 1; ++ds)
            for (int layer = 0; layer < 2; ++layer)
                for (int dn = -1; dn <= 1; ++dn) {
                    int other = profile+dn;
                    if (other < 0 || other >= c->N) other = profile;
                    row[k++] = node(&grid,s+ds,layer,other);
                }
        if (width == 20) {
            row[18] = node(&grid,s-2,l,profile);
            row[19] = node(&grid,s+2,l,profile);
        }
    }
    if (!bulk_tangent(c,&grid,p,records)) return -4;
    for (int s = 0; s < c->S; ++s)
        for (int profile = 0; profile < c->N; ++profile) {
            initial_and_contact(c,&grid,p,s,profile);
            if (!link_tangent(c,&grid,p,s,profile)) return -5;
            if (profile < c->N-1) pressure_tangent(c,&grid,p,s,profile);
        }
    return all_finite(data,data_count) ? 0 : -6;
}
