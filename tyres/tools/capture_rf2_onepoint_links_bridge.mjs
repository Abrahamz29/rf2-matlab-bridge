import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',x=>s+=x);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
if(input.target_step!==24)throw Error('Exactly Fy step 24 required');
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phases=[],thread=null;
function save(name,data){const path=`${input.out}/${name}`;if(fs.existsSync(path))throw Error('Capture file already exists');fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||p.controller!==input.controller||p.target_step!==input.target_step||phases.length)throw Error('Arm identity');
   console.log('ARMED bounded one-point R1 link recorder');
  }else if(p.kind==='stage'){
   const expected=['post_bulk','pre_pressure'];
   if(p.qsa!==input.qsa||p.controller!==input.controller||p.target_step!==input.target_step||p.phase!==expected[phases.length]||!Number.isInteger(p.thread))throw Error('Stage identity/order');
   if(thread!==null&&thread!==p.thread)throw Error('Thread changed');thread=p.thread;
   const profileBytes=input.capture_profile?69*0x2d0:0;
   const raw=Buffer.from(data);if(raw.length!==p.total_bytes||raw.length!==69*2*210*0xb0+0x30+profileBytes||p.state_bytes!==69*2*210*0xb0||p.control_bytes!==0x30||p.profile_bytes!==profileBytes)throw Error('Stage byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');save(p.phase+'.bin',raw);save(p.phase+'.json',JSON.stringify(p,null,2));phases.push(p.phase);
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){
   if(phases.join(',')!=='post_bulk,pre_pressure'||p.qsa!==input.qsa||p.controller!==input.controller||p.target_step!==input.target_step||p.thread!==thread)throw Error('Incomplete stage sequence');
   save('completion.json',JSON.stringify(p,null,2));resolve();
  }else throw Error('Unexpected message');
 }catch(e){reject(e);}});
 timer=setTimeout(()=>reject(Error('One-point R1 link timeout')),input.timeout*1000);
 await script.load();await done;
}catch(e){console.error(String(e));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
