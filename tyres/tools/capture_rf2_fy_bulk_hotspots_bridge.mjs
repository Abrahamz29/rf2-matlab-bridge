import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');process.stdin.on('data',chunk=>value+=chunk);process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phases=[],thread=null;
function save(name,data){const path=`${input.out}/${name}`;if(fs.existsSync(path))throw Error('Existing stage capture file');fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==input.qsa||p.target_step!==input.target_step||phases.length)throw Error('Stage arm identity');
   console.log('ARMED bounded Fy force-stage recorder');
  }else if(p.kind==='stage'){
   const expected=['entry','post_bulk','final'];
   if(p.qsa!==input.qsa||p.controller!==input.controller||p.target_step!==input.target_step||p.phase!==expected[phases.length]||!Number.isInteger(p.thread))throw Error('Stage identity/order');
   if(thread!==null&&p.thread!==thread)throw Error('Stage thread changed');thread=p.thread;
   const base=p.phase==='entry'?4:3;
   const expectedCount=base+(p.phase==='final'?0:input.cell_indices.length);
   if(!Array.isArray(p.ranges)||p.ranges.length!==expectedCount)throw Error('Stage range count');
   const labels=p.ranges.map(r=>r.label);
   const expectedLabels=['qsa_header','states','total_mass',...(p.phase==='entry'?['profile']:[]),
                         ...(p.phase==='final'?[]:input.cell_indices.map(i=>'bulk_'+i))];
   if(labels.join(',')!==expectedLabels.join(','))throw Error('Stage range labels');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>5500000)throw Error('Stage packet byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(p.phase+'.bin',raw);save(p.phase+'-ranges.json',JSON.stringify(p,null,2));phases.push(p.phase);
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){
   if(phases.join(',')!=='entry,post_bulk,final'||p.qsa!==input.qsa||p.thread!==thread||p.target_step!==input.target_step)throw Error('Incomplete stage sequence');
   save('completion.json',JSON.stringify(p,null,2));resolve();
  }else throw Error('Unexpected stage message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Fy force-stage timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
