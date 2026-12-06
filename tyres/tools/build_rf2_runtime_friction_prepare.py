"""Build a standalone Windows DLL with strict floating-point arithmetic."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(compiler, output):
    compiler = Path(compiler).resolve(strict=True)
    output = Path(output).resolve()
    stamp = output.with_suffix(".build.json")
    if output.suffix.lower() != ".dll" or output.exists() or stamp.exists():
        raise ValueError("Fresh DLL output and build manifest required")
    native = Path(__file__).resolve().parent / "native"
    names = ("rf2_runtime_friction_prepare.c", "rf2_runtime_friction_prepare.h")
    hashes = {name: sha(native / name) for name in names}
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [str(compiler), "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
               "-fno-fast-math", "-ffp-contract=off", "-fexcess-precision=standard",
               "-fno-tree-vectorize", "-msse2", "-mno-avx", "-shared",
               str(native / names[0]), "-o", str(output)]
    env = os.environ.copy()
    env["PATH"] = str(compiler.parent) + os.pathsep + env.get("PATH", "")
    subprocess.run(command, env=env, check=True)
    objdump = compiler.with_name("objdump.exe")
    instructions = subprocess.run([str(objdump), "-d", str(output)], env=env,
                                  check=True, capture_output=True, text=True).stdout
    if re.search(r"\bvfn?m(?:add|sub)", instructions):
        raise ValueError("Unexpected fused multiply-add/subtract in DLL")
    if hashes != {name: sha(native / name) for name in names}:
        raise ValueError("Native source changed during compilation")
    record = dict(sources=hashes, compiler=str(compiler), compiler_sha256=sha(compiler),
                  command=command, output=str(output), output_sha256=sha(output),
                  fma_in_disassembly=False)
    stamp.write_text(json.dumps(record, indent=2) + "\n")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.compiler, args.out), indent=2))
