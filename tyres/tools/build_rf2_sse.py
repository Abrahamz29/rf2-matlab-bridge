"""Build the local scalar SSE primitive with an explicitly selected MinGW GCC."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def build(compiler,output):
    compiler=Path(compiler).resolve();output=Path(output).resolve()
    source=Path(__file__).resolve().parent/'native/rf2_sse.c'
    if output.suffix.lower()!='.dll':raise ValueError('Windows DLL output required')
    if not compiler.is_file():raise FileNotFoundError(compiler)
    if output.exists():raise FileExistsError('Choose a new build output to preserve provenance')
    output.parent.mkdir(parents=True,exist_ok=True)
    command=[str(compiler),'-O2','-fno-fast-math','-shared','-msse2','-mno-avx',str(source),'-o',str(output)]
    environment=os.environ.copy()
    environment['PATH']=str(compiler.parent)+os.pathsep+environment.get('PATH','')
    completed=subprocess.run(command,capture_output=True,text=True,env=environment)
    if completed.returncode:
        raise RuntimeError('Compiler failed: '+(completed.stdout+completed.stderr).strip())
    objdump=compiler.parent/'objdump.exe'
    disassembly=subprocess.run([str(objdump),'-d',str(output)],check=True,capture_output=True,text=True).stdout
    marker='<rf2_rsqrtss>:'
    if marker not in disassembly:raise RuntimeError('Missing exported primitive in disassembly')
    body=disassembly.split(marker,1)[1].split('\n\n',1)[0]
    if 'rsqrtss' not in body or 'call' in body:raise RuntimeError('Expected direct RSQRTSS without helper calls')
    report=dict(source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                compiler=str(compiler),compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                command=command,output=str(output),output_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                primitive_disassembly=body.strip())
    output.with_suffix('.build.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler',required=True,type=Path);parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args();print(json.dumps(build(args.compiler,args.out),indent=2))
