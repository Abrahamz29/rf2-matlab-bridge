import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',chunk=>value+=chunk);
 process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,finished=false;
function save(name,data){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));
  const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||finished)throw Error('Arm identity');
   console.log('ARMED bounded Sport ID5 success recorder');
  }else if(p.kind==='success'){
   if(finished||p.test_id!==5||p.qsa!==input.qsa||
      p.controller!==input.controller||p.nodes!==49||p.sections!==122||
      !Number.isInteger(p.thread)||!Number.isInteger(p.step))
    throw Error('ID5 success identity');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>2200000||
      !Array.isArray(p.ranges)||p.ranges.length!==5)
    throw Error('ID5 success shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save('success.bin',raw);save('success-ranges.json',JSON.stringify(p,null,2));
   finished=true;resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Sport ID5 success timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
