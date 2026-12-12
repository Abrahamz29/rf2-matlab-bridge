"""Optional analytical tangent for an already evaluated native static Patch state."""

import ctypes as ct
import os

from tyres.reconstruction.qsa_patch_resident import Config, DP
from tyres.tools import tyre_build_timeline as trace
from tyres.tools.tyre_build_native_sidecar import load_sidecar


TANGENT_NAME = "rf2_qsa_patch_tangent"
# The last four source fingerprints bind the force equations and record layout
# which the derivative represents, in addition to the sidecar's own source and ABI.
TANGENT_SOURCES = ("rf2_qsa_patch_tangent.c", "rf2_qsa_patch_workspace.h", "rf2_bulk.c",
                   "rf2_bulk_batch.c", "rf2_qsa_fast.c", "rf2_qsa_stages.c")
_IP = ct.POINTER(ct.c_int32)
_SIZE = ct.c_size_t
_MATRIX_BUDGET = 256 * 1024**2


def tangent_library(workspace):
    """Bind the matching binary once per core; absent or incompatible returns None."""
    if workspace is None or os.name != "nt" or ct.sizeof(ct.c_void_p) != 8:
        return None
    if not hasattr(workspace, "_patch_tangent_library"):
        try:
            library = load_sidecar(workspace.path, TANGENT_NAME, TANGENT_SOURCES)
            if library is not None:
                fn = library.dll.rf2_patch_tangent_v1
                fn.argtypes = (ct.POINTER(Config), _SIZE, DP, _SIZE, DP, _SIZE, _IP, _SIZE, DP, _SIZE)
                fn.restype = ct.c_int
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            library = None
        workspace._patch_tangent_library = library
    return workspace._patch_tangent_library


def analytical_tangent(sidecar, force, positions, residual):
    """Return original-order CSC or None so the caller can perform ordinary FD.

    Call immediately after force(positions), with its returned residual. The
    borrowed config arrays and record scratch belong to that private force
    workspace. No force call, mutation of its scratch or factorization is performed.
    """
    if sidecar is None:
        return None
    try:
        from scipy.sparse import bsr_matrix
    except (ImportError, OSError):
        return None
    np, config, records = force.np, force.config, force.records
    n, layers, sectors = config.N, config.L, config.S
    nodes = n * layers * sectors
    if (layers != 2 or n < 2 or sectors < 6 or sectors % 2 or
            config.cell_count != (n - 1) * sectors or any(config.loads[7:])):
        return None
    width = 18 + (2 if config.loads[0] and config.loads[1] else 0)
    blocks = nodes * width
    if blocks * (4 + 9 * 8) > _MATRIX_BUDGET:
        return None
    for array, expected in ((positions, 3 * nodes), (residual, 3 * nodes),
                            (force.forces, 3 * nodes), (records, 230 * config.cell_count)):
        if (not isinstance(array, np.ndarray) or array.dtype != np.float64 or
                array.shape != (expected,) or not array.flags.c_contiguous or not array.flags.aligned):
            return None
    if not np.all(np.isfinite(residual)) or not np.array_equal(residual, force.forces):
        return None
    try:
        indices = np.empty(blocks, dtype=np.int32)
        data = np.empty((blocks, 3, 3), dtype=np.float64)
        with trace.span("static.native_tangent"):
            code = sidecar.dll.rf2_patch_tangent_v1(
                ct.byref(config), ct.sizeof(config), positions.ctypes.data_as(DP), positions.size,
                records.ctypes.data_as(DP), records.size, indices.ctypes.data_as(_IP), indices.size,
                data.ctypes.data_as(DP), data.size)
        if code:
            return None
        indptr = np.arange(nodes + 1, dtype=np.int32) * width
        with trace.span("static.csc"):
            matrix = bsr_matrix((data, indices, indptr), shape=(3 * nodes, 3 * nodes)).tocsc()
            matrix.sum_duplicates()
            matrix.eliminate_zeros()
        return matrix
    except (MemoryError, OverflowError, ValueError):
        return None
