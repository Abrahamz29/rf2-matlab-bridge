"""Load the locally compiled scalar RSQRTSS primitive for prepared kernels.

Approximation is performed by the actual host CPU instruction, not 1/sqrt.
This establishes same-host instruction behavior, not cross-CPU bit identity.
"""
import ctypes
import hashlib
import json
from pathlib import Path


def load_rsqrtss(path):
    """Return float32-input/float32-output callable from a verified local build.

    The sibling .build.json binds the DLL to its locally generated manifest.
    It is provenance checking, not a security signature or native-game parity.
    """
    path=Path(path).resolve()
    report=json.loads(path.with_suffix('.build.json').read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest()!=report['output_sha256']:
        raise ValueError('Local SSE helper differs from its recorded build')
    library=ctypes.CDLL(str(path))
    primitive=library.rf2_rsqrtss
    primitive.argtypes=[ctypes.c_float];primitive.restype=ctypes.c_float
    def rsqrtss(value):
        return primitive(value)
    rsqrtss.library=library
    rsqrtss.build_report=report
    return rsqrtss
