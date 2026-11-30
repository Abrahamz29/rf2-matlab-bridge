import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phases=[],callerIdentity=null,terrainIdentity=null;
const expected=['entry','collision','terrain_input','terrain_materials','terrain_output',
 'terrain_grid_output','terrain_height_inputs','terrain_grid_corrected','segment_bvh',
 ...Array.from({length:6},(_,i)=>[`broadphase_query_${i}`,`broadphase_buckets_${i}`]).flat()];
function save(name,data){const path=`${input.out}/${name}`;if(fs.existsSync(path))throw Error('Existing file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const completed=new Promise((ok,bad)=>{resolve=ok;reject=bad;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.runtime!==input.runtime)throw Error('Armed runtime mismatch');
   console.log('ARMED bounded R1 precontact and terrain producer');
  }else if(p.kind==='snapshot'){
   if(p.runtime!==input.runtime||p.phase!==expected[phases.length]||
    !Number.isInteger(p.thread)||
    data===null||data===undefined)throw Error('Snapshot identity/phase');
   if(phases.length<2){
    if(p.address!==input.runtime||typeof p.caller_return!=='string')throw Error('Caller packet metadata');
    const key=JSON.stringify([p.thread,p.caller_return]);
    if(callerIdentity!==null&&callerIdentity!==key)throw Error('Caller invocation changed');callerIdentity=key;
   }else{
    if(!p.frame||!p.terrain||
       p.phase!=='terrain_height_inputs'&&!Array.isArray(p.ranges)||
       JSON.parse(callerIdentity)[0]!==p.thread)throw Error('Terrain packet metadata');
    const key=JSON.stringify([p.thread,p.frame,p.terrain]);
    if(terrainIdentity!==null&&terrainIdentity!==key)throw Error('Terrain invocation changed');terrainIdentity=key;
   }
   const raw=Buffer.from(data),limit=phases.length<2?0x1408:
     p.phase==='terrain_input'?430000:p.phase==='terrain_materials'?1032:
     p.phase==='terrain_height_inputs'?3160:
     p.phase==='terrain_grid_output'||p.phase==='terrain_grid_corrected'?1568:
     p.phase==='segment_bvh'?68000:p.phase.startsWith('broadphase_query_')?27000:
     p.phase.startsWith('broadphase_buckets_')?12200:50000;
   if(raw.length!==p.total_bytes||raw.length>limit||
      phases.length<2&&raw.length!==0x1408)throw Error('Packet byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(p.phase+'.bin',raw);save(p.phase+'-ranges.json',JSON.stringify(p,null,2));phases.push(p.phase);
  }else if(p.kind==='complete'){
   if(phases.join(',')!==expected.join(',')||
    JSON.stringify([p.thread,p.caller_return])!==callerIdentity||p.runtime!==input.runtime||
    p.triangles!==p.consumed||p.broadphase_rows!==6||
    !Number.isInteger(p.triangles)||p.triangles<0||p.triangles>512)throw Error('Incomplete invocation');
   save('completion.json',JSON.stringify(p,null,2));resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected recorder message');
 }catch(e){reject(e);}});
 timer=setTimeout(()=>reject(Error('R1 terrain producer timeout')),input.timeout*1000);
 await script.load();await completed;
}catch(e){console.error(String(e));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
