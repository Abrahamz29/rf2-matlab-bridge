#ifndef RF2_RUNTIME_SECTOR_FRAME_H
#define RF2_RUNTIME_SECTOR_FRAME_H
#include <stdint.h>
#include <stddef.h>
#ifdef _WIN32
#define RF2_SECTOR_API __declspec(dllexport)
#else
#define RF2_SECTOR_API
#endif
#ifdef __cplusplus
extern "C" {
#endif
enum { RF2_SECTOR_HEADER=0x1408, RF2_SECTOR_POOL=504*0x108, RF2_SECTOR_SIDE=72*0x60 };
/* Material order: 0,20,28,48,68,98,f8,100,108,120,128,130,138,140,148,
   160,168,170,178,1a0,1a8,1b0,a0,a8,b0. Prepared once, no file input. */
typedef struct {
    double material[9][25], angle[72][2];
    double dt, gas_temperature, gas_amount, gas_cp, gas_factor;
} rf2_sector_input;
typedef struct {
    unsigned char header[RF2_SECTOR_HEADER], pool[RF2_SECTOR_POOL];
    unsigned char left[RF2_SECTOR_SIDE], right[RF2_SECTOR_SIDE];
    double gas_temperature;
    uint32_t initial_phase, increment, final_phase, selected_count, selected[8];
    uint32_t affected_count, affected[72];
} rf2_sector_output;
/* Complete existing source sector stage: schedule, removed mass/inertia,
   thermal/history, exchange, gas accumulator, and raw record writes.
   Caller's header is after collision; prior_header supplies lagged spin/phase.
   0 success, -1 invalid input/environment, -2 nonfinite arithmetic.
   Output is unchanged on failure. Buffers must have the declared exact sizes.
   Strict nearest-even SSE, gradual underflow, no FMA or fast-math. */
RF2_SECTOR_API int rf2_rt_sector_frame(const rf2_sector_input*,
    const unsigned char *header, const unsigned char *pool,
    const unsigned char *left, const unsigned char *right,
    const unsigned char *prior_header, rf2_sector_output*);
RF2_SECTOR_API int rf2_rt_sector_power(double base, double exponent, double *out);
#ifdef __cplusplus
}
#endif
#endif
