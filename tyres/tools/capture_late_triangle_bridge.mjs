import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,phases=[],identity=null;
function save(name,data){const p=`${input.out}/${name}`;if(fs.existsSync(p))throw Error('Existing file');fs.writeFileSync(p+'.tmp',data,{flag:'wx'});fs.renameSync(p+'.tmp',p);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let finish,fail;const completed=new Promise((resolve,reject)=>{finish=resolve;fail=reject;});
 script.message.connect((m,data)=>{try{
  if(m.type==='error')throw Error(JSON.stringify(m));const p=m.payload;
  if(p.kind==='armed'){if(p.runtime!==input.runtime)throw Error('Runtime mismatch');console.log('ARMED bounded late triangle oracle');}
  else if(p.kind==='snapshot'){
   const sequence=input.accepted_leaves?['triangle_input','accepted_leaves','triangle_output']:
    input.admission?['triangle_input','triangle_output','admission_pre','admission_post']:['triangle_input','triangle_output'];
   if(p.runtime!==input.runtime||!Number.isInteger(p.thread)||phases.length>=sequence.length)throw Error('Snapshot identity');
   if(!(phases.length===0&&p.phase==='empty_list')&&p.phase!==sequence[phases.length]||phases.includes('empty_list'))throw Error('Phase order');
   const key=JSON.stringify([p.thread,p.frame,p.ordinal,p.primitive]);if(identity!==null&&key!==identity)throw Error('Frame/triangle changed');identity=key;
   const raw=Buffer.from(data);if(raw.length!==p.total_bytes||raw.length>(p.phase==='accepted_leaves'?40+504*82:33000)||
    (Array.isArray(p.ranges)?p.ranges.length>8:!p.phase.startsWith('admission_')))throw Error('Byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');save(p.phase+'.bin',raw);save(p.phase+'-ranges.json',JSON.stringify(p,null,2));phases.push(p.phase);
  }else if(p.kind==='failure')throw Error(p.error);
  else if(p.kind==='complete'){
   const expected=p.result==='empty_triangle_list'?['empty_list']:(input.accepted_leaves?['triangle_input','accepted_leaves','triangle_output']:
    input.admission?['triangle_input','triangle_output','admission_pre','admission_post']:['triangle_input','triangle_output']);
   if(!['empty_triangle_list','all_observed_triangles_empty','nonempty_triangle'].includes(p.result)||phases.join(',')!==expected.join(',')||!Number.isInteger(p.empty_triangles)||p.empty_triangles<0||p.empty_triangles>512)throw Error('Incomplete observation');
   save('completion.json',JSON.stringify(p,null,2));finish();
  }else throw Error('Unexpected message');
 }catch(e){fail(e);}});
 timer=setTimeout(()=>fail(Error('Late producer timeout')),input.timeout*1000);await script.load();await completed;
}catch(e){console.error(String(e));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
