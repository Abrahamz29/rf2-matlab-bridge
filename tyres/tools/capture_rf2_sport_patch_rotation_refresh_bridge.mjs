import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',chunk=>value+=chunk);
 process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const chunks=Math.ceil((122*(49-1))/512);
const names=['pre','groups',...Array.from({length:chunks},(_,i)=>`cells-${String(i).padStart(2,'0')}`),'post'];
let session,script,timer,index=0,armed=false,complete=false,thread=null,stateBegin=null,cellsBegin=null;
function save(name,data){const path=`${input.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing bulk capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));
  const p=message.payload;
  if(p.kind==='armed'){
   if(armed||p.qsa!==input.qsa||p.test_id!==5||p.target_step!==512||
      p.max_steps!==input.max_steps||p.packet_count!==names.length||index!==0)
    throw Error('Bulk arm identity');
   armed=true;console.log('ARMED bounded Sport step-512 rotation recorder');
  }else if(p.kind==='bulk_history_packet'){
   if(!armed||complete||p.name!==names[index]||p.test_id!==5||p.step!==512||
      p.qsa!==input.qsa||p.controller!==input.controller||
      !Number.isInteger(p.thread)||p.thread<=0)
    throw Error('Bulk packet identity/order');
   if(thread===null){thread=p.thread;stateBegin=p.state_begin;cellsBegin=p.cells_begin;}
   if(p.thread!==thread||p.state_begin!==stateBegin||p.cells_begin!==cellsBegin)
    throw Error('Bulk packet allocation/thread changed');
   const raw=Buffer.from(data);
   if(raw.length!==p.total_bytes||raw.length>3000000||!p.address)
    throw Error('Bulk packet byte budget/address');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   save(`${p.name}.bin`,raw);
   save(`${p.name}-ranges.json`,JSON.stringify(p,null,2));
   index++;
  }else if(p.kind==='complete'){
   if(complete||!armed||index!==names.length||p.qsa!==input.qsa||
      p.test_id!==5||p.step!==512||p.thread!==thread||
      p.scanned_steps!==513||p.packet_count!==names.length)
    throw Error('Bulk capture incomplete');
   complete=true;resolve();
  }else if(p.kind==='failure')throw Error(p.error);
  else throw Error('Unexpected bulk recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Sport step-512 rotation timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
