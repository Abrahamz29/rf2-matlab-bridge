import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',chunk=>value+=chunk);
 process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const phases=['step_entry','force_entry','feedback_entry','feedback_exit','force_exit'];
let session,script,timer,stage=0,complete=false,setup=false,thread=null,stateBegin=null,profileBegin=null;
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
   if(p.qsa!==input.qsa||p.test_id!==75||stage!==0)
    throw Error('Sport step arm identity');
   console.log('ARMED bounded Sport Patch Case7 recorder');
  }else if(p.kind==='setup'){
   if(setup||stage!==0||p.test_id!==75||p.qsa!==input.qsa||
      p.controller!==input.controller||!Number.isInteger(p.thread)||
      p.total_bytes!==0x2a0)throw Error('Sport Case7 setup identity');
   const raw=Buffer.from(data);
   if(raw.length!==0x2a0)throw Error('Sport Case7 setup size');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save('setup.bin',raw);save('setup.json',JSON.stringify(p,null,2));
   setup=true;
  }else if(p.kind==='stage'){
   if(!setup||complete||p.phase!==phases[stage]||p.test_id!==75||p.step!==0||
      p.qsa!==input.qsa||p.controller!==input.controller||
      !Number.isInteger(p.thread))throw Error('Sport step phase identity/order');
   if(thread===null)thread=p.thread;
   if(stateBegin===null)stateBegin=p.state_begin;
   if(profileBegin===null)profileBegin=p.profile_begin;
   if(p.thread!==thread||p.state_begin!==stateBegin||
      p.profile_begin!==profileBegin)throw Error('Sport step state identity');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>2300000||
      !Array.isArray(p.ranges)||p.ranges.length!==(stage===0?7:6))
    throw Error('Sport step packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.phase}.bin`,raw);
   save(`${p.phase}-ranges.json`,JSON.stringify(p,null,2));
   stage++;
  }else if(p.kind==='complete'){
   if(complete||stage!==5||p.test_id!==75||p.qsa!==input.qsa||
      p.thread!==thread||JSON.stringify(p.phases)!==JSON.stringify(phases))
    throw Error('Sport step incomplete');
   complete=true;resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected Sport step recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Sport Patch Case7 timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
