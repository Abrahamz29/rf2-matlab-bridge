import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const input=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,count=0,identity=null;
function save(name,data){const p=`${input.out}/${name}`;if(fs.existsSync(p))throw Error('Existing output');fs.writeFileSync(p+'.tmp',data,{flag:'wx'});fs.renameSync(p+'.tmp',p);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let finish,fail;const completed=new Promise((resolve,reject)=>{finish=resolve;fail=reject;});
 script.message.connect((m,data)=>{try{
  if(m.type==='error')throw Error(JSON.stringify(m));const p=m.payload;
  if(p.kind==='armed'){if(p.runtime!==input.runtime)throw Error('Armed identity');console.log('ARMED one nonempty collision row');}
  else if(p.kind==='snapshot'){
   if(p.phase!==['bucket_input','bucket_output'][count]||p.runtime!==input.runtime||!Number.isInteger(p.thread)||p.sample_count<1||p.sample_count>504)throw Error('Phase identity');
   const key=JSON.stringify([p.thread,p.frame,p.row,p.sample_count]);if(identity!==null&&key!==identity)throw Error('Row/frame changed');identity=key;
   const raw=Buffer.from(data);if(raw.length!==p.total_bytes||raw.length>40000||!Array.isArray(p.ranges)||p.ranges.length>509)throw Error('Byte budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');save(p.phase+'.bin',raw);save(p.phase+'-ranges.json',JSON.stringify(p,null,2));count++;
  }else if(p.kind==='failure'){
   if(p.diagnostics){
    if(!Array.isArray(p.diagnostics.rows)||p.diagnostics.rows.length>6)throw Error('Invalid failure diagnostics');
    save('failure.json',JSON.stringify({error:p.error,diagnostics:p.diagnostics},null,2));
   }
   throw Error(p.error);
  }
  else if(p.kind==='complete'){if(count!==2)throw Error('Incomplete row');finish();}
  else throw Error('Unexpected payload');
 }catch(e){fail(e);}});
 timer=setTimeout(()=>fail(Error('Collision row timeout')),input.timeout*1000);await script.load();await completed;
}catch(e){console.error(String(e));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
