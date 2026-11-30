import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const counters=[998,999,1000];
const phases=counters.flatMap(c=>[`counter${c}_exit`,`counter${c}_scheduled`]);
let session,script,timer,success=null,entry=null,finished=false,index=0;
const forceEvents=[];
function validGetterCalls(calls){return Array.isArray(calls)&&calls.length<=128&&
 calls.every((c,i)=>c.index===i&&(c.test_id===0||c.test_id===1)&&
 Number.isInteger(c.step)&&Number.isInteger(c.thread));}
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
   if(p.qsa!==input.qsa||p.target!=='case1_first_display_getter'||
      JSON.stringify(p.counters)!==JSON.stringify(counters)||
      p.max_pre_step_force_calls!==8)throw Error('Arm identity');
   console.log('ARMED Sport Case-1 first-display recorder');
  }else if(p.kind==='case0_success'){
   if(success||p.qsa!==input.qsa||p.controller!==input.controller||
      p.test_id!==0||!Number.isInteger(p.step)||p.step<999||p.step>99999||
      (p.step+1)%1000!==0||p.scheduler.counter!==p.step+1||
      !Number.isInteger(p.thread)||!Array.isArray(p.ranges)||p.ranges.length!==3||
      !validGetterCalls(p.ui_getter_calls))
     throw Error('Case-0 success/order');
   const raw=Buffer.from(data),expected=0x2d0+49*2*122*0xb0;
   if(raw.length!==expected||p.total_bytes!==expected||
      p.ranges[0].label!=='qsa_header'||p.ranges[1].label!=='scheduler_globals'||
      p.ranges[2].label!=='states')throw Error('Case-0 success packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');success=p;
   save('case0-success.bin',raw);
   save('case0-success.json',JSON.stringify(p,null,2));
  }else if(p.kind==='case1_entry'){
   if(!success||entry||p.qsa!==input.qsa||p.controller!==input.controller||
      p.test_id!==1||p.step!==0xffffffff||p.thread!==success.thread||
      !Array.isArray(p.force_calls)||p.force_calls.length>8||
      !validGetterCalls(p.ui_getter_calls)||
      JSON.stringify(p.ui_getter_calls.slice(0,success.ui_getter_calls.length))!==
       JSON.stringify(success.ui_getter_calls)||
      !Array.isArray(p.ranges)||p.ranges.length!==3)
     throw Error('Case-1 entry/order');
   const raw=Buffer.from(data),expected=0x2d0+49*2*122*0xb0;
   if(raw.length!==expected||p.total_bytes!==expected)throw Error('Entry packet length');
   p.sha256=createHash('sha256').update(raw).digest('hex');entry=p;
   save('case1-entry.bin',raw);save('case1-entry-ranges.json',JSON.stringify(p,null,2));
  }else if(p.kind==='case1_first_display'){
   if(!entry||index>=phases.length||
      `counter${p.counter}_${p.phase}`!==phases[index]||
      p.counter!==counters[Math.floor(index/2)]||p.step!==p.counter||
      p.qsa!==input.qsa||p.controller!==input.controller||p.test_id!==1||
      p.thread!==entry.thread||p.state_begin!==entry.state_begin||
      p.profile_begin!==entry.profile_begin||!Number.isInteger(p.ui_getter_count))
     throw Error('Case-1 first-display phase/identity');
   const raw=Buffer.from(data),expected=0x2d0+49*2*122*0xb0;
   if(raw.length!==expected||p.total_bytes!==expected||
      !Array.isArray(p.ranges)||p.ranges.length!==3)
    throw Error('Case-1 first-display packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   const name=phases[index++];save(`${name}.bin`,raw);
   save(`${name}-ranges.json`,JSON.stringify(p,null,2));
  }else if(p.kind==='case1_force_boundary'){
   if(!entry||finished||forceEvents.length>=16||
      p.event_index!==forceEvents.length||p.qsa!==input.qsa||
      p.controller!==input.controller||p.test_id!==1||
      p.thread!==entry.thread||!Number.isInteger(p.step)||
      p.step<997||p.step>1001||!Number.isInteger(p.refresh)||
      typeof p.return_rva!=='string'||typeof p.in_integration!=='boolean'||
      typeof p.in_getter!=='boolean'||
      (p.in_getter?(!Number.isInteger(p.getter_index)||p.step!==999||
                    p.in_integration||
                    p.getter_index<entry.ui_getter_calls.length):p.getter_index!==null)||
      !Number.isInteger(p.ui_getter_count))
    throw Error('Case-1 boundary force event identity');
   const raw=Buffer.from(data),expected=49*2*3*24*2;
   if(raw.length!==expected||p.total_bytes!==expected||
      forceEvents.length&&p.step<forceEvents.at(-1).step)
    throw Error('Case-1 boundary force event shape/order');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   const stem=`force-${String(forceEvents.length).padStart(3,'0')}`;
   forceEvents.push({step:p.step,sha256:p.sha256,
                     in_getter:p.in_getter,getter_index:p.getter_index});
   save(`${stem}.bin`,raw);save(`${stem}.json`,JSON.stringify(p,null,2));
  }else if(p.kind==='complete'){
   if(finished||!entry||index!==phases.length||p.qsa!==input.qsa||p.test_id!==1||
      p.thread!==entry.thread||p.force_call_count!==entry.force_calls.length||
      p.steps_seen!==1001||p.force_boundary_count!==forceEvents.length||
      p.getter_force_count!==2||
      forceEvents.filter(e=>e.in_getter).length!==2||
      new Set(forceEvents.filter(e=>e.in_getter).map(e=>e.getter_index)).size!==2||
      JSON.stringify(p.counters)!==JSON.stringify(counters))
     throw Error('Incomplete Case-1 first-display capture');
   finished=true;save('completion.json',JSON.stringify(p,null,2));resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Case-1 first-display timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
