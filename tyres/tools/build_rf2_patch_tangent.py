"""Build only the optional static Patch tangent sidecar next to a Windows x64 core."""

import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from tyres.tools.build_rf2_native_core import STRICT_FLAGS, build_accelerator
from tyres.tools.tyre_build_patch_tangent import TANGENT_NAME, TANGENT_SOURCES


def build(compiler, output):
    gcc = compiler.resolve(strict=True)
    target = (TANGENT_NAME, TANGENT_SOURCES[:1], TANGENT_SOURCES[1:])
    output.mkdir(parents=True, exist_ok=True)
    artifact = output / (TANGENT_NAME + ".dll")
    manifest = artifact.with_suffix(".build.json")
    if artifact.exists() or manifest.exists():
        raise FileExistsError(f"Choose an output without an existing tangent sidecar: {output}")
    env = dict(os.environ, PATH=str(gcc.parent) + os.pathsep + os.environ.get("PATH", ""))
    commands = []

    def run(*args):
        command = list(map(str, args))
        commands.append(command)
        return subprocess.run(command, env=env, check=True, capture_output=True, text=True).stdout

    machine = run(gcc, "-dumpmachine")
    if "x86_64" not in machine or "mingw" not in machine:
        raise ValueError("The tangent sidecar requires a Windows x64 MinGW compiler")
    with TemporaryDirectory(dir=output) as temp:
        folder = Path(temp)
        binary = build_accelerator(target, gcc=gcc, gxx=gcc.with_name("g++.exe"),
                                   objdump=gcc.with_name("objdump.exe"), output=folder,
                                   flags=("-O3", *STRICT_FLAGS), run=run, commands=commands)
        # This plain C sidecar does not use any third-party runtime.
        if (folder / "libwinpthread-1.dll").exists():
            raise RuntimeError("Unexpected external runtime in the tangent build")
        # Windows rename and POSIX hard links both create exclusively. Stage
        # on the destination volume and publish the finished DLL last.
        publish = os.rename if os.name == "nt" else os.link
        publish(binary.with_suffix(".build.json"), manifest)
        try:
            publish(binary, artifact)
        except OSError:
            manifest.unlink()
            raise
    return artifact


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(build(args.compiler, args.out))
