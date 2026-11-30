import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const expected=['entry','after_bulk','exit'];
let session,script,timer,phases=[],thread=null,state=null,profile=null;
function save(name,data){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||p.test_id!==0||p.first_step_only!==true||phases.length||
      JSON.stringify(p.phases)!==JSON.stringify(expected))throw Error('Arm identity');
   console.log('ARMED Sport case-0 first force phases');
  }else if(p.kind==='force_stage'){
   if(p.phase!==expected[phases.length]||p.test_id!==0||p.counter!==0||
      p.qsa!==input.qsa||p.controller!==input.controller||
      p.return_rva!=='0x9a3ed6'||p.refresh!==1||!Number.isInteger(p.thread)||
      JSON.stringify(p.sectors)!==JSON.stringify([0,1,121])||
      p.rows_per_sector!==98)throw Error('Force packet identity/order');
   if(thread===null){thread=p.thread;state=p.state_begin;profile=p.profile_begin;}
   if(p.thread!==thread||p.state_begin!==state||p.profile_begin!==profile)
    throw Error('Force packet thread/allocation changed');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length!==3*98*24)throw Error('Force packet budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.phase}.bin`,raw);save(`${p.phase}-ranges.json`,JSON.stringify(p,null,2));
   phases.push(p.phase);
  }else if(p.kind==='complete'){
   if(phases.join(',')!==expected.join(',')||p.qsa!==input.qsa||p.test_id!==0||
      p.thread!==thread||JSON.stringify(p.phases)!==JSON.stringify(expected))
    throw Error('Incomplete force phases');
   save('completion.json',JSON.stringify(p,null,2));resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected force phase message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Sport case-0 force phases timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
