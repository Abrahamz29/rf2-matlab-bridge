"""Build only the additive raw-buffer sector stage; existing core untouched."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from build_rf2_native_core import STRICT_FLAGS

def build(output,compiler=Path('C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe')):
    output=output.resolve();output.mkdir(parents=True,exist_ok=False)
    native=Path(__file__).parent/'native';dll=output/'rf2_runtime_sector_frame.dll'
    env=dict(os.environ);env['PATH']=str(compiler.parent)+os.pathsep+env.get('PATH','')
    cmd=[str(compiler),'-std=c11','-O2',*STRICT_FLAGS,'-shared',str(native/'rf2_runtime_sector_frame.c'),'-o',str(dll)]
    result=subprocess.run(cmd,env=env,capture_output=True,text=True)
    if result.returncode:raise RuntimeError(result.stderr)
    sources={name:hashlib.sha256((native/name).read_bytes()).hexdigest()
             for name in ('rf2_runtime_sector_frame.c','rf2_runtime_sector_frame.h')}
    manifest=dict(sources=sources,artifacts={dll.name:hashlib.sha256(dll.read_bytes()).hexdigest()},command=cmd)
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return dll

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',required=True,type=Path)
    print(build(p.parse_args().out))
