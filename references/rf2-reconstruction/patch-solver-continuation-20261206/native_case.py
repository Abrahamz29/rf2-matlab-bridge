"""Isolated array owner for pre-existing verified native Patch workspace APIs."""

import os

for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(k, "1")
import ctypes as ct
from pathlib import Path
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from tyres.reconstruction.qsa_patch_resident import (
    Config,
    Initial,
    View,
    DP,
    PatchWorkspaceLibrary,
)
from tyres.tools.tyre_build_patch_static import static_library
from tyres.reconstruction.qsa_air_volume import air_volume


def ptr(v):
    return v.ctypes.data_as(DP)


def config(d):
    cfg = Config()
    for k, t in cfg._fields_:
        if k in ("loads", "normal"):
            setattr(cfg, k, t(*d[k]))
        elif issubclass(t, ct._Pointer):
            setattr(cfg, k, d[k].ctypes.data_as(t))
        else:
            setattr(cfg, k, d[k].item() if hasattr(d[k], "item") else d[k])
    return cfg


class NativeCase:
    def __init__(self, a, *, workers=6):
        n, layers, sectors, cells = (
            int(a[key]) for key in ("N", "L", "S", "cell_count")
        )
        count = n * layers * sectors
        if layers != 2 or sectors < 6 or n < 2 or cells != sectors * (n - 1):
            raise ValueError(
                "the experiment requires a complete periodic two-layer mesh"
            )
        if not 1 <= workers <= 8 or count > (2**31 - 1) // 3:
            raise ValueError(
                "worker count or native node count outside the supported range"
            )
        arrays = dict(
            m=count,
            g=n,
            reference=24 * cells,
            scales=cells,
            maps=120 * cells,
            links=32 * n,
            anchor_targets=3 * count,
            anchor_k=n,
            plane_k=n,
            x0=3 * count,
            records=230 * cells,
            normal=3,
            loads=10,
            initial=9,
            indices=8 * cells,
            ends=8,
            inner_profile=n,
        )
        if "f0" in a:
            arrays["f0"] = 3 * count
        if "contact0" in a:
            arrays["contact0"] = count
        a = dict(a)
        for key, size in arrays.items():
            values = np.asarray(a[key])
            dtype = np.uint32 if key in ("indices", "ends") else np.float64
            if values.size != size or values.dtype != dtype:
                raise ValueError(f"{key} must contain {size} values of {dtype}")
            a[key] = np.ascontiguousarray(values).reshape(-1)
        if np.max(a["indices"]) >= count or not np.isfinite(a["initial"]).all():
            raise ValueError("invalid bulk cells or initial controller")
        self.a = a
        self.c = config(a)
        self.N, self.S, self.L = self.c.N, self.c.S, self.c.L
        self.nd = 3 * self.N * self.S * self.L
        self.radius = 2 if self.c.loads[0] and self.c.loads[1] else 1
        if any(self.c.loads[7:]):
            raise ValueError("global torque derivative requires a separate check")
        self.x0 = a["x0"]
        self.z = np.zeros_like(self.x0)
        self.core = PatchWorkspaceLibrary(str(a["dll_path"]))
        self.st = static_library(self.core)
        if self.st is None:
            raise ValueError(
                "Build the verified rf2_qsa_patch_static sidecar beside the core"
            )
        self.workers = workers
        self.h, self.view = self.native(
            self.st.dll, self.x0, self.z, self.z, np.zeros(self.nd // 3), a["records"]
        )
        self.calls = 0

    def native(self, lib, x, v, f, contact, records):
        h = ct.c_void_p()
        raw = self.a["initial"]
        init = Initial(*[int(v) for v in raw[:4]], *raw[4:])
        err = lib.rf2_patch_create(
            ct.byref(self.c),
            ct.byref(init),
            ptr(x),
            ptr(v),
            ptr(f),
            ptr(contact),
            ptr(records),
            ct.byref(h),
        )
        if err:
            raise ValueError(("create", err))
        view = View()
        if lib.rf2_patch_set_worker_count(h, self.workers) or lib.rf2_patch_get_view(
            h, ct.byref(view)
        ):
            lib.rf2_patch_destroy(h)
            raise ValueError("cannot initialize the native Patch workspace")
        return h, view

    def force(self, x):
        x = np.ascontiguousarray(x, dtype=float)
        if x.shape != (self.nd,):
            raise ValueError("wrong number of coordinates in the static-force request")
        self.calls += 1
        code = self.st.dll.rf2_patch_static_force(
            self.h, self.nd // 3, ptr(x), self.c.loads
        )
        if code:
            raise ValueError(("force", code))
        return np.ctypeslib.as_array(self.view.forces, shape=(self.nd,)).copy()

    def regular(self, max_steps, max_s, *, candidate=None):
        from time import perf_counter

        if candidate is None:
            x = self.x0
            f = self.a.get("f0", self.z)
            contact = self.a.get("contact0", self.z[: self.nd // 3])
            records = self.a["records"]
        else:
            x = candidate
            f = self.force(x)
            contact = np.ctypeslib.as_array(self.view.contact, shape=(self.nd // 3,))
            records = np.ctypeslib.as_array(
                self.view.records, shape=(230 * self.c.cell_count,)
            )
        lib = self.core.dll
        h, v = self.native(lib, x, self.z, f, contact, records)
        t = perf_counter()
        try:
            while v.status[0] < max_steps and perf_counter() - t < max_s:
                err = lib.rf2_patch_advance(h, 100)
                if err or lib.rf2_patch_get_view(h, ct.byref(v)):
                    raise ValueError(f"ordinary C advance or view failed ({err})")
                if v.status[1]:
                    break
            x = np.ctypeslib.as_array(v.positions, shape=(self.nd,)).copy()
            contact = np.ctypeslib.as_array(v.contact, shape=(self.nd // 3,)).copy()
            row = dict(
                steps=v.status[0],
                converged=bool(v.status[1]),
                residualN=v.metric[3],
                thresholdN=self.c.threshold,
                elapsedSeconds=perf_counter() - t,
                history=list(v.history),
                rampDamping=list(v.control),
            )
            return x, contact, row
        finally:
            lib.rf2_patch_destroy(h)

    def close(self):
        self.st.dll.rf2_patch_destroy(self.h)

    def observed(self, x, c):
        p = x.reshape(-1, 3)
        return dict(
            normalForceN=float(sum(c)),
            loadedNodes=int(np.count_nonzero(c > 0)),
            volumeM3=air_volume(
                p,
                self.a["inner_profile"],
                section_count=self.S,
                layer_count=self.L,
                rim_volume=float(self.a["rim_volume"]),
            ).volume,
            momentNm=np.cross(p, c[:, None] * self.a["normal"]).sum(axis=0).tolist(),
        )

    def compare(self, x, c, xref, cref):
        a, b = self.observed(x, c), self.observed(xref, cref)
        active = (c > 0) | (cref > 0)
        return dict(
            new=a,
            reference=b,
            forceDifferenceN=a["normalForceN"] - b["normalForceN"],
            volumeDifferenceM3=a["volumeM3"] - b["volumeM3"],
            momentDifferenceNm=(np.array(a["momentNm"]) - b["momentNm"]).tolist(),
            changedContactNodes=int(np.count_nonzero((c > 0) != (cref > 0))),
            maxContactDifferenceN=float(np.abs(c - cref).max()),
            rmsContactDifferenceN=float(np.linalg.norm(c - cref) / np.sqrt(c.size)),
            activeRmsContactDifferenceN=float(
                np.linalg.norm((c - cref)[active]) / np.sqrt(np.count_nonzero(active))
            )
            if np.any(active)
            else 0.0,
            integratedAbsoluteContactDifferenceN=float(np.abs(c - cref).sum()),
            maxNodeDisplacementM=float(
                np.linalg.norm((x - xref).reshape(-1, 3), axis=1).max()
            ),
        )
