import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const baseBytes=0x2d0+49*2*122*0xb0,fullBytes=baseBytes+49*0x2d0+0x23b0;
const case2Bytes=fullBytes+3*48*0xbf8;
const case3Bytes=case2Bytes+0x138;
let session,script,timer,index=0,firstThread=null,lastPacket=null,
 firststepDone=false,case2Done=false,matrixDone=false,
 case3FirstDone=false,case3Done=false,matrix3Done=false;
const kinds=['case0_success','case1_entry','case1_success',
 'case2_setup_exit','case2_first_step_enter','case2_first_step_exit',
 'case2_first_step_scheduled','case2_first_display_exit',
 'case2_first_display_scheduled','case2_success',
 'case3_setup_exit','case3_first_step_enter','case3_first_step_exit',
 'case3_first_step_scheduled','case3_first_display_exit',
 'case3_first_display_scheduled','case3_success','case4_setup_exit'];
function save(name,data){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
function validCalls(calls){return Array.isArray(calls)&&calls.length<=input.max_getters&&
 calls.every((c,i)=>c.index===i&&c.test_id>=0&&c.test_id<=4&&
 Number.isInteger(c.step)&&Number.isInteger(c.thread)&&
 Number.isInteger(c.display_counter)&&Number.isInteger(c.scheduler_counter));}
try{
 if(input.max_getters!==800)throw Error('Getter bound changed');
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  lastPacket={kind:p?.kind,test_id:p?.test_id,step:p?.step,
   scheduler_counter:p?.scheduler?.counter,display_counter:p?.display_counter,
   getter_count:p?.ui_getter_count,thread:p?.thread,qsa:p?.qsa,
   controller:p?.controller,total_bytes:p?.total_bytes,
   range_labels:p?.ranges?.map(r=>r.label)};
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||p.target!=='case3_boundary_success'||
      p.max_case1_steps!==48000||p.max_case2_steps!==60000||
      p.max_case3_steps!==30000||
      p.max_getters!==800)throw Error('Arm identity');
   console.log('ARMED Sport Case-3 boundary/success recorder');return;}
  if(p.kind==='case2_matrix'){
   const raw=Buffer.from(data);
   if(index!==10||matrixDone||p.qsa!==input.qsa||
      p.thread!==firstThread||p.test_id!==2||p.step<999||
      p.scheduler_counter!==68000+p.step+1||
      p.total_bytes!==0x138||raw.length!==0x138)
     throw Error('Case-2 matrix packet identity');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save('case2_matrix.bin',raw);save('case2_matrix.json',JSON.stringify(p,null,2));
   matrixDone=true;return;}
  if(p.kind==='case3_matrix'){
   const raw=Buffer.from(data);
   if(index!==17||matrix3Done||p.qsa!==input.qsa||
      p.thread!==firstThread||p.test_id!==3||p.step<99||
      p.scheduler_counter!==98000+p.step+1||
      p.total_bytes!==0x138||raw.length!==0x138)
     throw Error('Case-3 matrix packet identity');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save('case3_matrix.bin',raw);save('case3_matrix.json',JSON.stringify(p,null,2));
   matrix3Done=true;return;}
  if(kinds.includes(p.kind)){
   if(p.kind!==kinds[index]||p.qsa!==input.qsa||p.controller!==input.controller||
      !Number.isInteger(p.thread)||!Number.isInteger(p.display_counter)||
      !validCalls(p.ui_getter_calls)||p.ui_getter_count!==p.ui_getter_calls.length||
      !Array.isArray(p.ranges)||p.ranges.length!==(index<2?3:index===2?5:6)||
      (firstThread!==null&&p.thread!==firstThread))
     throw Error('Packet phase/identity/shape');
   if(firstThread===null)firstThread=p.thread;
   const expected=index<2?baseBytes:index===2?fullBytes:
      index<10?case2Bytes:case3Bytes,raw=Buffer.from(data);
   if(raw.length!==expected||p.total_bytes!==expected||
      p.ranges[0].label!==(index<10?'qsa_header':'qsa_header_matrix')||
      p.ranges[1].label!=='scheduler_globals'||
      p.ranges[2].label!=='states'||
      (index>=2&&(p.ranges[3].label!=='profile'||p.ranges[4].label!=='controller'))||
      (index>=3&&(p.ranges[5].label!=='selected_bulk'||
       p.ranges[5].size!==3*48*0xbf8||
       JSON.stringify(p.selected_sections)!==JSON.stringify([0,1,121]))))
     throw Error('Packet size/ranges');
   if(index===0&&(p.test_id!==0||p.step!==19999||p.display_counter!==20||
       p.scheduler.counter!==20000))throw Error('Case-0 branch');
   if(index===1&&(p.test_id!==1||p.step!==0xffffffff||p.display_counter!==22||
       p.scheduler.counter!==20000))throw Error('Case-1 entry branch');
   if(index===2&&(p.test_id!==1||p.step!==47999||p.scheduler.counter!==68000))
     throw Error('Case-1 success branch');
   if(index===2&&p.display_counter!==69)throw Error('Case-1 display69');
   if(index===3&&(p.scheduler.counter!==68000||!Number.isInteger(p.test_id)||
      p.test_id>2))throw Error('Case-2 setup branch');
   if(index>=4&&index<=6&&(p.test_id!==2||p.step!==(index===4?0xffffffff:0)||
      p.scheduler.counter!==(index===6?68001:68000)))
     throw Error('Case-2 first-step branch');
   if((index===7||index===8)&&(p.test_id!==2||p.step!==999||
      p.scheduler.counter!==(index===7?68999:69000)))
     throw Error('Case-2 first display branch');
   if(index===9&&(p.test_id!==2||p.step<999||p.step>=60000||
      (p.step+1)%1000!==0||p.scheduler.counter!==68000+p.step+1))
     throw Error('Case-2 success branch');
   if(index===10&&(p.test_id>3||p.step!==0xffffffff||
      p.scheduler.counter!==98000))throw Error('Case-3 setup branch');
   if(index>=11&&index<=13&&(p.test_id!==3||p.step!==(index===11?0xffffffff:0)||
      p.scheduler.counter!==(index===13?98001:98000)))
     throw Error('Case-3 first-step branch');
   if((index===14||index===15)&&(p.test_id!==3||p.step!==99||
      p.scheduler.counter!==(index===14?98099:98100)))
     throw Error('Case-3 first display branch');
   if(index===16&&(p.test_id!==3||p.step<99||p.step>=30000||
      (p.step+1)%100!==0||p.scheduler.counter!==98000+p.step+1))
     throw Error('Case-3 success branch');
   if(index===17&&(p.test_id>4||p.step!==0xffffffff||
      p.scheduler.counter!==Number(JSON.parse(fs.readFileSync(`${input.out}/case3_success.json`)).scheduler.counter)))
     throw Error('Case-4 setup branch');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.kind}.bin`,raw);save(`${p.kind}.json`,JSON.stringify(p,null,2));index++;return;}
  if(p.kind==='complete'){
   if(firststepDone||index!==7||p.case1_steps!==48000||p.case0_steps!==20000||
      p.case1_entry_display!==22||p.case1_success_display!==69||
      p.case2_steps_seen!==1||p.getter_count>256||
      !Array.isArray(p.case2_getters_before_first_step))
    throw Error('Incomplete Case-2 first-step capture');
   save('completion.json',JSON.stringify(p,null,2));firststepDone=true;return;}
  if(p.kind==='success_complete'){
   if(!firststepDone||!matrixDone||case2Done||index!==10||p.case0_steps!==20000||
      p.case1_steps!==48000||p.case2_steps<1000||
      p.case2_steps>60000||p.case2_steps%1000!==0||
      p.getter_count>400)throw Error('Incomplete Case-2 success capture');
   save('success_completion.json',JSON.stringify(p,null,2));case2Done=true;return;}
  if(p.kind==='case3_complete'){
   if(!case2Done||index!==14||p.case0_steps!==20000||
      p.case1_steps!==48000||p.case2_steps!==30000||
      p.case3_steps_seen!==1||p.getter_count>800)
    throw Error('Incomplete Case-3 first-step capture');
   save('case3_completion.json',JSON.stringify(p,null,2));case3FirstDone=true;return;}
  if(p.kind==='case3_success_complete'){
   if(!case3FirstDone||!matrix3Done||case3Done||index!==17||
      p.case2_steps!==30000||p.case3_steps<100||
      p.case3_steps>30000||p.case3_steps%100!==0||p.getter_count>800)
    throw Error('Incomplete Case-3 success capture');
   save('case3_success_completion.json',JSON.stringify(p,null,2));
   case3Done=true;return;}
  if(p.kind==='case4_setup_complete'){
   if(!case3Done||index!==18||p.case2_steps!==30000||
      p.case3_steps<100||p.getter_count>800)
    throw Error('Incomplete Case-4 setup capture');
   save('case4_setup_completion.json',JSON.stringify(p,null,2));
   resolve();return;}
  if(p.kind==='failure')throw Error(p.error);
  throw Error('Unexpected recorder message');
 }catch(error){reject(Error(`${String(error)}; packet=${JSON.stringify(lastPacket)}`));}});
 timer=setTimeout(()=>reject(Error('Case-3 boundary/success timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
