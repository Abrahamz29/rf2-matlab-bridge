"""Build a hash-gated, instruction-checked local RCPS S helper on Windows."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess

VETTED_GCC_SHA256 = "25c282d3ad4880f11f381d07316e65e21a42d691887e9cc580fd9196b492b1d3"
SOURCE = Path(__file__).resolve().parent / "native/rf2_rcpss.c"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(compiler: Path, output: Path) -> dict:
    compiler, output = Path(compiler).resolve(), Path(output).resolve()
    if platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError("An x64 host with SSE is required")
    if not compiler.is_file() or digest(compiler) != VETTED_GCC_SHA256:
        raise ValueError("The selected GCC is not the vetted local compiler")
    if output.suffix.lower() != ".dll" or output.exists():
        raise ValueError("Choose a fresh DLL output path")
    objdump = compiler.with_name("objdump.exe")
    if not objdump.is_file():
        raise FileNotFoundError(objdump)
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [str(compiler), "-O2", "-fno-fast-math", "-shared", "-msse2",
               "-mno-avx", str(SOURCE), "-o", str(output)]
    environment = os.environ.copy()
    environment["PATH"] = str(compiler.parent) + os.pathsep + environment.get("PATH", "")
    completed = subprocess.run(command, capture_output=True, text=True,
                               env=environment)
    if completed.returncode:
        raise RuntimeError("Compiler failed: " + (completed.stdout + completed.stderr).strip())
    disassembly = subprocess.run([str(objdump), "-d", str(output)], check=True,
                                 capture_output=True, text=True).stdout
    marker = "<rf2_rcpss>:"
    if marker not in disassembly:
        raise RuntimeError("Missing exported scalar reciprocal")
    body = disassembly.split(marker, 1)[1].split("\n\n", 1)[0]
    if body.lower().count("rcpss") != 1 or "call" in body.lower():
        raise RuntimeError("Expected one direct RCPS S instruction without calls")
    report = {"source": str(SOURCE), "source_sha256": digest(SOURCE),
              "compiler": str(compiler), "compiler_sha256": digest(compiler),
              "command": command, "architecture": platform.machine(),
              "output": str(output), "output_sha256": digest(output),
              "primitive_disassembly": body.strip()}
    output.with_suffix(".build.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.compiler, args.out), indent=2))


if __name__ == "__main__":
    main()
