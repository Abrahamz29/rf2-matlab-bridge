import fs from 'node:fs';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const expected=['impulse_enter','impulse_leave','drift_enter','drift_leave'];
let session,script,timer;const phases=[];let dt=false;
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let finish,fail;const completed=new Promise((resolve,reject)=>{finish=resolve;fail=reject;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed')console.log('ARMED exact-body impulse/drift observation');
  else if(p.kind==='snapshot'){
   if(p.phase!==expected[phases.length])throw Error('Unexpected phase order');
   const bytes=Buffer.from(data);if(bytes.length!==p.total_bytes||bytes.length>1024)throw Error('Snapshot budget');
   fs.writeFileSync(`${input.out}/${p.phase}.bin`,bytes,{flag:'wx'});
   fs.writeFileSync(`${input.out}/${p.phase}-ranges.json`,JSON.stringify(p,null,2),{flag:'wx'});phases.push(p.phase);
  }else if(p.kind==='dt'){if(dt)throw Error('Duplicate dt');dt=true;fs.writeFileSync(`${input.out}/dt.json`,JSON.stringify(p,null,2),{flag:'wx'});}
  else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete')finish();
 }catch(e){fail(e);}});
 timer=setTimeout(()=>fail(Error('Matching integration timeout')),input.timeout*1000);
 await script.load();await completed;
 if(!dt||phases.join(',')!==expected.join(','))throw Error('Incomplete capture');
}catch(e){console.error(String(e));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
