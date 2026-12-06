"""Optional ordered source-node mass integration for a single verified structural grid."""
import ctypes
import hashlib
import math
from pathlib import Path

import numpy as np

from tyres.reconstruction.qsa_bulk import TETRAHEDRA
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.tools.tyre_build_native_sidecar import load_sidecar
from tyres.tools.tyre_build_structure_mesh import Buffer, supports_native_layout


class SourceMass:
    def __init__(self, library):
        self.assemble = library.dll.rf2_qsa_source_mass_v1
        self.assemble.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  ctypes.POINTER(Buffer), ctypes.c_size_t)
        self.assemble.restype = ctypes.c_int
        self.tetrahedra = np.ascontiguousarray(TETRAHEDRA, dtype=np.uint32)
        if self.tetrahedra.shape != (10, 4):
            raise ValueError("Source mass ABI requires ten four-node tetrahedra")
        self.identity = dict(adapterSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                             binarySha256=library.binary_sha256, manifestSha256=library.manifest_sha256)

    def __call__(self, inner, outer, sections, layers, bulk):
        nodes = len(inner)
        if (len(outer) != nodes or len(bulk) != nodes or nodes < 2 or sections < 4 or sections % 2
                or layers < 2 or sections * layers * nodes > 0x7fffffff // 3
                or any(len(pair) != 2 or not all(map(math.isfinite, pair)) for pair in (*inner, *outer))):
            return None
        try:
            # The source constructor only consumes node positions, not the eight
            # neighbor objects of each display node. Preserve its arithmetic order.
            profile = []
            for layer in range(layers):
                fraction = layer / (layers - 1)
                profile.extend(((b[0]-a[0])*fraction+a[0], (b[1]-a[1])*fraction+a[1])
                               for a, b in zip(inner, outer, strict=True))
            positions = []
            for sector in range(sections):
                sine, cosine = sin_cos((sector * 6.283185307179586) / sections)
                positions.extend((x, radius*cosine, radius*sine) for x, radius in profile)
            coordinates = np.ascontiguousarray(positions, dtype=np.float64)
            density = np.array([(bulk[i+1].sample(298.15).values[0] + bulk[i].sample(298.15).values[0]) * .5
                                for i in range(nodes-1)], dtype=np.float64)
            masses = np.empty(len(positions))
            volumes = np.empty_like(masses)
            arrays = (self.tetrahedra, coordinates, density, masses, volumes)
            buffers = (Buffer * len(arrays))(*(Buffer(a.ctypes.data, a.nbytes) for a in arrays))
            code = self.assemble(sections, layers, nodes, buffers, len(buffers))
            if code == 0:
                return tuple(positions), masses.tolist(), volumes.tolist()
        except (MemoryError, ArithmeticError, ValueError):
            pass
        return None


def load_source_mass(model, core):
    if not supports_native_layout(model):
        return None
    try:
        library = load_sidecar(core, "rf2_qsa_source_mass", ("rf2_qsa_source_mass.c",))
        return SourceMass(library) if library is not None else None
    except (AttributeError, OSError, TypeError, ValueError):
        # An absent, untrusted or incompatible optional library cannot serve this grid.
        return None
