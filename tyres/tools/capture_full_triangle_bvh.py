"""Bounded opt-in full aab010 tree oracle; never attaches on import."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from capture_rf2_qsa_snapshot import capture,EXPECTED_SOURCE
from capture_late_triangle import decode_epoch
from rf2_full_triangle_bvh_schema import decode_full_tree,compact_observation


SIGNATURES=((0x98f150,'40555356574154415541564157488dac'),
            (0x99117c,'e88f9e11004533c9488b4308482b0348'),
            (0x991181,'4533c9488b4308482b0348c1f80685c0'),
            (0xaab010,'488bc4555356574154'))


def save_json(path,value):
    if path.exists():raise ValueError('Fresh file required')
    temp=path.with_name(path.name+'.tmp')
    with temp.open('x',encoding='utf-8') as handle:
        json.dump(value,handle,indent=2,allow_nan=False);handle.write('\n')
    temp.rename(path)


def validate_directory(directory,runtime):
    directory=Path(directory)
    completion=json.loads((directory/'completion.json').read_text())
    kind=completion.get('result')
    if kind not in ('empty_triangle_list','all_observed_triangles_empty','nonempty_triangle'):
        raise ValueError('Completion result')
    phases=('empty_list',) if kind=='empty_triangle_list' else ('full_tree_input','triangle_output')
    decoded={};raw_hashes={};identity=None
    for phase in phases:
        meta=json.loads((directory/(phase+'-ranges.json')).read_text())
        raw=(directory/(phase+'.bin')).read_bytes()
        if meta.get('runtime')!=runtime or meta.get('phase')!=phase:
            raise ValueError('Runtime/phase mismatch')
        key=tuple(meta.get(k) for k in ('thread','frame','ordinal','primitive'))
        if identity is not None and key!=identity:raise ValueError('Triangle/frame/thread mismatch')
        identity=key
        decoded[phase]=decode_full_tree(meta,raw) if phase=='full_tree_input' else decode_epoch(meta,raw)
        raw_hashes[phase]=meta['sha256']
    empty=completion.get('empty_triangles')
    if type(empty) is not int or not 0<=empty<=512:raise ValueError('Empty triangle count')
    if kind=='nonempty_triangle' and (not decoded['triangle_output']['record_count'] or
       decoded['full_tree_input']['ordinal']!=empty):raise ValueError('Nonempty result inconsistency')
    if kind=='all_observed_triangles_empty' and (decoded['triangle_output']['record_count']!=0 or
       decoded['full_tree_input']['ordinal']!=0 or decoded['full_tree_input']['triangle_count']!=empty):
        raise ValueError('All-empty result inconsistency')
    if kind=='empty_triangle_list' and empty!=0:raise ValueError('Empty-list count inconsistency')
    return dict(result=kind,empty_triangles=empty,
                input=decoded.get('full_tree_input'),
                output=decoded.get('triangle_output',decoded.get('empty_list')),
                raw_sha256=raw_hashes)


def run(pid,tgm,out,*,timeout=45):
    if not 1<=timeout<=60:raise ValueError('Timeout 1..60 required')
    out=Path(out);tgm=Path(tgm)
    if out.exists():raise ValueError('Fresh output directory required')
    before=capture(pid,tgm,runtime_contacts=True);controller=before['realtime_controller']
    if before['source_sha256']!=EXPECTED_SOURCE or hashlib.sha256(tgm.read_bytes()).hexdigest()!=before['tgm_sha256']:
        raise ValueError('EXE/TGM identity gate')
    if (any(before['ui_flags'].values()) or controller['test_mode']>-2 or
        controller['pending_single_step'] or controller['sample_rate']<=0 or
        controller['single_step_dt']!=1./controller['sample_rate']):
        raise ValueError('Idle/controller gate')
    config=dict(runtime=before['runtime_contacts']['runtime'],base=before['loaded_image_base'],
                signatures=[dict(rva=rva,hex=signature) for rva,signature in SIGNATURES],full_tree=True)
    source=Path(__file__).with_suffix('.js').read_text().replace('const cfg=CONFIG','const cfg='+json.dumps(config),1)
    if not Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').is_file():
        raise FileNotFoundError('Existing Frida binding required')
    out.mkdir(parents=True);save_json(out/'before.json',before)
    subprocess.run(['node',str(Path(__file__).with_name('capture_full_triangle_bvh_bridge.mjs'))],
        input=json.dumps(dict(pid=pid,script=source,out=str(out.resolve()),runtime=config['runtime'],timeout=timeout)),
        text=True,check=True)
    decoded=validate_directory(out,config['runtime'])
    if hashlib.sha256(tgm.read_bytes()).hexdigest()!=before['tgm_sha256']:raise ValueError('TGM changed')
    observation=compact_observation(decoded)
    save_json(out/'observation.json',observation)
    save_json(out/'manifest.json',dict(source_sha256=EXPECTED_SOURCE,tgm_sha256=before['tgm_sha256'],
        configuration=config,pid=pid,script_sha256=hashlib.sha256(source.encode()).hexdigest(),
        observation=observation,limitations=['One triangle/invocation only','Prepared tree/segments/map are captured inputs',
        'Interceptor changes timing; no source-only segment or contact-persistence claim']))
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('pid',type=int);parser.add_argument('tgm',type=Path)
    parser.add_argument('--out',required=True,type=Path);parser.add_argument('--timeout',type=int,default=45)
    args=parser.parse_args();print(run(args.pid,args.tgm,args.out,timeout=args.timeout))
