import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const counters=[3,4,5,7,15,16,17,31,32,33,63,64,65];
const phases=counters.flatMap(c=>[`counter${c}_exit`,`counter${c}_scheduled`]);
let session,script,timer,index=0,thread=null,state=null,profile=null,finished=false;
function save(name,data){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 if(JSON.stringify(input.counters)!==JSON.stringify(counters))throw Error('Counter plan changed');
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||p.test_id!==0||p.phases!==phases.length||
      JSON.stringify(p.counters)!==JSON.stringify(counters))throw Error('Arm identity');
   console.log('ARMED Sport structural Case-0 midpoint recorder');
  }else if(p.kind==='case0_midpoint'){
   if(index>=phases.length||p.phase!==phases[index]||
      p.counter!==counters[Math.floor(index/2)]||p.test_id!==0||
      p.qsa!==input.qsa||p.controller!==input.controller||
      !Number.isInteger(p.thread))throw Error('Midpoint phase/identity');
   if(thread===null){thread=p.thread;state=p.state_begin;profile=p.profile_begin;}
   if(p.thread!==thread||p.state_begin!==state||p.profile_begin!==profile)
    throw Error('Midpoint thread/allocation changed');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length!==0x2d0+49*2*122*0xb0||
      !Array.isArray(p.ranges)||p.ranges.length!==3)
    throw Error('Midpoint packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.phase}.bin`,raw);save(`${p.phase}-ranges.json`,JSON.stringify(p,null,2));index++;
  }else if(p.kind==='complete'){
   if(finished||index!==phases.length||p.test_id!==0||p.qsa!==input.qsa||
      p.thread!==thread||p.steps_seen!==66||
      JSON.stringify(p.counters)!==JSON.stringify(counters))
    throw Error('Incomplete midpoint capture');
   finished=true;resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Sport Case-0 midpoint timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
