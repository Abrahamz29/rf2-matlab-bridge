"""Load the locally compiled x64 RCPS S callback for R1 terrain sampling.

Same-host instruction behavior is observed here. Native-game parity still
requires a same-call terrain packet because inputs and other operations matter.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
from pathlib import Path
import platform

from tyres.tools.build_rf2_rcpss import SOURCE, VETTED_GCC_SHA256


def load_rcpss(path: Path):
    path = Path(path).resolve()
    if platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError("An x64 host with SSE is required")
    report = json.loads(path.with_suffix(".build.json").read_text(encoding="utf-8"))
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    if (sha(path) != report.get("output_sha256") or
            sha(SOURCE) != report.get("source_sha256") or
            report.get("compiler_sha256") != VETTED_GCC_SHA256 or
            report.get("output") != str(path) or
            report.get("architecture", "").lower() not in ("amd64", "x86_64") or
            "rcpss" not in report.get("primitive_disassembly", "").lower()):
        raise ValueError("Local RCPS S build provenance differs")
    library = ctypes.CDLL(str(path))
    primitive = library.rf2_rcpss
    primitive.argtypes = [ctypes.c_float]
    primitive.restype = ctypes.c_float

    def rcpss(value: float) -> float:
        return float(primitive(value))

    rcpss.library = library
    rcpss.build_report = report
    return rcpss
