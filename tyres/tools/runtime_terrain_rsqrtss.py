"""Load the locally built x64 RSQRTSS callback for finite prepared kernels."""
from __future__ import annotations

import ctypes
import hashlib
import json
from pathlib import Path
import platform

from tyres.tools.build_rf2_rcpss import VETTED_GCC_SHA256
from tyres.tools.build_rf2_rsqrtss import SOURCE


def load_rsqrtss(path: Path):
    path = Path(path).resolve()
    if platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError("An x64 host with SSE is required")
    report = json.loads(path.with_suffix(".build.json").read_text(encoding="utf-8"))
    digest = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    if (digest(path) != report.get("output_sha256") or
            digest(SOURCE) != report.get("source_sha256") or
            report.get("source") != str(SOURCE) or
            report.get("compiler_sha256") != VETTED_GCC_SHA256 or
            report.get("output") != str(path) or
            report.get("architecture", "").lower() not in ("amd64", "x86_64") or
            report.get("primitive_disassembly", "").lower().count("rsqrtss") != 1 or
            "call" in report.get("primitive_disassembly", "").lower()):
        raise ValueError("Local RSQRTSS build provenance differs")
    library = ctypes.CDLL(str(path))
    primitive = library.rf2_rsqrtss
    primitive.argtypes = [ctypes.c_float]
    primitive.restype = ctypes.c_float

    def rsqrtss(value: float) -> float:
        return float(primitive(value))

    rsqrtss.library = library
    rsqrtss.build_report = report
    return rsqrtss
