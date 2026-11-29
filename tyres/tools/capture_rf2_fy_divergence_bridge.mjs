import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');process.stdin.on('data',chunk=>value+=chunk);process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phases=[],thread=null;
function save(name,data){const path=`${input.out}/${name}`;if(fs.existsSync(path))throw Error('Existing capture file');fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||phases.length)throw Error('Unexpected arm identity');
   console.log('ARMED bounded Fy divergence recorder');
  }else if(p.kind==='snapshot'){
   const expected=['start','after1','after4','after5','after8','after16','after24','after32'];
   if(p.qsa!==input.qsa||p.controller!==input.controller||p.phase!==expected[phases.length]||p.ordinal!==[0,1,4,5,8,16,24,32][phases.length]||!Number.isInteger(p.thread))throw Error('Snapshot identity/order');
   if(thread!==null&&p.thread!==thread)throw Error('Thread changed');thread=p.thread;
   if(!Array.isArray(p.ranges)||p.ranges.length>(p.phase==='start'?12:11))throw Error('Range count');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>5300000)throw Error('Snapshot byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(p.phase+'.bin',raw);save(p.phase+'-ranges.json',JSON.stringify(p,null,2));phases.push(p.phase);
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){
   if(phases.join(',')!=='start,after1,after4,after5,after8,after16,after24,after32'||p.qsa!==input.qsa||p.thread!==thread||p.steps_observed!==32)throw Error('Incomplete trajectory');
   save('completion.json',JSON.stringify(p,null,2));resolve();
  }else throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Fy trajectory timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
