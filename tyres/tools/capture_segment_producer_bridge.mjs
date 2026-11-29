import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phase=0,identity=null;
const names=['producer_input','producer_output'];
function save(name,data){const p=`${input.out}/${name}`;if(fs.existsSync(p))throw Error('Existing file');
 fs.writeFileSync(p+'.tmp',data,{flag:'wx'});fs.renameSync(p+'.tmp',p);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let finish,fail;const done=new Promise((resolve,reject)=>{finish=resolve;fail=reject;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.runtime!==input.runtime)throw Error('Armed runtime mismatch');
   console.log('ARMED bounded 504-segment oracle');
  }else if(p.kind==='snapshot'){
   if(phase>=2||p.phase!==names[phase]||p.runtime!==input.runtime||
      !Number.isInteger(p.thread)||typeof p.frame!=='string'||typeof p.stack!=='string'||
      BigInt(p.frame)-BigInt(p.stack)!==0x2b8n)throw Error('Phase/stack identity mismatch');
   const key=JSON.stringify([p.thread,p.frame,p.stack]);if(identity!==null&&identity!==key)throw Error('Invocation changed');
   identity=key;const raw=Buffer.from(data);const ceiling=phase===0?5000:504*48+16;
   if(raw.length!==p.total_bytes||raw.length>ceiling||p.ranges.length>(phase===0?8:2))throw Error('Byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(p.phase+'.bin',raw);save(p.phase+'-ranges.json',JSON.stringify(p,null,2));phase++;
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){
   if(phase!==2||p.runtime!==input.runtime||JSON.stringify([p.thread,p.frame,p.stack])!==identity)throw Error('Incomplete capture');
   save('completion.json',JSON.stringify(p,null,2));finish();
  }else throw Error('Unexpected message');
 }catch(error){fail(error);}});
 timer=setTimeout(()=>fail(Error('Segment producer timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
