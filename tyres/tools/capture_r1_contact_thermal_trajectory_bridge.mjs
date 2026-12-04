/* Persist bounded read-only Frida packets from one selected process. */
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const request=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',x=>s+=x);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL(request.frida).href);
let session,script,timer,resolveDone,rejectDone,started=false,finished=false,count=0,owner=null;
const done=new Promise((resolve,reject)=>{resolveDone=resolve;rejectDone=reject;});
function save(name,data){const target=`${request.out}/${name}`,temp=target+'.tmp';
 if(fs.existsSync(target)||fs.existsSync(temp))throw Error('Existing output path');
 fs.writeFileSync(temp,data,{flag:'wx'});fs.renameSync(temp,target);}
function fail(error){if(!finished){finished=true;rejectDone(error);}}
try{
 session=await frida.attach(request.pid);script=await session.createScript(request.script);
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.runtime!==request.runtime||p.target_filename!==request.target_filename||
      p.max_steps!==32||p.max_packets!==512)throw Error('Armed configuration identity');
   console.log('ARMED R1 contact-thermal recorder');
  }else if(p.kind==='start'){
   if(started||p.runtime!==request.runtime||!Number.isInteger(p.thread)||p.thread<=0||
      p.filename.toLowerCase()!==request.target_filename.toLowerCase())throw Error('Constructor start identity');
   started=true;owner=p.thread;save('start.json',JSON.stringify(p,null,2));
  }else if(p.kind==='packet'){
   if(!started||finished||p.runtime!==request.runtime||p.thread!==owner||
      p.sequence!==count||count>=512||!Number.isInteger(p.step)||p.step<0||p.step>32)
    throw Error('Packet identity/budget');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>250000||!Array.isArray(p.ranges)||p.ranges.length!==13)
    throw Error('Packet byte/range budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   const stem=String(count).padStart(3,'0');save(stem+'.bin',raw);
   save(stem+'.json',JSON.stringify(p,null,2));count++;
  }else if(p.kind==='complete'){
   if(!started||finished||p.runtime!==request.runtime||p.thread!==owner||
      p.packets!==count||p.constructor_sectors!==8||
      !Number.isInteger(p.first_active_step)||p.first_active_step<1||
      !Number.isInteger(p.target_step)||p.target_step<=p.first_active_step||
      p.target_step>32||p.runtime_steps!==p.target_step||
      p.target_step_sectors<1)
    throw Error('Incomplete active-sector capture');
   save('completion.json',JSON.stringify(p,null,2));finished=true;resolveDone();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected Frida payload');
 }catch(e){fail(e);}});
 timer=setTimeout(()=>fail(Error('Constructor/active-sector timeout')),request.timeout*1000);
 await script.load();await done;
}catch(e){
 console.error(String(e));process.exitCode=1;
 try{save('failure.json',JSON.stringify({error:String(e),started,packets:count},null,2));}catch{}
}finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
