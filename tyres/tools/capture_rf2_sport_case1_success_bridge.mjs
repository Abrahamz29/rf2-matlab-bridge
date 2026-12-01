import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const baseBytes=0x2d0+49*2*122*0xb0,fullBytes=baseBytes+49*0x2d0+0x23b0;
let session,script,timer,index=0;const kinds=['case0_success','case1_entry','case1_success'];
function save(name,data){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
function validCalls(calls){return Array.isArray(calls)&&calls.length<=input.max_getters&&
 calls.every((c,i)=>c.index===i&&(c.test_id===0||c.test_id===1)&&
 Number.isInteger(c.step)&&Number.isInteger(c.thread)&&
 Number.isInteger(c.display_counter)&&Number.isInteger(c.scheduler_counter));}
try{
 if(input.max_getters!==256)throw Error('Getter bound changed');
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||p.target!=='case1_success'||p.max_steps!==48000||
      p.max_getters!==256)throw Error('Arm identity');
   console.log('ARMED Sport Case-1 success recorder');return;}
  if(kinds.includes(p.kind)){
   if(p.kind!==kinds[index]||p.qsa!==input.qsa||p.controller!==input.controller||
      !Number.isInteger(p.thread)||!Number.isInteger(p.display_counter)||
      !validCalls(p.ui_getter_calls)||p.ui_getter_count!==p.ui_getter_calls.length||
      !Array.isArray(p.ranges)||p.ranges.length!==(index===2?5:3))
     throw Error('Packet phase/identity/shape');
   const expected=index===2?fullBytes:baseBytes,raw=Buffer.from(data);
   if(raw.length!==expected||p.total_bytes!==expected||
      p.ranges[0].label!=='qsa_header'||p.ranges[1].label!=='scheduler_globals'||
      p.ranges[2].label!=='states'||
      (index===2&&(p.ranges[3].label!=='profile'||p.ranges[4].label!=='controller')))
     throw Error('Packet size/ranges');
   if(index===0&&(p.test_id!==0||p.step!==19999||p.display_counter!==20||
       p.scheduler.counter!==20000))throw Error('Case-0 branch');
   if(index===1&&(p.test_id!==1||p.step!==0xffffffff||p.display_counter!==22||
       p.scheduler.counter!==20000))throw Error('Case-1 entry branch');
   if(index===2&&(p.test_id!==1||p.step!==47999||p.scheduler.counter!==68000))
     throw Error('Case-1 success branch');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.kind}.bin`,raw);save(`${p.kind}.json`,JSON.stringify(p,null,2));index++;return;}
  if(p.kind==='complete'){
   if(index!==3||p.steps_seen!==48000||p.case0_steps!==20000||
      p.case1_entry_display!==22||p.getter_count>256)
    throw Error('Incomplete Case-1 success capture');
   save('completion.json',JSON.stringify(p,null,2));resolve();return;}
  if(p.kind==='failure')throw Error(p.error);
  throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Case-1 success timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
