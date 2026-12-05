/* QSA Patch preparation from ten completed tests; row-major binary64 arrays.
   No solver, allocation, file access or MATLAB dependency. Compile strictly
   without reassociation/FMA to preserve the reconstructed arithmetic. */
#ifndef RF2_QSA_PATCH_PREPARE_H
#define RF2_QSA_PATCH_PREPARE_H
#ifdef _WIN32
#define RF2_PATCH_PREPARE_API __declspec(dllexport)
#else
#define RF2_PATCH_PREPARE_API
#endif
#ifdef __cplusplus
extern "C" {
#endif

/* Inputs: prepared/loads [10,nodes,13], xyz [10,nodes,13,3],
   heights [10], normals [10,3]. Output [10,nodes,13,4] stores
   prepared coordinate, solved penetration, load, initially-zero density.
   Outputs must not overlap inputs. Caller certifies actual convergence. */
RF2_PATCH_PREPARE_API int rf2_patch_raw_samples(int nodes,
 const double *prepared,const double *xyz,const double *loads,
 const double *heights,const double *normals,double *raw);

/* profile_xy [nodes,2] is ORIGINAL TGM outer geometry (not inflated profile).
   raw/processed [10,nodes,13,4], areas [nodes]. Exact raw==processed in-place
   operation is allowed, other buffer overlap is not. Applies area scaling,
   reverse-test fallback, then native in-place cross-profile fill. */
RF2_PATCH_PREPARE_API int rf2_patch_prepare_records(int nodes,int sections,
 const double *profile_xy,const double *raw,double *areas,double *processed);

/* Extract/transposes prepared coordinate+density to [nodes,10,13,2],
   the material input for PatchD. Output may not overlap processed. */
RF2_PATCH_PREPARE_API int rf2_patch_materials(int nodes,
 const double *processed,double *materials);

/* All calls: 0 success, -401 invalid dimensions/null/nonfinite input,
   -402 nonfinite computed output. Buffers need the documented full sizes.
   On -402 output may be partial; never consume it as a valid patch. */
#ifdef __cplusplus
}
#endif
#endif
