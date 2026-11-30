/* Local same-host scalar RSQRTSS oracle for prepared terrain inputs. */
#include <xmmintrin.h>

__declspec(dllexport) float rf2_rsqrtss(float value)
{
    return _mm_cvtss_f32(_mm_rsqrt_ss(_mm_set_ss(value)));
}
