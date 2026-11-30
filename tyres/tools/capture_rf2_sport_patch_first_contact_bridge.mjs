import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',chunk=>value+=chunk);
 process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const phases=['force_entry','post_bulk','force_exit','step_exit'];
let session,script,timer,phaseIndex=0,complete=false,thread=null,step=null;
let stateBegin=null,profileBegin=null,contact=null;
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
   if(p.qsa!==input.qsa||p.test_id!==5||p.max_steps!==input.max_steps||
      phaseIndex!==0)throw Error('First-contact arm identity');
   console.log('ARMED bounded Sport first-contact recorder');
  }else if(p.kind==='stage'){
   if(complete||p.phase!==phases[phaseIndex]||p.test_id!==5||
      p.qsa!==input.qsa||p.controller!==input.controller||
      !Number.isInteger(p.thread)||!Number.isInteger(p.step)||
      p.step<0||p.step>=input.max_steps)
    throw Error('First-contact phase identity/order');
   if(thread===null){thread=p.thread;step=p.step;
    stateBegin=p.state_begin;profileBegin=p.profile_begin;contact=p.contact;}
   if(p.thread!==thread||p.step!==step||p.state_begin!==stateBegin||
      p.profile_begin!==profileBegin||
      JSON.stringify(p.contact)!==JSON.stringify(contact))
    throw Error('First-contact step/state/contact identity');
   if(!contact||!Number.isInteger(contact.positive)||contact.positive<1||
      contact.positive>11956||!Number.isFinite(contact.maximum)||contact.maximum<=0)
    throw Error('First-contact trigger');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>2300000||
      !Array.isArray(p.ranges)||p.ranges.length!==(phaseIndex===0?7:6))
    throw Error('First-contact packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.phase}.bin`,raw);
   save(`${p.phase}-ranges.json`,JSON.stringify(p,null,2));
   phaseIndex++;
  }else if(p.kind==='complete'){
   if(complete||phaseIndex!==4||p.test_id!==5||p.qsa!==input.qsa||
      p.thread!==thread||p.step!==step||p.scanned_steps!==step+1||
      JSON.stringify(p.phases)!==JSON.stringify(phases))
    throw Error('First-contact series incomplete');
   complete=true;resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected first-contact recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Sport first-contact timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
