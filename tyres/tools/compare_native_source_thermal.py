"""Source-only thermal material producers versus bounded native raw epoch."""
import argparse,hashlib,json,struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from capture_runtime_force_phase import EpochMemory
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from tyres.reconstruction.runtime_source_thermal import source_thermal_materials
from tyres.reconstruction.tgm_input import load_tgm


def compare(source,directory):
    before=json.loads((directory/'before.json').read_text());model=load_tgm(source)
    if model.sha256!=before['tgm_sha256']:raise ValueError('Source identity mismatch')
    if before['source_sha256']!=EXPECTED_SOURCE:raise ValueError('Executable identity mismatch')
    raw=directory/'989870_enter.bin';meta=directory/'989870_enter-ranges.json'
    metadata=json.loads(meta.read_text());data=raw.read_bytes()
    if metadata['phase']!='989870_enter' or metadata['runtime']!=before['runtime_contacts']['runtime']:
        raise ValueError('Runtime/phase identity mismatch')
    if hashlib.sha256(data).hexdigest()!=metadata['sha256']:raise ValueError('Native raw hash mismatch')
    memory=EpochMemory(metadata,data);runtime=int(metadata['runtime'],16)
    pointer=struct.unpack('<Q',memory.read(runtime+0x1248,8,'material pointer'))[0]
    result=source_thermal_materials(model);rows=[]
    for row in result['materials']:
        m=row['index'];fields={}
        for group in ('prepared_inputs','fields'):
            for offset,value in row[group].items():
                native=struct.unpack('<d',memory.read(pointer+m*0x1cf8+int(offset,16),8,'source thermal comparison'))[0]
                fields[offset]=dict(group=group,reconstructed=value,native=native,error=value-native,exact=struct.pack('<d',value)==struct.pack('<d',native))
        rows.append(dict(index=m,fields=fields,trace=row))
    runtime_comparisons={}
    for offset,value in result['runtime_fields'].items():
        native=struct.unpack('<d',memory.read(runtime+int(offset,16),8,'source runtime thermal comparison'))[0]
        runtime_comparisons[offset]=dict(reconstructed=value,native=native,error=value-native,exact=struct.pack('<d',value)==struct.pack('<d',native))
    return dict(runtime_comparisons=runtime_comparisons,source_sha256=model.sha256,executable_sha256=before['source_sha256'],raw_sha256=hashlib.sha256(data).hexdigest(),
        rows=rows,compared=sum(len(r['fields']) for r in rows)+len(runtime_comparisons),exact=sum(v['exact'] for r in rows for v in r['fields'].values())+sum(v['exact'] for v in runtime_comparisons.values()),
        maximum_error=max([abs(v['error']) for r in rows for v in r['fields'].values()]+[abs(v['error']) for v in runtime_comparisons.values()]),limitations=result['limitations'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('directory',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    if a.out.exists():p.error('Choose a new output path')
    r=compare(a.source,a.directory);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:r[k] for k in ('compared','exact','maximum_error')}))
