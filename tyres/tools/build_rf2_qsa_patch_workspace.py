"""Build the additive persistent QSA Patch workspace with strict FP flags."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def build(compiler, output):
    compiler, output = Path(compiler).resolve(), Path(output).resolve()
    folder = Path(__file__).parent / 'native'
    names = ('rf2_qsa_patch_workspace.c', 'rf2_qsa_patch_workspace.h',
             'rf2_qsa_fast_block_v4.c', 'rf2_qsa_fast_block_v3.c',
             'rf2_qsa_fast.c', 'rf2_bulk_batch.c', 'rf2_bulk_windows_workers.h', 'rf2_bulk.c', 'rf2_qsa_stages.c')
    if output.exists() or output.suffix.lower() != '.dll':
        raise ValueError('Fresh DLL output required')
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [str(compiler), '-O2', '-fno-fast-math', '-ffp-contract=off',
               '-fno-tree-vectorize', '-msse2', '-mno-avx', '-shared',
               str(folder / names[0]), '-o', str(output)]
    env = os.environ.copy()
    env['PATH'] = str(compiler.parent) + os.pathsep + env.get('PATH', '')
    subprocess.run(command, env=env, check=True, capture_output=True)
    assembly = subprocess.run([str(compiler.parent / 'objdump.exe'), '-d', str(output)],
                              check=True, capture_output=True, text=True).stdout
    if any(op in assembly for op in ('vfmadd', 'vfmsub')):
        raise RuntimeError('Unexpected FMA')
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    report = dict(sources={name: digest(folder / name) for name in names},
                  compiler=str(compiler), compiler_sha256=digest(compiler),
                  command=command, output=str(output),
                  output_sha256=digest(output), fma_in_disassembly=False)
    output.with_suffix('.build.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.compiler, args.out), indent=2))
