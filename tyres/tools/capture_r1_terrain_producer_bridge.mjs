import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phases=[],identity=null;
function save(name,data){const path=`${input.out}/${name}`;if(fs.existsSync(path))throw Error('Existing file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const completed=new Promise((ok,bad)=>{resolve=ok;reject=bad;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.runtime!==input.runtime)throw Error('Armed runtime mismatch');
   console.log('ARMED bounded R1 terrain producer');
  }else if(p.kind==='snapshot'){
   if(p.runtime!==input.runtime||p.phase!==['terrain_input','terrain_output'][phases.length]||
    !Number.isInteger(p.thread)||!p.frame||!p.terrain||!Array.isArray(p.ranges)||
    data===null||data===undefined)throw Error('Snapshot identity/phase');
   const key=JSON.stringify([p.thread,p.frame,p.terrain]);
   if(identity!==null&&identity!==key)throw Error('Cross-invocation packet');identity=key;
   const raw=Buffer.from(data),limit=p.phase==='terrain_input'?430000:50000;
   if(raw.length!==p.total_bytes||raw.length>limit)throw Error('Packet byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(p.phase+'.bin',raw);save(p.phase+'-ranges.json',JSON.stringify(p,null,2));phases.push(p.phase);
  }else if(p.kind==='complete'){
   if(phases.join(',')!=='terrain_input,terrain_output'||p.triangles!==p.consumed||
    !Number.isInteger(p.triangles)||p.triangles<0||p.triangles>512)throw Error('Incomplete invocation');
   save('completion.json',JSON.stringify(p,null,2));resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected recorder message');
 }catch(e){reject(e);}});
 timer=setTimeout(()=>reject(Error('R1 terrain producer timeout')),input.timeout*1000);
 await script.load();await completed;
}catch(e){console.error(String(e));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
