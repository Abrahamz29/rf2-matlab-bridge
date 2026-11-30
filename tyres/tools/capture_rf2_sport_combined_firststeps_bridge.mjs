import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const phases=['start','counter0_exit','counter0_scheduled','counter3_exit','counter3_scheduled','counter32_exit','counter32_scheduled'];
const counters=[0xffffffff,0,0,3,3,32,32];
const case0Phases=['case0_start','case0_counter0_exit','case0_counter0_scheduled',
 'case0_counter3_exit','case0_counter3_scheduled'];
const case0Counters=[0xffffffff,0,0,3,3];
let session,script,timer,index=0,earlyIndex=0,earlyThread=null,thread=null,state=null,profile=null,schedulerDone=false,finished=false;
let case0Index=0,case0Done=false,case0Thread=null,case0State=null,case0Profile=null;
function save(name,data){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||p.test_id!==5||index!==0||p.await_success!==true||
      p.case0_firststeps!==true||
      JSON.stringify(p.early_test_ids)!==JSON.stringify([0,1,2]))
    throw Error('Arm identity');
   console.log('ARMED bounded Sport structural and case-5 recorder');
  }else if(p.kind==='case0_stage'){
   if(case0Done||case0Index>=case0Phases.length||earlyIndex!==0||index!==0||
      p.phase!==case0Phases[case0Index]||p.counter!==case0Counters[case0Index]||
      p.test_id!==0||p.qsa!==input.qsa||p.controller!==input.controller||
      !Number.isInteger(p.thread))throw Error('Case-0 stage identity/order');
   if(case0Thread===null){case0Thread=p.thread;case0State=p.state_begin;case0Profile=p.profile_begin;}
   if(p.thread!==case0Thread||p.state_begin!==case0State||p.profile_begin!==case0Profile)
    throw Error('Case-0 stage thread/allocation changed');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>2400000||
      !Array.isArray(p.ranges)||p.ranges.length!==3)throw Error('Case-0 stage shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.phase}.bin`,raw);save(`${p.phase}-ranges.json`,JSON.stringify(p,null,2));case0Index++;
  }else if(p.kind==='case0_complete'){
   if(case0Done||case0Index!==case0Phases.length||p.thread!==case0Thread||
      p.qsa!==input.qsa||p.steps_seen!==4||
      JSON.stringify(p.phases)!==JSON.stringify(case0Phases))
    throw Error('Incomplete case-0 first steps');
   case0Done=true;
  }else if(p.kind==='early'){
   if(!case0Done||earlyIndex>2||index!==0||p.test_id!==earlyIndex||p.return_value!==1||
      typeof p.axisymmetric!=='boolean'||p.qsa!==input.qsa||
      p.controller!==input.controller||!Number.isInteger(p.thread)||
      !Number.isInteger(p.step)||p.step<1||p.step>1000000)
    throw Error('Early structural identity/order');
   if(earlyThread===null)earlyThread=p.thread;
   if(earlyIndex===0&&p.thread!==case0Thread)throw Error('Case-0 success thread changed');
   if(p.thread!==earlyThread)throw Error('Early structural thread changed');
   const raw=Buffer.from(data);
   if(raw.length!==2142328||p.total_bytes!==raw.length||
      !Array.isArray(p.ranges)||p.ranges.length!==6)throw Error('Early packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`early-${earlyIndex}.bin`,raw);
   save(`early-${earlyIndex}-ranges.json`,JSON.stringify(p,null,2));earlyIndex++;
  }else if(p.kind==='stage'){
   if(earlyIndex!==3||index>=phases.length||p.phase!==phases[index]||p.counter!==counters[index]||
      p.qsa!==input.qsa||p.controller!==input.controller||p.test_id!==5||
      !Number.isInteger(p.thread))throw Error('Packet phase/identity');
   if(thread===null){thread=p.thread;state=p.state_begin;profile=p.profile_begin;}
   if(p.thread!==thread||p.state_begin!==state||p.profile_begin!==profile)
    throw Error('Packet allocation/thread changed');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>2400000||!Array.isArray(p.ranges)||p.ranges.length!==3)
    throw Error('Packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.phase}.bin`,raw);save(`${p.phase}-ranges.json`,JSON.stringify(p,null,2));index++;
  }else if(p.kind==='scheduler_complete'){
   if(index!==phases.length||p.thread!==thread||p.qsa!==input.qsa||p.steps_seen!==33||
      JSON.stringify(p.phases)!==JSON.stringify(phases))throw Error('Incomplete capture');
   schedulerDone=true;
  }else if(p.kind==='success'){
   if(earlyIndex!==3||!schedulerDone||finished||p.test_id!==5||p.thread!==thread||
      p.qsa!==input.qsa||p.controller!==input.controller||
      p.state_begin!==state||p.profile_begin!==profile||
      p.nodes!==49||p.sections!==122||!Number.isInteger(p.step))
    throw Error('Success identity/ordering');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length!==2125888||
      !Array.isArray(p.ranges)||p.ranges.length!==5)throw Error('Success packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save('success.bin',raw);save('success-ranges.json',JSON.stringify(p,null,2));
   finished=true;resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Sport scheduler timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
