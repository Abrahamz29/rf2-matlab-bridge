"""Arm one R1 run with exactly 16 steps and bounded force scratch reads.

Run against idle non-R1 tTool. Only after all four observers print ARMED may
the operator load pTool/r1.tgm, set the contact deflection, and run physics.
All target observations are bounded read-only copies; no target calls/writes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from capture_initial_segment_bvh import R1_SHA
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE, capture
from capture_r1_broadphase_chain import (ROW_SIGNATURES, prefix_signatures,
                                         validate_directory as validate_terrain,
                                         verify_static)
from capture_r1_contact_thermal_trajectory import (FRIDA, validate_directory as
                                                   validate_thermal)
from capture_late_triangle import (SIGNATURES as LATE_SIGNATURES,
                                   decode_epoch as decode_late)
from capture_runtime_force_phase import decode_epoch
from rf2_triangle_admission_schema import decode_admission, validate_pair


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def source(name: str, config: dict, extension: str = '') -> str:
    folder = Path(__file__).parent
    body = (folder / name).read_text(encoding='utf-8')
    if body.count('const cfg=CONFIG') != 1:
        raise ValueError(f'{name} configuration slot changed')
    body = body.replace('const cfg=CONFIG', 'const cfg=' + json.dumps(config), 1)
    if extension:
        armed = "send({kind:'armed',runtime:runtime.toString()});"
        if body.count(armed) != 1:
            raise ValueError('Late armed slot changed')
        body = body.replace(armed, '', 1) + '\n' + extension + '\n' + armed
    return body


def all_late_source(config: dict) -> str:
    extension = (Path(__file__).with_name('capture_triangle_admission.js')
                 .read_text(encoding='utf-8'))
    body = source('capture_late_triangle.js', config, extension)
    old = "let owner=null,frame=null,pending=null,firstEmpty=null,finished=false,emptyCount=0;"
    new = "let owner=null,frame=null,pending=null,finished=false,emptyCount=0,allPairs=[];"
    if body.count(old) != 1:
        raise ValueError('Late state slot changed')
    body = body.replace(old, new, 1)
    old = "function finish(pair,result){for(const p of pair)send(p.metadata,p.raw);finished=true;send({kind:'complete',result,empty_triangles:emptyCount});stop();}"
    new = "function finish(pair,result){allPairs.push({pair,result});}"
    if body.count(old) != 1:
        raise ValueError('Late finish slot changed')
    body = body.replace(old, new, 1)
    old = """  if(firstEmpty){finish(firstEmpty,'all_observed_triangles_empty');return;}
  const a=runtime.add(0xda0).readPointer(),b=runtime.add(0xda8).readPointer();if(!a.equals(b))throw Error('Nonempty triangle list without matching producer hook');
  const p=packet('empty_list',[[runtime.add(0xda0),16,'empty triangle begin/end']],{});finish([p],'empty_triangle_list');"""
    new = """  const a=runtime.add(0xda0).readPointer(),b=runtime.add(0xda8).readPointer();
  if(b.compare(a)<0||b.sub(a).compare(ptr(512*8))>0||b.sub(a).toUInt32()%8)
   throw Error('Triangle list bound at collision exit');
  const count=b.sub(a).toUInt32()/8;
  if(allPairs.length!==count)throw Error('Missing ordered triangle producer/admission');
  if(!count){const p=packet('empty_list',[[runtime.add(0xda0),16,'empty triangle begin/end']],{});
   send(p.metadata,p.raw);}
  for(let i=0;i<allPairs.length;i++){
   const entry=allPairs[i];if(entry.pair[0].metadata.ordinal!==i)throw Error('Triangle ordinal gap');
   for(const p of entry.pair)send(p.metadata,p.raw);
  }
  finished=true;send({kind:'complete',runtime:runtime.toString(),result:'all_triangle_calls',
   triangle_count:count,empty_triangles:emptyCount,nonempty_triangles:count-emptyCount,
   thread:owner,frame:frame?frame.toString():null});stop();"""
    if body.count(old) != 1:
        raise ValueError('Late collision leave slot changed')
    body = body.replace(old, new, 1)
    old = "emptyCount++;if(firstEmpty===null)firstEmpty=pair;"
    if body.count(old) != 2:
        raise ValueError('Late empty pair slots changed')
    body = body.replace(old, "emptyCount++;finish(pair,'empty_triangle');")
    old = "ordinal!==emptyCount"
    if body.count(old) != 1:
        raise ValueError('Late ordinal gate changed')
    body = body.replace(old, "ordinal!==allPairs.length", 1)
    old = "pending={info,input:packet('triangle_input',entries,info),listBegin:begin,listEnd:end};"
    new = """const segmentBase=runtime.add(0xdf8).readPointer();
  if(segmentBase.isNull()||runtime.add(0x700).readU32()!==504)
   throw Error('Late segment allocation');
  entries.push([segmentBase,504*48,'all updated segments']);
  pending={info,input:packet('triangle_input',entries,info),listBegin:begin,listEnd:end};"""
    if body.count(old) != 1:
        raise ValueError('Late input packet slot changed')
    body = body.replace(old, new, 1)
    return body


def build_script(before: dict, target_tgm: Path) -> str:
    base = before['loaded_image_base']
    runtime = hex(int(before['controller'], 16) + 0x1f8)
    signatures = [dict(rva=rva, hex=code) for rva, code in
                  prefix_signatures() + ROW_SIGNATURES]
    late = [dict(rva=rva, hex=code) for rva, code in LATE_SIGNATURES]
    late.append(dict(rva=0x99127d, hex='41ffc6488b87a80d0000482b87a00d0000'))
    # Live image is unpacked; these prefixes come from the retained unpacked
    # analysis PE f6914159..., not the packed shipping file's section bytes.
    motion_signatures = [
        dict(rva=0x988a30, hex='4d85c00f848d0a0000488bc4'),
        dict(rva=0x989870, hex='4488442418f20f114c241048894c2408'),
        dict(rva=0x989897, hex='f20f1081a00e0000f20f1091c00e0000'),
        dict(rva=0x98cbd1, hex='44396c85c80f858c0100006644396f60'),
        dict(rva=0x98d4e3, hex='440f289424d0180000440f28b4249018'),
        dict(rva=0x9acd39, hex='80bfd2130000000f84420300'),
        dict(rva=0x9ad088, hex='4c8d9c24d0000000498b5b30'),
    ]
    configs = {
        'thermal': dict(base=base, runtime=runtime,
                        target_filename='pTool\\' + target_tgm.name),
        'terrain': dict(base=base, runtime=runtime, signatures=[]),
        'late': dict(base=base, runtime=runtime, signatures=[],
                     accepted_leaves=False, admission=True),
        'force': dict(runtime=runtime, entry=hex(int(base, 16) + 0x989870)),
        'motion': dict(base=base, runtime=runtime,
                       target_filename='pTool\\' + target_tgm.name),
    }
    parts = []
    for stream, name in (('thermal', 'capture_r1_contact_thermal_trajectory.js'),
                         ('terrain', 'capture_r1_broadphase_chain.js'),
                         ('late', 'capture_late_triangle.js'),
                         ('force', 'capture_runtime_force_phase.js'),
                         ('motion', 'capture_r1_linked_16_motion.js')):
        body = all_late_source(configs[stream]) if stream == 'late' else source(name, configs[stream])
        if stream == 'thermal':
            old = "if(stack!==null)throw Error('Nested tracked phase');"
            new = ("if(stack!==null)throw Error('Nested tracked phase current='+stack+"
                   "' incoming='+mode+':'+phase+' return='+this.returnAddress.toString()+"
                   "' thread='+this.threadId+' rbp='+this.context.rbp.toString());")
            if body.count(old) != 1:
                raise ValueError('Thermal phase diagnostic slot changed')
            body = body.replace(old, new, 1)
        if stream == 'force':
            old = "function snapshot(phase) {"
            if body.count(old) != 1:
                raise ValueError('Force snapshot signature changed')
            body = body.replace(old, 'function snapshot(phase, thread) {', 1)
            body = body.replace("phase:phase,invocation:1,runtime:r.toString(),ranges:ranges,total_bytes:budget",
                                "phase:phase,invocation:1,runtime:r.toString(),thread,ranges:ranges,total_bytes:budget", 1)
            for phase in ('989870_enter', '989870_leave'):
                before_call = f"snapshot('{phase}');"
                if body.count(before_call) != 1:
                    raise ValueError('Force phase call changed')
                body = body.replace(before_call, f"snapshot('{phase}',this.threadId);", 1)
        parts.append(f"(function(send,Interceptor){{\n{body}\n}})(function(p,data){{send({{...p,stream:'{stream}'}},data);}},__linkedInterceptor);")
    # Interceptor.attach patches the entry instruction. The independent
    # observers previously checked overlapping signatures *after* an earlier
    # observer had installed its hook, causing a false mismatch. Verify every
    # original instruction before installing any of the four observer sets.
    signature_prelude = """(function(){
 const image=ptr(%s),signatures=%s;
 for(const s of signatures){
  const raw=new Uint8Array(image.add(s.rva).readByteArray(s.hex.length/2));
  const actual=Array.from(raw,b=>b.toString(16).padStart(2,'0')).join('');
  if(actual!==s.hex)throw Error('Pre-hook code signature mismatch at RVA 0x'+s.rva.toString(16));
 }
})();""" % (json.dumps(base), json.dumps(signatures + late + motion_signatures))
    # Frida may dispatch overlapping attachments at the same native entry as
    # reentrant callbacks. The original scripts were written for exclusive
    # use; give each its own onEnter/onLeave state while installing one native
    # hook for a shared address. All source hook guards still execute.
    dispatcher = """const __linkedHooks=new Map();
const __nativeAttach=Interceptor.attach.bind(Interceptor);
const __linkedInterceptor={attach(address,callbacks){
 const key=address.toString();let group=__linkedHooks.get(key);
 if(!group){
  group={listeners:[]};__linkedHooks.set(key,group);
  group.handle=__nativeAttach(address,{
   onEnter(args){
    const entered=[];this.__linkedEntered=entered;
    for(const listener of group.listeners){
     if(!listener.active)continue;
     const context={threadId:this.threadId,returnAddress:this.returnAddress,
      context:this.context};
     entered.push({listener,context});
     if(listener.callbacks.onEnter)listener.callbacks.onEnter.call(context,args);
    }
   },
   onLeave(value){
    for(const item of this.__linkedEntered||[]){
     if(item.listener.active&&item.listener.callbacks.onLeave)
      item.listener.callbacks.onLeave.call(item.context,value);
    }
   }
  });
 }
 const listener={callbacks,active:true};group.listeners.push(listener);
 return {detach(){listener.active=false;}};
}};"""
    return signature_prelude + '\n' + dispatcher + '\n' + '\n'.join(parts)


def validate_all_late(folder: Path, runtime: str) -> dict:
    done = json.loads((folder / 'completion.json').read_text(encoding='utf-8'))
    count = done.get('triangle_count')
    if done.get('result') != 'all_triangle_calls' or type(count) is not int or not 0 <= count <= 512:
        raise ValueError('All-triangle completion bound')
    if not count:
        meta = json.loads((folder / 'empty_list-ranges.json').read_text())
        raw = (folder / 'empty_list.bin').read_bytes()
        if meta['runtime'] != runtime or decode_late(meta, raw)['triangle_count'] != 0:
            raise ValueError('Empty triangle list')
        return dict(triangle_count=0, candidates=0, admissions=0)
    observed = []
    segment_hashes = set()
    for ordinal in range(count):
        sub = folder / f'{ordinal:03d}'
        payload = []
        for phase in ('triangle_input', 'triangle_output', 'admission_pre', 'admission_post'):
            meta = json.loads((sub / f'{phase}-ranges.json').read_text())
            raw = (sub / f'{phase}.bin').read_bytes()
            if (meta['runtime'] != runtime or meta['phase'] != phase or
                    meta['ordinal'] != ordinal or meta['sha256'] != sha(raw)):
                raise ValueError('Late triangle ordinal/phase/hash')
            payload.append((meta, raw))
        first, second = [decode_late(*item) for item in payload[:2]]
        if first['triangle_count'] != count or first['ordinal'] != ordinal:
            raise ValueError('Triangle list changed in collision')
        segment_ranges = [row for row in payload[0][0]['ranges']
                          if row['label'] == 'all updated segments']
        if len(segment_ranges) != 1 or segment_ranges[0]['size'] != 504 * 48:
            raise ValueError('Missing complete updated segment vector')
        segment_row = segment_ranges[0]
        segment_hashes.add(sha(payload[0][1][segment_row['offset']:
                                             segment_row['offset'] + segment_row['size']]))
        admissions = [decode_admission(meta, raw, second['candidates'])
                      for meta, raw in payload[2:]]
        admitted = validate_pair(*admissions)
        observed.append(dict(ordinal=ordinal, primitive=payload[0][0]['primitive'],
                             candidate_count=second['record_count'],
                             candidate_pool_indices=[x['pool_index'] for x in second['candidates']],
                             newly_active=admitted['new_active_pool_indices'],
                             hashes={meta['phase']: meta['sha256'] for meta, _ in payload}))
    if sum(not row['candidate_count'] for row in observed) != done['empty_triangles']:
        raise ValueError('Empty/nonempty triangle count')
    if len(segment_hashes) != 1:
        raise ValueError('Updated segments changed across triangle calls')
    return dict(triangle_count=count, candidates=sum(x['candidate_count'] for x in observed),
                admissions=sum(len(x['newly_active']) for x in observed),
                updated_segments_sha256=segment_hashes.pop(),
                triangles=observed)


def run(pid: int, loaded_tgm: Path, target_tgm: Path, out: Path,
        *, timeout: int = 300) -> Path:
    if type(pid) is not int or pid <= 0 or not 30 <= timeout <= 600:
        raise ValueError('Positive PID and timeout 30..600 seconds required')
    loaded_tgm, target_tgm, out = map(Path, (loaded_tgm, target_tgm, out))
    if out.exists() or sha(target_tgm.read_bytes()) != R1_SHA or \
            target_tgm.parent.name.lower() != 'ptool':
        raise ValueError('Fresh output and pinned pTool R1 target required')
    before = capture(pid, loaded_tgm)
    controller = before['realtime_controller']
    if (before['source_sha256'] != EXPECTED_SOURCE or
            before['tgm_sha256'] != sha(loaded_tgm.read_bytes()) or
            before['tgm_sha256'] == R1_SHA or before['nodes'] not in (31, 49, 69) or
            any(before['ui_flags'].values()) or controller['pending_single_step'] or
            not before['automatic_scheduler']['adaptive_history_stable']):
        raise ValueError('Pinned executable/non-R1/idle preflight failed')
    if not FRIDA.is_file():
        raise FileNotFoundError('Installed Frida binding missing')
    verify_static()
    script = build_script(before, target_tgm)
    out.mkdir(parents=True)
    (out / 'before.json').write_text(json.dumps({**before,
        'target_tgm': str(target_tgm.resolve()), 'target_tgm_sha256': R1_SHA},
        indent=2, allow_nan=False), encoding='utf-8')
    request = dict(pid=pid, script=script, out=str(out.resolve()), timeout=timeout,
                   frida=str(FRIDA), runtime=hex(int(before['controller'], 16) + 0x1f8))
    subprocess.run(['node', str(Path(__file__).with_name(
        'capture_r1_linked_16_bridge.mjs'))],
        input=json.dumps(request), text=True, check=True)
    (out / 'thermal' / 'before.json').write_bytes((out / 'before.json').read_bytes())
    thermal_before = {**before, 'target_tgm': str(target_tgm.resolve())}
    thermal = validate_thermal(out / 'thermal', thermal_before, R1_SHA)
    terrain = validate_terrain(out / 'terrain', runtime=request['runtime'],
                               base=before['loaded_image_base'])
    late = validate_all_late(out / 'late', request['runtime'])
    if late['triangle_count']:
        tree_meta = json.loads((out / 'terrain' / 'segment_bvh-ranges.json').read_text())
        first_late = json.loads((out / 'late' / '000' /
                                 'triangle_input-ranges.json').read_text())
        segment_row = next(x for x in first_late['ranges']
                           if x['label'] == 'all updated segments')
        if segment_row['address'] != tree_meta['segments']:
            raise ValueError('Late segment vector differs from row BVH segment vector')
    epochs = []
    for phase in ('989870_enter', '989870_leave'):
        meta = json.loads((out / 'force' / f'{phase}-ranges.json').read_text())
        raw = (out / 'force' / f'{phase}.bin').read_bytes()
        if meta['sha256'] != sha(raw) or meta['runtime'] != request['runtime']:
            raise ValueError('Force epoch identity/hash')
        epochs.append(decode_epoch(meta, raw,
                                   extra_pool_indices=epochs[0]['active_pool_indices']
                                   if epochs else ()))
    leave_records = {x['pool_index']: x for x in epochs[1]['all_pool_records']}
    epochs[1]['runtime_contacts']['contacts'] = [leave_records[p]
        for p in epochs[0]['active_pool_indices']]
    thermal_metas = [json.loads(p.read_text(encoding='utf-8')) for p in
                     sorted((out / 'thermal').glob('[0-9][0-9][0-9].json'))]
    collision_leave = [m for m in thermal_metas if m['phase'] == 'runtime_collision'
                       and m['edge'] == 'leave' and m['step'] == 1]
    contact_enter = [m for m in thermal_metas if m['phase'] == 'runtime_contacts'
                     and m['edge'] == 'enter' and m['step'] == 1]
    if (len(collision_leave) != 1 or len(contact_enter) != 1 or
            collision_leave[0]['active_contacts'] != contact_enter[0]['active_contacts'] or
            len(epochs[0]['active_pool_indices']) != contact_enter[0]['active_contacts'] or
            len(epochs[0]['active_pool_indices']) == 0):
        raise ValueError('First collision/contact/force active-state link')
    threads = {json.loads((out / name / file).read_text())['thread']
               for name, file in (('thermal', 'start.json'), ('terrain', 'entry-ranges.json'),
                                  ('late/000', 'triangle_input-ranges.json'),
                                  ('force', '989870_enter-ranges.json'))
               if (out / name / file).exists()}
    if len(threads) != 1 or sha(target_tgm.read_bytes()) != R1_SHA:
        raise ValueError('Linked owner thread or TGM changed')
    motion_done = json.loads((out / 'motion' / 'completion.json').read_text())
    if (motion_done['runtime'] != request['runtime'] or
            motion_done['thread'] not in threads or
            motion_done['result'] != 'fixed_16_steps' or
            motion_done['runtime_steps'] != 16 or
            motion_done['packets'] != 16 * 12):
        raise ValueError('Motion/wear completion identity and bound')
    motion_hashes = {}
    for step in range(1, motion_done['runtime_steps'] + 1):
        sub = out / 'motion' / f'{step:02d}'
        for phase in ('runtime_enter','collision_enter','collision_leave',
                      'force_enter','force_leave','gas_enter','gas_leave',
                      'coupling_enter','coupling_leave','frame_enter',
                      'frame_leave','runtime_leave'):
            meta = json.loads((sub / f'{phase}-ranges.json').read_text())
            raw = (sub / f'{phase}.bin').read_bytes()
            if (meta['step'] != step or meta['runtime'] != request['runtime'] or
                    meta['thread'] != motion_done['thread'] or
                    meta['sha256'] != sha(raw)):
                raise ValueError('Motion phase identity/hash')
            if phase in ('force_enter', 'force_leave'):
                if phase == 'force_enter':
                    scratch = [r for r in meta['ranges'] if r['label'] == 'scratch_j1_entry']
                    if len(scratch) != 1 or scratch[0]['size'] != 4 or \
                            meta.get('scratch_prolog_rva') != '0x989897':
                        raise ValueError('Bounded post-prolog scratch slot missing')
                else:
                    if not isinstance(meta.get('scratch_j1_leave_value'), int) or \
                            not isinstance(meta.get('scratch_j1_leave_slot'), str):
                        raise ValueError('Pre-epilog scratch value missing')
                    reads = meta.get('scratch_reads')
                    if not isinstance(reads, list) or len(reads) > 512 or any(
                            row.get('step') != step or
                            not 0 <= row.get('pool_index', -1) < 504 or
                            row.get('j') not in (0, 1) or
                            row.get('rax') not in (0, 1) or
                            not isinstance(row.get('value'), int)
                            for row in reads):
                        raise ValueError('Removal scratch read metadata bound')
            motion_hashes[f'{step:02d}/{phase}'] = meta['sha256']
    first_force = json.loads((out / 'motion' / '01' /
                             'force_enter-ranges.json').read_text())
    if {r['label'] for r in first_force['ranges']} < {
            'terrain_material_0', 'terrain_material_1', 'default_rgba'}:
        raise ValueError('Pre-force material/colour descriptors missing')
    if motion_done['wear_step'] is not None and not (
            1 <= motion_done['wear_step'] <= 16):
        raise ValueError('Positive wear step bound')
    result = dict(status='captured', pid=pid, runtime=request['runtime'],
                  thread=threads.pop(), source_sha256=EXPECTED_SOURCE,
                  target_tgm_sha256=R1_SHA, script_sha256=sha(script.encode()),
                  thermal=thermal, terrain=terrain, late=late,
                  force_active_counts=[len(x['active_pool_indices']) for x in epochs],
                  first_collision_active=collision_leave[0]['active_contacts'],
                  motion=motion_done, motion_raw_sha256=motion_hashes,
                  late_admission_coverage=late['admissions'] /
                    collision_leave[0]['active_contacts'],
                  limitation='One native call chain; independent source replay remains to be evaluated')
    (out / 'manifest.json').write_text(json.dumps(result, indent=2,
                                                  allow_nan=False), encoding='utf-8')
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int)
    parser.add_argument('loaded_tgm', type=Path)
    parser.add_argument('target_tgm', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--timeout', type=int, default=300)
    args = parser.parse_args()
    print(run(args.pid, args.loaded_tgm, args.target_tgm,
              args.out, timeout=args.timeout))
