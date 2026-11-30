import fs from 'node:fs';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',chunk=>value+=chunk);process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer;
function save(name,value){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing angle trace file');
 fs.writeFileSync(path+'.tmp',JSON.stringify(value,null,2),{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect(message=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||p.target_step!==1)throw Error('Angle arm identity');
   console.log('ARMED bounded native Fy angle recorder');
  }else if(p.kind==='angle_trace'){
   if(p.qsa!==input.qsa||p.controller!==input.controller||p.target_step!==1||
      !Number.isInteger(p.thread)||!Array.isArray(p.events)||p.events.length>1260)throw Error('Angle trace identity/budget');
   save('trace.json',p);resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected angle recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Fy angle recorder timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
