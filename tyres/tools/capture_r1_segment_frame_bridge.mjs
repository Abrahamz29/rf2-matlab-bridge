import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',chunk=>value+=chunk);process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phase=0,identity=null;
const names=['pre','dt','post'],limits=[656,8,328];
function save(name,data){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing frame capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let accept,reject;const done=new Promise((yes,no)=>{accept=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.runtime!==input.runtime||phase!==0)throw Error('Frame arm identity');
   console.log('ARMED bounded R1 segment-frame recorder');
  }else if(p.kind==='snapshot'){
   if(phase>=3||p.phase!==names[phase]||p.runtime!==input.runtime||
      !Number.isInteger(p.thread)||typeof p.copy!=='string'||typeof p.caller_return!=='string')
    throw Error('Frame phase/runtime identity');
   const key=JSON.stringify([p.thread,p.copy,p.caller_return]);
   if(identity!==null&&identity!==key)throw Error('Frame thread/body/caller changed');identity=key;
   const raw=Buffer.from(data);
   if(raw.length!==limits[phase]||raw.length!==p.total_bytes||
      !Array.isArray(p.ranges)||p.ranges.length!==(phase===0?2:1))throw Error('Frame packet budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(p.phase+'.bin',raw);save(p.phase+'-ranges.json',JSON.stringify(p,null,2));phase++;
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){
   if(phase!==3||p.runtime!==input.runtime||
      JSON.stringify([p.thread,p.copy,p.caller_return])!==identity)throw Error('Incomplete frame sequence');
   save('completion.json',JSON.stringify(p,null,2));accept();
  }else throw Error('Unexpected frame message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Segment-frame timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
