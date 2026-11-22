import fs from 'node:fs';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer;const phases=[];
try {
 session=await frida.attach(input.pid);
 script=await session.createScript(input.script);
 let finish,fail;const completed=new Promise((resolve,reject)=>{finish=resolve;fail=reject;});
 script.message.connect((message,data)=>{
  try {
   if(message.type==='error'){fail(Error(JSON.stringify(message)));return;}
   const p=message.payload;
   if(p.kind==='armed'){console.log('ARMED one exact-runtime989870 invocation');}
   else if(p.kind==='snapshot'){
    if(!['989870_enter','989870_leave'].includes(p.phase)||phases.includes(p.phase))throw Error('Unexpected phase');
    const bytes=Buffer.from(data);if(bytes.length!==p.total_bytes||bytes.length>1000000)throw Error('Snapshot budget');
    fs.writeFileSync(`${input.out}/${p.phase}.bin`,bytes,{flag:'wx'});
    fs.writeFileSync(`${input.out}/${p.phase}-ranges.json`,JSON.stringify(p,null,2),{flag:'wx'});phases.push(p.phase);
   } else if(p.kind==='failure')fail(Error(p.error));
   else if(p.kind==='complete')finish();
  }catch(e){fail(e);}
 });
 timer=setTimeout(()=>fail(Error('Matching invocation timeout')),input.timeout*1000);
 await script.load();await completed;
 if(phases.join(',')!=='989870_enter,989870_leave')throw Error('Incomplete ordered pair');
} catch(e){console.error(String(e));process.exitCode=1;}
finally {
 clearTimeout(timer);
 try {if(script)await script.unload();}
 finally {if(session)await session.detach();}
}
