import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phases=[],identity=null;
function save(name,data){const p=`${input.out}/${name}`;if(fs.existsSync(p))throw Error('Existing file');
 fs.writeFileSync(p+'.tmp',data,{flag:'wx'});fs.renameSync(p+'.tmp',p);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,fail;const completion=new Promise((ok,bad)=>{resolve=ok;fail=bad;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.runtime!==input.runtime)throw Error('Armed runtime mismatch');console.log('ARMED bounded full BVH oracle');
  }else if(p.kind==='snapshot'){
   const order=['full_tree_input','triangle_output'];
   if(p.runtime!==input.runtime||!Number.isInteger(p.thread)||phases.length>=2||
      !(phases.length===0&&p.phase==='empty_list')&&p.phase!==order[phases.length]||phases.includes('empty_list'))throw Error('Snapshot phase/runtime');
   const key=JSON.stringify([p.thread,p.frame,p.ordinal,p.primitive]);
   if(identity!==null&&key!==identity)throw Error('Triangle/thread/frame changed');identity=key;
   const maximum=p.phase==='full_tree_input'?90848:33000;
   if(!Array.isArray(p.ranges)||p.ranges.length>(p.phase==='full_tree_input'?7:3)||
      data===null||data===undefined)throw Error('Snapshot shape');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>maximum)throw Error('Snapshot byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(p.phase+'.bin',raw);save(p.phase+'-ranges.json',JSON.stringify(p,null,2));phases.push(p.phase);
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){
   const expected=p.result==='empty_triangle_list'?['empty_list']:['full_tree_input','triangle_output'];
   if(!['empty_triangle_list','all_observed_triangles_empty','nonempty_triangle'].includes(p.result)||
      phases.join(',')!==expected.join(',')||!Number.isInteger(p.empty_triangles)||
      p.empty_triangles<0||p.empty_triangles>512)throw Error('Incomplete full-tree capture');
   save('completion.json',JSON.stringify(p,null,2));resolve();
  }else throw Error('Unexpected recorder message');
 }catch(error){fail(error);}});
 timer=setTimeout(()=>fail(Error('Full-tree capture timeout')),input.timeout*1000);
 await script.load();await completion;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
