"""Numerical runtime qualified for sharing one immutable SuperLU factor in Ultra."""
import base64
import csv
import ctypes
import hashlib
import json
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from importlib.metadata import distribution
from pathlib import Path
from threading import current_thread, main_thread


_REVISION = "e4e854eaa8f18d807cd3496028e257e36caa93cc"
_VERSIONS = {"numpy": "2.5.5", "scipy": "1.18.1"}
_BINARIES = {
    "scipy/sparse/linalg/_dsolve/_superlu.cp314-win_amd64.pyd":
        "000bcd06584ff04d07c1893ceb8725ca1a2d099560be74eef75e83351a02bdba",
    "scipy.libs/libscipy_openblas-197ee2fc9b4d071f7e048078cac74115.dll":
        "197ee2fc9b4d071f7e048078cac741151a6585d871061cf5f88c0c73e31963a5",
    "numpy.libs/libscipy_openblas64_-4e39871015dc1470c682dc512497ee22.dll":
        "4e39871015dc1470c682dc512497ee22cc0dd189fc35aac1d6767605843f2a7a",
}
_FINGERPRINT = hashlib.sha256(json.dumps([_VERSIONS, _REVISION, _BINARIES],
    sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()
_DEDICATED_JOB = ContextVar("qsa_dedicated_normal_prediction_job", default=False)


@contextmanager
def normal_prediction_job():
    """The dedicated CLI owns this process's BLAS settings for its synchronous job."""
    token = _DEDICATED_JOB.set(current_thread() is main_thread())
    try:
        yield
    finally:
        _DEDICATED_JOB.reset(token)


def job_owns_runtime():
    return _DEDICATED_JOB.get() and current_thread() is main_thread()


def _file_identity(path):
    stat = path.stat()
    return path, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


@lru_cache(maxsize=2)
def _verified(package, manifest, binaries):
    with manifest[0].open(encoding="utf-8", newline="") as stream:
        records = {name: value for name, value, _ in csv.reader(stream)}
    for name, identity in binaries:
        with identity[0].open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").digest()
        encoded = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
        if digest.hex() != _BINARIES[name] or records.get(name) != "sha256=" + encoded:
            return False
    return True


def _qualified():
    if sys.platform != "win32" or sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 14):
        return None
    from ctypes.util import dllist
    import numpy
    import scipy
    from scipy.sparse.linalg._dsolve import _superlu

    if (not sys._is_gil_enabled() or numpy.__version__ != _VERSIONS["numpy"]
            or scipy.__version__ != _VERSIONS["scipy"] or scipy.version.git_revision != _REVISION):
        return None
    expected_names = {Path(name).name for name in _BINARIES}
    loaded = {Path(path).resolve() for path in dllist() if path and Path(path).name in expected_names}
    libraries = []
    for module, suffix in ((numpy, "64_"), (scipy, "")):
        package = module.__name__
        dist = distribution(package)
        root = Path(module.__file__).resolve().parents[1]
        if Path(dist.locate_file("")).resolve() != root or dist.version != _VERSIONS[package]:
            return None
        record = root / f"{package}-{dist.version}.dist-info" / "RECORD"
        binaries = []
        for name in _BINARIES:
            if not name.startswith(package):
                continue
            path = (root / name).resolve(strict=True)
            if path not in loaded or (path.suffix == ".pyd" and path != Path(_superlu.__file__).resolve()):
                return None
            loaded.remove(path)
            binaries.append((name, _file_identity(path)))
            if path.suffix == ".dll":
                libraries.append((path, suffix))
        if not _verified(package, _file_identity(record), tuple(binaries)):
            return None
    if loaded:
        return None
    return tuple(libraries), _superlu.SuperLU


def qualified_runtime():
    """Check the loaded modules and wheel RECORDs without changing BLAS settings."""
    try:
        return _qualified()
    except (ImportError, OSError, AttributeError, LookupError, TypeError, ValueError, csv.Error):
        return None


def package_fingerprint():
    return _FINGERPRINT if qualified_runtime() is not None else None


@contextmanager
def single_threaded_blas(runtime):
    """Limit both loaded BLAS pools and restore them after all solver threads join."""
    if not job_owns_runtime():
        raise ValueError("Parallel prediction requires its dedicated foreground process")
    saved = []
    try:
        for path, suffix in runtime[0]:
            lib = ctypes.CDLL(str(path))
            get = getattr(lib, "scipy_openblas_get_num_threads" + suffix)
            get.argtypes, get.restype = [], ctypes.c_int
            set_count = getattr(lib, "scipy_openblas_set_num_threads" + suffix)
            set_count.argtypes, set_count.restype = [ctypes.c_int], None
            prior = get()
            if prior < 1:
                raise ValueError("Invalid OpenBLAS worker count")
            saved.append((get, set_count, prior))
            set_count(1)
            if get() != 1:
                raise ValueError("Cannot limit OpenBLAS workers")
        yield
    finally:
        failed = False
        for get, set_count, prior in reversed(saved):
            try:
                set_count(prior)
                failed |= get() != prior
            except (OSError, ValueError, ctypes.ArgumentError):
                failed = True
        if failed:
            raise RuntimeError("Unable to restore the job's original OpenBLAS worker counts")
