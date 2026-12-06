"""Build the standalone C core and, optionally, its MATLAB MEX adapter."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


NATIVE = Path(__file__).resolve().parent / "native"
STRICT_FLAGS = ("-fno-fast-math", "-ffp-contract=off", "-fno-tree-vectorize",
         "-msse2", "-mno-avx")
CORE_SOURCES = ("rf2_qsa_reduction.c", "rf2_tgm_codec.c", "rf2_lookup_prepare.c",
                "rf2_runtime_core.c", "rf2_runtime_bristle.c", "rf2_runtime_patch_load.c",
                "rf2_runtime_segments.c", "rf2_runtime_contact_geometry.c", "rf2_runtime_heat_wear.c",
                "rf2_runtime_collision_pool.c", "rf2_runtime_friction_prepare.c",
                "rf2_runtime_sector_frame.c",
                "rf2_runtime_force_phase.c", "rf2_runtime_force_pool.c", "rf2_runtime_force_cache.c",
                "rf2_runtime_force_contact.c", "rf2_runtime_force_tail.c",
                "rf2_runtime_collision_frame.c", "rf2_runtime_hub_motion.c",
                "rf2_runtime_step_prepare.c", "rf2_runtime_step_finish.c", "rf2_runtime_series.c",
                "rf2_qsa_patch_workspace.c", "rf2_qsa_patch_prepare.c", "rf2_qsa_axisymmetric.c",
                "rf2_qsa_structural_schedule.c",
                "rf2_qsa_calculated_output.c")
CORE_HEADERS = ("rf2_qsa_reduction.h", "rf2_tgm_codec.h", "rf2_lookup_prepare.h",
                "rf2_runtime_core.h", "rf2_runtime_bristle.h", "rf2_runtime_patch_load.h",
                "rf2_runtime_segments.h", "rf2_runtime_contact_geometry.h", "rf2_runtime_heat_wear.h",
                "rf2_runtime_collision_pool.h", "rf2_runtime_friction_prepare.h",
                "rf2_runtime_sector_frame.h",
                "rf2_runtime_force_phase.h", "rf2_runtime_force_pool.h", "rf2_runtime_force_cache.h",
                "rf2_runtime_force_contact.h", "rf2_runtime_force_tail.h",
                "rf2_runtime_collision_frame.h", "rf2_runtime_hub_motion.h",
                "rf2_runtime_step_prepare.h", "rf2_runtime_step_finish.h", "rf2_runtime_series.h",
                "rf2_qsa_patch_workspace.h", "rf2_qsa_patch_prepare.h", "rf2_qsa_axisymmetric.h",
                "rf2_bulk_windows_workers.h", "rf2_qsa_structural_schedule.h",
                "rf2_qsa_calculated_output.h")
INCLUDED_C = ("rf2_qsa_fast_block_v4.c", "rf2_qsa_fast_block_v3.c",
              "rf2_qsa_fast.c", "rf2_bulk_batch.c", "rf2_bulk.c", "rf2_qsa_stages.c")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(compiler, output, matlab_root=None, *, optimization="O2"):
    if optimization not in ("O2", "O3"):
        raise ValueError("Choose O2 or O3 for the strict native build")
    flags = ("-" + optimization, *STRICT_FLAGS)
    gcc = compiler.resolve(strict=True)
    gxx = gcc.with_name("g++.exe")
    objdump = gcc.with_name("objdump.exe")
    if output.exists():
        raise FileExistsError(f"Choose a fresh build directory: {output}")
    output = output.resolve()
    output.mkdir(parents=True)

    env = os.environ.copy()
    env["PATH"] = str(gcc.parent) + os.pathsep + env.get("PATH", "")
    commands = []

    def run(*args):
        command = list(map(str, args))
        commands.append(command)
        result = subprocess.run(command, env=env, text=True, capture_output=True)
        if result.returncode:
            raise RuntimeError(f"{command[0]} failed ({result.returncode}):\n{result.stderr}")
        return result.stdout

    sources = [NATIVE / name for name in (*CORE_HEADERS, *CORE_SOURCES, *INCLUDED_C)]
    objects = []
    for source in (NATIVE / name for name in CORE_SOURCES):
        target = output / (source.stem + ".o")
        run(gcc, "-std=c11", *flags, "-c", source, "-o", target)
        objects.append(target)
    dll = output / "rf2_native_core.dll"
    run(gcc, "-shared", "-Wl,--export-all-symbols", *objects, "-o", dll)

    artifacts = [dll]
    compilers = [gcc]
    if matlab_root is not None:
        matlab_root = matlab_root.resolve(strict=True)
        adapter = NATIVE / "rf2_native_mex.cpp"
        series_adapter = NATIVE / "rf2_native_r1_mex.cpp"
        version = matlab_root / "extern/version/cpp_mexapi_version.cpp"
        include = matlab_root / "extern/include"
        libs = matlab_root / "extern/lib/win64/mingw64"
        common = ("-I" + str(include), "-DMATLAB_MEX_FILE", "-DMATLAB_DEFAULT_RELEASE=R2017b")
        mex = output / "rf2NativeCore.mexw64"
        run(gxx, "-std=c++17", *flags, *common, "-shared",
            "-static-libgcc", "-static-libstdc++",
            adapter, series_adapter, version, *objects, libs / "exportsmexfileversion.def",
            libs / "libmx.lib", libs / "libmex.lib", "-o", mex)
        artifacts.append(mex)
        sources.extend((adapter, series_adapter, version))
        compilers.append(gxx)

    for artifact in artifacts:
        assembly = run(objdump, "-d", artifact)
        if re.search(r"\bv(?:f|fn)m(?:add|sub)[a-z0-9]+\b", assembly):
            raise RuntimeError(f"Unexpected fused arithmetic in {artifact}")
    manifest = {
        "schema": 1,
        "sources": {source.name: sha(source) for source in sources},
        "compilers": {str(tool): sha(tool) for tool in compilers},
        "artifacts": {artifact.name: sha(artifact) for artifact in artifacts},
        "commands": commands,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return artifacts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True, help="MinGW-w64 gcc.exe")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--matlab-root", type=Path)
    parser.add_argument("--optimization", choices=("O2", "O3"), default="O2")
    args = parser.parse_args()
    for artifact in build(args.compiler, args.out, args.matlab_root, optimization=args.optimization):
        print(artifact)


if __name__ == "__main__":
    main()
