"""Build isolated ordered hex-force DLL with explicit compiler provenance."""
import argparse,hashlib,json,os,subprocess
from pathlib import Path

def build(compiler,output):
    compiler=Path(compiler).resolve();output=Path(output).resolve();source=Path(__file__).parent/'native/rf2_bulk.c'
    if output.exists():raise FileExistsError(output)
    if output.suffix.lower()!='.dll':raise ValueError('DLL output required')
    output.parent.mkdir(parents=True,exist_ok=True)
    command=[str(compiler),'-O2','-fno-fast-math','-ffp-contract=off','-fno-tree-vectorize','-msse2','-mno-avx','-shared',str(source),'-o',str(output)]
    env=os.environ.copy();env['PATH']=str(compiler.parent)+os.pathsep+env.get('PATH','')
    subprocess.run(command,env=env,check=True,capture_output=True)
    asm=subprocess.run([str(compiler.parent/'objdump.exe'),'-d',str(output)],check=True,capture_output=True,text=True).stdout
    body=asm.split('<rf2_hex_force>:',1)[1].split('\n\n',1)[0]
    if any(x in body for x in ('vfmadd','vfmsub')):raise RuntimeError('Unexpected FMA')
    report=dict(source=str(source.resolve()),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),compiler=str(compiler),compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),command=command,output=str(output),output_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),fma_in_export=False)
    output.with_suffix('.build.json').write_text(json.dumps(report,indent=2));return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--compiler',required=True);p.add_argument('--out',required=True);a=p.parse_args();print(json.dumps(build(a.compiler,a.out),indent=2))
