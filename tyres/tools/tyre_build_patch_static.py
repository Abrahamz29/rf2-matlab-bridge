"""Verify and bind the optional all-CPU static Patch workspace."""

import ctypes as ct

from tyres.reconstruction.qsa_patch_resident import Config, DP, Initial, NATIVE_SOURCES, View
from tyres.tools.tyre_build_native_sidecar import load_sidecar


def static_library(workspace):
    if not hasattr(workspace, "_static_patch_library"):
        lib = load_sidecar(workspace.path, "rf2_qsa_patch_static",
                           ("rf2_qsa_patch_static.c", *NATIVE_SOURCES))
        if lib is not None:
            handle = ct.c_void_p
            for name, result, args in (
                ("create", ct.c_int, (ct.POINTER(Config), ct.POINTER(Initial), *([DP]*5), ct.POINTER(handle))),
                ("set_worker_count", ct.c_int, (handle, ct.c_uint)),
                ("get_view", ct.c_int, (handle, ct.POINTER(View))),
                ("destroy", None, (handle,)),
                ("static_force", ct.c_int, (handle, ct.c_int, DP, DP)),
            ):
                fn = getattr(lib.dll, "rf2_patch_" + name)
                fn.restype, fn.argtypes = result, args
        workspace._static_patch_library = lib
    return workspace._static_patch_library
