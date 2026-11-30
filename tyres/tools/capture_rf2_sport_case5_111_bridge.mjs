import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const counters=[97,99,103,107,112];
const phases=counters.flatMap(c=>[`counter${c}_exit`,`counter${c}_scheduled`]);
const cellCount=122*(49-1),chunkCells=512,chunks=Math.ceil(cellCount/chunkCells);
const cellPacketBytes=8*8+10*9*8;
let session,script,timer,index=0,rotationIndex=0,thread=null,state=null,profile=null,cells=null,finished=false;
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
   if(p.qsa!==input.qsa||p.test_id!==5||p.phases!==phases.length||
      p.rotation_chunks!==phases.length*chunks||
      JSON.stringify(p.counters)!==JSON.stringify(counters))throw Error('Arm identity');
   console.log('ARMED Sport case-5 step-107 bracket recorder');
  }else if(p.kind==='stage'){
   if(index>=phases.length||rotationIndex!==index*chunks||p.phase!==phases[index]||
      p.counter!==counters[Math.floor(index/2)]||p.test_id!==5||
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
  }else if(p.kind==='rotation_chunk'){
   const phaseIndex=Math.floor(rotationIndex/chunks),chunk=rotationIndex%chunks;
   if(phaseIndex>=index||phaseIndex>=phases.length||p.phase!==phases[phaseIndex]||
      p.counter!==counters[Math.floor(phaseIndex/2)]||p.chunk!==chunk||
      p.cells!==Math.min(chunkCells,cellCount-chunk*chunkCells)||
      p.test_id!==5||p.thread!==thread||p.qsa!==input.qsa||
      p.controller!==input.controller||p.state_begin!==state||
      !p.cells_begin)throw Error('Narrow rotation phase/identity');
   if(cells===null)cells=p.cells_begin;
   if(p.cells_begin!==cells)throw Error('Narrow cell allocation changed');
   const raw=Buffer.from(data);
   if(raw.length!==p.cells*cellPacketBytes||raw.length!==p.total_bytes)
    throw Error('Narrow rotation packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   const name=`${p.phase}_rot-${String(chunk).padStart(2,'0')}`;
   save(`${name}.bin`,raw);save(`${name}-ranges.json`,JSON.stringify(p,null,2));
   rotationIndex++;
  }else if(p.kind==='complete'){
   if(finished||index!==phases.length||rotationIndex!==phases.length*chunks||
      p.test_id!==5||p.qsa!==input.qsa||
      p.thread!==thread||p.steps_seen!==113||
      JSON.stringify(p.counters)!==JSON.stringify(counters))
    throw Error('Incomplete midpoint capture');
   finished=true;resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Sport midpoint timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
