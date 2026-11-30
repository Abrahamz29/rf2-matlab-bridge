import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phase=0,identity=null;
const phases=['entry','return'];
function save(name,data){const path=`${input.out}/${name}`;if(fs.existsSync(path))throw Error('Existing file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let finish,fail;const done=new Promise((resolve,reject)=>{finish=resolve;fail=reject;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.runtime!==input.runtime||p.container!==input.container)throw Error('Armed identity mismatch');
   console.log('ARMED initial 504-segment BVH oracle; reload the same R1 TGM once');
  }else if(p.kind==='snapshot'){
   if(phase>=2||p.phase!==phases[phase]||p.runtime!==input.runtime||
      p.container!==input.container||!Number.isInteger(p.thread)||
      p.return_address!==input.return_address||!Array.isArray(p.ranges)||
      p.ranges.length!==(phase===0?4:5))throw Error('Snapshot phase/identity mismatch');
   const key=JSON.stringify([p.thread,p.container,p.return_address]);
   if(identity!==null&&identity!==key)throw Error('Invocation changed');identity=key;
   if(data===null||data===undefined)throw Error('Missing snapshot bytes');
   const raw=Buffer.from(data),maximum=phase===0?26248:58472;
   if(raw.length!==p.total_bytes||raw.length>maximum)throw Error('Phase byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.phase}.bin`,raw);save(`${p.phase}-ranges.json`,JSON.stringify(p,null,2));phase++;
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){
   if(phase!==2||p.runtime!==input.runtime||p.container!==input.container||
      p.return_address!==input.return_address||
      JSON.stringify([p.thread,p.container,p.return_address])!==identity||
      !Number.isInteger(p.capacity)||p.capacity<1||p.capacity>1007)
    throw Error('Incomplete initial BVH capture');
   save('completion.json',JSON.stringify(p,null,2));finish();
  }else throw Error('Unexpected recorder message');
 }catch(error){fail(error);}});
 timer=setTimeout(()=>fail(Error('Initial BVH capture timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
