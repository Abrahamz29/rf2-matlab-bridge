"""Build the tyre plugin against FEBio 4.13 on Windows with MinGW."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ARCHIVES = {
    "FEBio-v4.13.tar.gz": (
        "efc08104762a05f79b25fb3038bbb0f8ef84a7ae97e897983fc5a98b42e52f31",
        "FEBio-4.13",
    ),
    "superlu_mt-v4.1.0.tar.gz": (
        "b881755a6414dc7ab8aff55ef3c765ae0f52ed7c11b63fb7a9ad72803dac4487",
        "superlu_mt-4.1.0",
    ),
    "ninja-win.zip": (
        "07fc8261b42b20e71d1720b39068c2e14ffcee6396b76fb7a795fb460b78dc65",
        "ninja",
    ),
}


def build_cache_value(cache, name):
    for line in cache.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{name}:"):
            return line.split("=", 1)[1]
    raise ValueError(f"{name} missing from {cache}")


def checked_archive(path, checksum):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != checksum:
        raise ValueError(f"SHA-256 mismatch for {path}: {digest}")
    return path


def prepare_native_sources(root, archives):
    sources = {
        directory: checked_archive(archives / filename, checksum)
        for filename, (checksum, directory) in ARCHIVES.items()
    }
    root.mkdir(parents=True, exist_ok=True)
    for directory, archive in sources.items():
        destination = root / directory
        if destination.exists():
            continue
        with TemporaryDirectory(dir=root) as temporary:
            staging = Path(temporary)
            if archive.suffix == ".zip":
                shutil.unpack_archive(archive, staging / directory)
            else:
                with tarfile.open(archive, mode="r:gz") as source:
                    source.extractall(staging, filter="data")
            (staging / directory).rename(destination)

    febio = root / "FEBio-4.13"
    patch_env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(root))
    command = ["git", "-c", "core.autocrlf=false", "apply"]
    for filename in ("febio-4.13-mingw.patch", "febio-4.13-superlu-cleanup.patch"):
        patch = HERE / "toolchain" / filename
        applied = subprocess.run(
            [*command, "--reverse", "--check", patch], cwd=febio, env=patch_env,
            capture_output=True,
        )
        if applied.returncode:
            subprocess.run([*command, "--check", patch], cwd=febio, env=patch_env, check=True)
            subprocess.run([*command, patch], cwd=febio, env=patch_env, check=True)
        subprocess.run([*command, "--reverse", "--check", patch], cwd=febio,
                       env=patch_env, check=True)


def build_native(root, mingw, run, jobs):
    ninja = root / "ninja" / "ninja.exe"
    blas = (mingw.parent / "lib" / "libopenblas.dll.a").resolve(strict=True)
    cmake = [
        mingw / "cmake.exe", "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_C_COMPILER={mingw.joinpath('gcc.exe').as_posix()}",
        f"-DCMAKE_MAKE_PROGRAM={ninja.as_posix()}",
    ]
    superlu_source = root / "superlu_mt-4.1.0"
    superlu_build = root / "superlu-build"
    run([
        *cmake, "-S", superlu_source, "-B", superlu_build,
        "-DTHREAD_API=OPENMP", f"-DTPL_BLAS_LIBRARIES={blas.as_posix()}",
        "-DBUILD_SHARED_LIBS=OFF", "-Denable_tests=OFF", "-Denable_examples=OFF",
        "-Denable_fortran=OFF",
    ])
    run([mingw / "cmake.exe", "--build", superlu_build, "--parallel", str(jobs)])
    superlu_library = superlu_build / "SRC" / "libsuperlu_mt_OPENMP.a"
    febio_build = root / "native-build"
    run([
        *cmake, "-S", root / "FEBio-4.13", "-B", febio_build,
        f"-DCMAKE_CXX_COMPILER={mingw.joinpath('g++.exe').as_posix()}",
        "-DCMAKE_CXX_FLAGS_RELEASE=-O2 -DNDEBUG",
        "-DUSE_SUPERLU_MT=ON", f"-DSUPERLU_MT_INC:PATH={superlu_source.joinpath('SRC').as_posix()}",
        f"-DSUPERLU_MT_LIB:FILEPATH={superlu_library.as_posix()}",
        f"-DEXTRA_LIB={blas.as_posix()}",
        "-DSET_DEVCOMMIT=OFF", "-DUSE_MKL=OFF", "-DUSE_HYPRE=OFF", "-DUSE_MMG=OFF",
        "-DUSE_FFTW=OFF", "-DUSE_LEVMAR=OFF", "-DUSE_NLOPT=OFF", "-DUSE_ZLIB=OFF",
        "-DUSE_PDL=OFF",
    ])
    run([mingw / "cmake.exe", "--build", febio_build, "--parallel", str(jobs)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", required=True, type=Path)
    parser.add_argument("--plugin-build", required=True, type=Path)
    parser.add_argument("--archives", type=Path, help="Build FEBio from the pinned archives in this directory")
    parser.add_argument("--mingw-bin", type=Path, help="Directory containing gcc.exe, g++.exe and cmake.exe")
    parser.add_argument("--jobs", default=4, type=int)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if args.archives and args.mingw_bin is None:
        parser.error("building FEBio with --archives also requires --mingw-bin")

    root = args.toolchain.resolve()
    native = root / "native-build"
    cache = native / "CMakeCache.txt"
    if args.archives:
        prepare_native_sources(root, args.archives.resolve(strict=True))
    mingw = (
        args.mingw_bin.resolve(strict=True) if args.mingw_bin else
        Path(build_cache_value(cache, "CMAKE_CXX_COMPILER")).resolve(strict=True).parent
    )
    env = dict(os.environ, PATH=os.pathsep.join((str(mingw), os.environ["PATH"])))

    def run(command):
        subprocess.run(command, env=env, check=True)

    if args.archives:
        build_native(root, mingw, run, args.jobs)
    compiler = Path(build_cache_value(cache, "CMAKE_CXX_COMPILER")).resolve(strict=True)
    native_source = Path(build_cache_value(cache, "CMAKE_HOME_DIRECTORY")).resolve(strict=True)
    ninja = Path(build_cache_value(cache, "CMAKE_MAKE_PROGRAM")).resolve(strict=True)
    if compiler.parent != mingw:
        parser.error("--mingw-bin must match the compiler in the native build")
    if not (native / "bin" / "febio4.exe").is_file():
        parser.error(f"FEBio executable missing from {native / 'bin'}")
    plugin_build = args.plugin_build.resolve()
    run([
        mingw / "cmake.exe", "-G", "Ninja", "-S", HERE / "plugin", "-B", plugin_build,
        "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_CXX_COMPILER={compiler.as_posix()}",
        f"-DCMAKE_MAKE_PROGRAM={ninja.as_posix()}",
        f"-DFEBIO_SOURCE_DIR={native_source.as_posix()}", f"-DFEBIO_BUILD_DIR={native.as_posix()}",
    ])
    run([mingw / "cmake.exe", "--build", plugin_build, "--parallel", str(args.jobs)])


if __name__ == "__main__":
    main()
