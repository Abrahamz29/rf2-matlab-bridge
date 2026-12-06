"""Build a standalone strict-float C structural scheduler with existing solvers."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


NAMES = ("rf2_qsa_structural_schedule.c", "rf2_qsa_structural_schedule.h",
         "rf2_qsa_axisymmetric.c", "rf2_qsa_axisymmetric.h", "rf2_qsa_patch_workspace.c",
         "rf2_qsa_patch_workspace.h", "rf2_qsa_fast_block_v4.c", "rf2_qsa_fast_block_v3.c",
         "rf2_qsa_fast.c", "rf2_bulk_batch.c", "rf2_bulk_windows_workers.h", "rf2_bulk.c", "rf2_qsa_stages.c")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(compiler, output):
    output, compiler = Path(output).resolve(), Path(compiler).resolve(strict=True)
    stamp = output.with_suffix(".build.json")
    if output.suffix.lower() != ".dll" or output.exists() or stamp.exists():
        raise ValueError("Fresh DLL output and build manifest required")
    native = Path(__file__).resolve().parent / "native"
    hashes = {name: sha(native / name) for name in NAMES}
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [str(compiler), "-std=c11", "-O2", "-fno-fast-math", "-ffp-contract=off",
        "-fno-tree-vectorize", "-msse2", "-mno-avx", "-shared", "-Wl,--export-all-symbols",
        *(str(native / name) for name in (NAMES[0], NAMES[2], NAMES[4])), "-o", str(output)]
    env = os.environ.copy()
    env["PATH"] = str(compiler.parent) + os.pathsep + env.get("PATH", "")
    subprocess.run(command, env=env, check=True)
    if hashes != {name: sha(native / name) for name in NAMES}:
        raise ValueError("Native source changed during compilation")
    record = dict(sources=hashes, compiler=str(compiler), compiler_sha256=sha(compiler),
                  command=command, output=str(output), output_sha256=sha(output))
    stamp.write_text(json.dumps(record, indent=2) + "\n")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.compiler, args.out), indent=2))
