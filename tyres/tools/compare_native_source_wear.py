"""Compare source wear tables with an existing bounded Frida epoch, no attach."""
import argparse,hashlib,json,struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from capture_runtime_force_phase import EpochMemory
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from tyres.reconstruction.runtime_source_wear import source_wear_tables
from tyres.reconstruction.tgm_input import load_tgm

def compare(source,directory):
    model=load_tgm(source);before=json.loads((directory/'before.json').read_text())
    if model.sha256!=before['tgm_sha256']:raise ValueError('Source mismatch')
    if before['source_sha256']!=EXPECTED_SOURCE:raise ValueError('Executable mismatch')
    meta=json.loads((directory/'989870_enter-ranges.json').read_text());data=(directory/'989870_enter.bin').read_bytes()
    if hashlib.sha256(data).hexdigest()!=meta['sha256']:raise ValueError('Raw hash mismatch')
    if meta['phase']!='989870_enter' or meta['runtime']!=before['runtime_contacts']['runtime']:raise ValueError('Phase/runtime mismatch')
    mem=EpochMemory(meta,data);runtime=int(meta['runtime'],16)
    # Proven tTool7dc350 call argument8, not a universal simulator default.
    prepared=source_wear_tables(model,initializer_wear_scale=1.)
    fields=dict(prepared['runtime_fields'])
    fields.update({hex(0xa58+i*8):v for i,v in enumerate(prepared['abrasion_table'])})
    fields.update({hex(0xc68+i*8):v for i,v in enumerate(prepared['wear_grip_table'])})
    rows=[]
    for offset,value in fields.items():
        native=struct.unpack('<d',mem.read(runtime+int(offset,16),8,'wear producer comparison'))[0]
        rows.append(dict(offset=offset,source=value,native=native,error=value-native,exact=struct.pack('<d',value)==struct.pack('<d',native)))
    return dict(source_sha256=model.sha256,raw_sha256=meta['sha256'],prepared=prepared,rows=rows,compared=len(rows),exact=sum(r['exact'] for r in rows),maximum_error=max(abs(r['error']) for r in rows),
        initializer_provenance='tTool7dc350.c905-908; ASM7dce46/7de6c3/7de6e2: argument8=1.0')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('directory',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.exists():p.error('Choose new output')
    r=compare(a.source,a.directory);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8');print({k:r[k] for k in ('compared','exact','maximum_error')})
