/* Same scalar hardware instruction observed in the native tyre kernel.
 * Build locally; no simulator binary or memory is loaded by this helper. */
#include <xmmintrin.h>

__declspec(dllexport) float rf2_rsqrtss(float value)
{
    return _mm_cvtss_f32(_mm_rsqrt_ss(_mm_set_ss(value)));
}
