/* Optional prediction-only workspace. The ordinary static/C100 libraries have
   independent handles and keep their original ABI and source inventories. */
#include "rf2_qsa_patch_static.c"

RF2_PATCH_API int rf2_patch_static_set_normal_plane(rf2_patch_workspace *w,
                                                    double previous, double next)
{
    if (!w || w->error || w->complete || w->current.steps != 0 ||
        !isfinite(previous) || !isfinite(next) ||
        memcmp(&w->config.plane_offset, &previous, sizeof(previous)) ||
        w->config.loads[2] != 0. || w->config.loads[3] != 0.) return -301;
    w->config.plane_offset = next;
    return 0;
}
