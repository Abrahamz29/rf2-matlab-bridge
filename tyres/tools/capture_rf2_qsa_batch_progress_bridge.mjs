import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const request=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',x=>s+=x);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,count=0,complete=false;
function save(name,data){const target=`${request.out}/${name}`;if(fs.existsSync(target))throw Error('Existing capture file');fs.writeFileSync(target+'.tmp',data,{flag:'wx'});fs.renameSync(target+'.tmp',target);}
try{
 session=await frida.attach(request.pid);script=await session.createScript(request.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(p.qsa!==request.qsa||count!==0)throw Error('Arm identity');console.log('ARMED bounded QSA batch progress recorder');
  }else if(p.kind==='batch'){
   if(complete||p.ordinal!==count||p.test_id!==3||p.qsa!==request.qsa||p.controller!==request.controller||!Number.isInteger(p.thread))throw Error('Batch identity/order');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>5300000||p.ranges?.length!==8)throw Error('Packet bound');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`batch${count}.bin`,raw);save(`batch${count}-ranges.json`,JSON.stringify(p,null,2));count++;
  }else if(p.kind==='complete'){
   if(p.samples!==count||count<1||count>8)throw Error('Completion count');
   complete=true;save('completion.json',JSON.stringify(p,null,2));resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('QSA batch progress timeout')),request.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
