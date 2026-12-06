"""Load a separately built, source-bound native accelerator for tyreBuild."""

import ctypes
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path


NATIVE = Path(__file__).resolve().with_name("native")
WINDOWS_RUNTIME = "libwinpthread-1.dll"


@dataclass(frozen=True)
class NativeSidecar:
    dll: ctypes.CDLL
    binary_sha256: str
    manifest_sha256: str


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_sidecar(core, name, sources):
    """Return None for a core build without the optional accelerator."""
    path = Path(core).resolve(strict=True).with_name(name + ".dll")
    if not path.is_file():
        return None
    stamp = path.with_suffix(".build.json")
    manifest_bytes = stamp.read_bytes()
    manifest = json.loads(manifest_bytes)
    binary_sha = _sha(path)
    inventory = {source: _sha(NATIVE / source) for source in sources}
    if (not isinstance(manifest, dict) or manifest.get("schema") != 1 or manifest.get("output_sha256") != binary_sha
            or manifest.get("sources") != inventory):
        raise ValueError(f"Native accelerator fingerprint differs for {path.name}")
    dependencies = manifest.get("dependencies", {})
    if not isinstance(dependencies, dict) or set(dependencies) - {WINDOWS_RUNTIME}:
        raise ValueError(f"Unrecognized dependency for {path.name}")
    if dependencies:
        if _sha(path.with_name(WINDOWS_RUNTIME)) != dependencies[WINDOWS_RUNTIME]:
            raise ValueError(f"Native runtime fingerprint differs for {path.name}")
        with os.add_dll_directory(str(path.parent)):
            library = ctypes.CDLL(str(path))
    else:
        library = ctypes.CDLL(str(path))
    return NativeSidecar(library, binary_sha, hashlib.sha256(manifest_bytes).hexdigest())
