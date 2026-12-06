from pathlib import Path
import subprocess,os
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2];SRC=Path(os.environ.get('RF2_SECTOR_NATIVE',ROOT/'tyres/tools/native'))
gcc=Path(os.environ.get('RF2_SECTOR_CC','C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe'))
source=(SRC/'rf2_qsa_patch_workspace.c').read_text()
line='RF2_PATCH_API int rf2_patch_advance(rf2_patch_workspace *w,int max_steps){'
assert source.count(line)==1
source=source.replace(line,'#include "hook.h"\n'+line)
line='  refreshes+=refresh;'
assert source.count(line)==1
source=source.replace(line,'  project_forces(next_f,p,v,steps,threshold);\n'+line)
line='  if(code)break;\n  ramp=controls[0];'
if line not in source:
    line='  if(code)break;\n  ramp=controls'
assert line in source,source[source.index('code=rf2_qsa_fast_relax'):][:370]
source=source.replace(line,line.replace('  ramp=controls','  if(sp.mode>=3 && sp.last_projected){project_delta(next_p,sp.x0);project_delta(next_v,sp.v0);}\n  ramp=controls'),1)
start=source.index('  code=rf2_qsa_fast_force_impl',source.index('int rf2_patch_advance('))
end=source.index('  if(code)break;',start)
original=source[start:end]
compact=original.replace('cell_count,indices,reference,scales,records,maps,ends','packed.cells,packed.indices,reference,scales,packed.records,maps,packed.ends').replace('w->prepared,w->workers','packed.prepared,w->workers')
assert original!=compact
source=source[:start]+'''  int compact_step=sp.mode==4 && !refresh && sp.ready && !sp.hold && steps%100<92;
  if(compact_step){
   code=prepare_compact(c,records,w->prepared,steps);if(code)break;
   ++packed.calls;packed.cells_done+=packed.cells;
'''+compact+'''  }else{
'''+original+'  }\n'+source[end:]
line='  project_forces(next_f,p,v,steps,threshold);'
source=source.replace(line,line+'\n  if(compact_step && !sp.last_projected){\n'+original+'   if(code)break;\n  }')
f=HERE/'spatial.c'
if f.is_file() and f.read_text()!=source:
    raise SystemExit('Existing lab workspace was generated from a different source tree')
f.write_text(source)
for stem,unit in [('spatial',f),('regular-local',SRC/'rf2_qsa_patch_workspace.c')]:
    subprocess.run([gcc,'-O3','-std=c11','-fno-fast-math','-ffp-contract=off','-fno-tree-vectorize','-msse2','-mno-avx',
                    '-I',SRC,'-shared','-Wl,--export-all-symbols',unit,'-o',HERE/(stem+'.dll')],check=True,
                   env={**os.environ,'PATH':str(gcc.parent)+os.pathsep+os.environ['PATH']})
