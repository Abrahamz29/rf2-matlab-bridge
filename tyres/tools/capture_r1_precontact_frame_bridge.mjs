import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const request=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',part=>value+=part);process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phase=0,identity=null;
function save(name,data){const p=`${request.out}/${name}`;
 if(fs.existsSync(p))throw Error('Existing precontact packet');
 fs.writeFileSync(p+'.tmp',data,{flag:'wx'});fs.renameSync(p+'.tmp',p);}
try{
 session=await frida.attach(request.pid);script=await session.createScript(request.script);
 let resolve,reject;const done=new Promise((ok,bad)=>{resolve=ok;reject=bad;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));
  const p=message.payload;
  if(p.kind==='armed'){
   if(p.runtime!==request.runtime||phase!==0)throw Error('Arm identity mismatch');
   console.log('ARMED bounded R1 9ac770 precontact recorder');
  }else if(p.kind==='snapshot'){
   const name=['entry','collision'][phase];
   if(!name||p.phase!==name||p.runtime!==request.runtime||p.address!==request.runtime||
      !Number.isInteger(p.thread)||typeof p.caller_return!=='string')
    throw Error('Packet phase/identity');
   const key=JSON.stringify([p.thread,p.caller_return]);
   if(identity!==null&&identity!==key)throw Error('Caller identity changed');identity=key;
   const raw=Buffer.from(data);
   if(raw.length!==0x1408||p.total_bytes!==raw.length)throw Error('Packet byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(name+'.bin',raw);save(name+'-ranges.json',JSON.stringify(p,null,2));phase++;
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){
   if(phase!==2||p.runtime!==request.runtime||
      JSON.stringify([p.thread,p.caller_return])!==identity)throw Error('Incomplete caller');
   save('completion.json',JSON.stringify(p,null,2));resolve();
  }else throw Error('Unexpected precontact message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Precontact capture timeout')),request.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
