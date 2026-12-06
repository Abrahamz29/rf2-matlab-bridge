"""Build the standalone QSA Case0–2 DLL with pinned inputs."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


SOURCE_DIR = Path(__file__).resolve().parent / "native"
SOURCE_NAMES = ("rf2_qsa_axisymmetric.c", "rf2_qsa_axisymmetric.h", "rf2_bulk_batch.c", "rf2_bulk.c")
FP_FLAGS = ("-O2", "-fno-fast-math", "-ffp-contract=off", "-fno-tree-vectorize", "-msse2", "-mno-avx")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(compiler, output):
    compiler = compiler.resolve(strict=True)
    output = output.resolve()
    manifest_path = output.with_suffix(".build.json")
    if output.suffix.lower() != ".dll" or output.exists() or manifest_path.exists():
        raise ValueError("Fresh DLL output and build manifest required")
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PATH"] = str(compiler.parent) + os.pathsep + env.get("PATH", "")
    command = [str(compiler), "-std=c11", *FP_FLAGS, "-shared", "-Wl,--export-all-symbols",
               str(SOURCE_DIR / SOURCE_NAMES[0]), str(SOURCE_DIR / "rf2_bulk_batch.c"), "-o", str(output)]
    subprocess.run(command, env=env, check=True)
    assembly = subprocess.run([str(compiler.with_name("objdump.exe")), "-d", str(output)],
                              env=env, check=True, text=True, capture_output=True).stdout
    if re.search(r"\bv(?:f|fn)m(?:add|sub)[a-z0-9]+\b", assembly):
        raise RuntimeError("Unexpected fused arithmetic in the axisymmetric DLL")
    manifest = dict(output_sha256=sha(output), compiler=str(compiler), compiler_sha256=sha(compiler),
                    sources={name: sha(SOURCE_DIR / name) for name in SOURCE_NAMES}, command=command)
    with manifest_path.open("x", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)
        file.write("\n")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(build(args.compiler, args.out))
