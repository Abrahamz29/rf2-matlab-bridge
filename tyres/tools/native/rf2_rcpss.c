/* Execute the scalar reciprocal instruction used by the installed terrain
 * sampler. This local helper does not load or modify the simulator. */
#include <xmmintrin.h>

__declspec(dllexport) float rf2_rcpss(float value)
{
    return _mm_cvtss_f32(_mm_rcp_ss(_mm_set_ss(value)));
}
