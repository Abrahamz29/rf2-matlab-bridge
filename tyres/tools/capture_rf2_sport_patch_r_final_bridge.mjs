import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,received=false;
function save(name,data){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||received)throw Error('Arm identity');
   console.log('ARMED bounded final Case-0 PatchR recorder');
  }else if(p.kind==='patch_r_final'){
   if(received||p.qsa!==input.qsa||p.controller!==input.controller||
      p.test_id!==14||p.case_index!==0||!Number.isInteger(p.thread))
    throw Error('Final PatchR identity');
   const raw=Buffer.from(data);
   if(raw.length!==2000||p.total_bytes!==raw.length)throw Error('Final PatchR packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save('patch-r-final.bin',raw);save('patch-r-final.json',JSON.stringify(p,null,2));
   received=true;resolve();
  }else if(p.kind==='failure')throw Error(p.error);else throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Final PatchR timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
