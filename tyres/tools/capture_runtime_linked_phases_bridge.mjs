import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,owner=null,stack=[],stage=0,collision=false,done=false,count=0,extraCount=0,dt=false;
const extras=['gas_enter','gas_leave','coupling_enter','coupling_leave','frame_enter'];
let lastBoundary=null,topologyCount=0,contactEntryTopology=false,contactLeaveTopology=false;
let forceCount=0;
function atomic(name,data){const final=`${input.out}/${name}`,temp=final+'.tmp';if(fs.existsSync(final))throw Error('Existing output');fs.writeFileSync(temp,data,{flag:'wx'});fs.renameSync(temp,final);}
function accept(p){
 if(done||p.runtime!==input.runtime||!Number.isInteger(p.thread)||p.sequence!==count||count>=64)throw Error('Barrier identity/budget');
 if(owner===null){if(p.phase!=='caller'||p.edge!=='enter')throw Error('Missing caller entry');owner=p.thread;stack=['caller'];return;}
 if(p.thread!==owner)throw Error('Thread changed');
 if(p.edge==='leave'){
  if(stack.at(-1)!==p.phase)throw Error('Unbalanced leave');
  if(p.phase==='caller'){if(stage!==6)throw Error('Incomplete caller');done=true;}stack.pop();return;
 }
 if(p.edge!=='enter'||stack.join(',')!=='caller')throw Error('Nested phase');
 if(p.phase==='collision'){if(stage!==0||collision)throw Error('Collision order');collision=true;}
 else if(p.phase==='sector'){if(stage>1)throw Error('Sector order');stage=1;}
 else{const target={contacts:2,gas:3,coupling:4,frame:5}[p.phase];if(!target||(target===2?stage>1:stage!==target-1))throw Error('Phase order');stage=target===5?6:target;}
 stack.push(p.phase);
}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let finish,fail;const complete=new Promise((resolve,reject)=>{finish=resolve;fail=reject;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){if(p.runtime!==input.runtime)throw Error('Armed identity');console.log('ARMED same-invocation linked phases');}
  else if(p.kind==='barrier'){
   accept(p);const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>2048||!Array.isArray(p.ranges)||p.ranges.length!==6)throw Error('Raw payload budget');
   const stem=String(count).padStart(3,'0');atomic(stem+'.bin',raw);atomic(stem+'-ranges.json',JSON.stringify(p,null,2));lastBoundary=p;count++;
  }else if(p.kind==='contact_topology'){
   if(!input.contact_topology||!lastBoundary||p.runtime!==input.runtime||p.thread!==owner||p.boundary_sequence!==lastBoundary.sequence||p.phase!==lastBoundary.phase||p.edge!==lastBoundary.edge||topologyCount++>=32)throw Error('Topology identity/order');
   const allowed=(p.phase==='collision'&&p.edge==='leave')||(p.phase==='sector'&&p.edge==='leave')||(p.phase==='contacts'&&(p.edge==='enter'||p.edge==='leave'));
   const raw=Buffer.from(data);if(!allowed||raw.length!==p.total_bytes||raw.length>150000)throw Error('Topology budget/phase');
   if(p.phase==='contacts'&&p.edge==='enter')contactEntryTopology=true;
   if(p.phase==='contacts'&&p.edge==='leave')contactLeaveTopology=true;
   const stem='topology-'+String(p.boundary_sequence).padStart(3,'0');atomic(stem+'.bin',raw);atomic(stem+'-ranges.json',JSON.stringify(p,null,2));
  }else if(p.kind==='force_snapshot'){
   const expected=['989870_enter','989870_leave'];
   if(!input.force_phase||!lastBoundary||p.phase!==expected[forceCount]||p.runtime!==input.runtime||p.thread!==owner||p.boundary_sequence!==lastBoundary.sequence||p.invocation!==1||lastBoundary.phase!=='contacts'||p.phase!=='989870_'+lastBoundary.edge)throw Error('Force-phase identity/order');
   const raw=Buffer.from(data);if(raw.length!==p.total_bytes||raw.length>1000000)throw Error('Force-phase byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   atomic('force-phase/'+p.phase+'.bin',raw);atomic('force-phase/'+p.phase+'-ranges.json',JSON.stringify(p,null,2));forceCount++;
  }else if(p.kind==='replay_inputs'){
   if(!input.replay_inputs||p.runtime!==input.runtime||p.thread!==owner||`${p.phase}_${p.edge}`!==extras[extraCount])throw Error('Replay input identity/order');
   const raw=Buffer.from(data);if(raw.length!==p.total_bytes||raw.length>1000000||!Array.isArray(p.ranges)||p.ranges.length>20)throw Error('Replay input budget');
   const stem='replay-'+extras[extraCount++];atomic(stem+'.bin',raw);atomic(stem+'-ranges.json',JSON.stringify(p,null,2));
  }else if(p.kind==='native_dt'){
   if(!input.replay_inputs||dt||p.runtime!==input.runtime||p.thread!==owner||!Number.isFinite(p.value)||p.value<=0)throw Error('Native dt identity');
   dt=true;atomic('native-dt.json',JSON.stringify(p,null,2));
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){if(!done||(input.replay_inputs&&(extraCount!==5||!dt))||(input.contact_topology&&(!contactEntryTopology||!contactLeaveTopology))||(input.force_phase&&forceCount!==2))throw Error('Premature completion');finish();}
  else throw Error('Unexpected payload');
 }catch(e){fail(e);}});
 timer=setTimeout(()=>fail(Error('Matching caller timeout')),input.timeout*1000);
 await script.load();await complete;
 if(!done||stack.length)throw Error('Incomplete invocation');
 atomic('bridge-complete.json',JSON.stringify({barriers:count,thread:owner,runtime:input.runtime},null,2));
}catch(e){console.error(String(e));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
