import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const request=await new Promise(resolve=>{let s='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>resolve(JSON.parse(s)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,index=0,armed=false,finished=false;
const phases=[];
function save(name,data){const path=`${request.out}/${name}`;
 if(fs.existsSync(path))throw Error('Existing capture file');
 fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(request.pid);script=await session.createScript(request.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){
   if(armed||p.qsa!==request.qsa||p.target!=='case0_initial_getters'||
      p.max_getters!==4||p.max_events!==12)throw Error('Initial arm identity');
   armed=true;console.log('ARMED Sport Case-0 initial-getter recorder');
  }else if(p.kind==='phase'){
   if(!armed||finished||p.index!==index||index>=12||p.qsa!==request.qsa||
     p.controller!==request.controller||p.test_id!==0||
     !Number.isInteger(p.thread)||!Number.isInteger(p.getter_count)||
     !Number.isInteger(p.force_count)||!Array.isArray(p.ranges)||p.ranges.length!==4||
     JSON.stringify(p.selected_sections)!==JSON.stringify([0,1,121])||
     p.cell_size!==0xbf8||p.cells_per_section!==48)
    throw Error('Initial packet order/identity');
   const raw=Buffer.from(data),expected=0x2d0+49*2*122*0xb0+3*48*0xbf8;
   if(raw.length!==expected||p.total_bytes!==expected||
      p.ranges.map(r=>r.label).join(',')!=='qsa_header,scheduler_globals,states,selected_bulk')
    throw Error('Initial packet shape');
   p.sha256=createHash('sha256').update(raw).digest('hex');
   const stem=`event-${String(index).padStart(3,'0')}`;
   save(`${stem}.bin`,raw);save(`${stem}.json`,JSON.stringify(p,null,2));
   phases.push(p.phase);index++;
  }else if(p.kind==='complete'){
   if(!armed||finished||p.qsa!==request.qsa||p.test_id!==0||
      p.event_count!==index||index!==3+4*p.getter_count||
      p.getter_count!==p.force_count||![0,2].includes(p.getter_count)||
      phases.at(-2)!=='step_before'||phases.at(-1)!=='step_after'||
      !Array.isArray(p.call_log)||
      p.call_log.length!==2*p.getter_count)
    throw Error('Initial completion/order');
   const patterns=[];for(let setupIndex=0;setupIndex<=p.getter_count;setupIndex++){
    const wanted=[];for(let i=0;i<p.getter_count;i++){
     if(i===setupIndex)wanted.push('setup_exit');
     wanted.push('getter_before','force_before','force_after','getter_after');
    }
    if(setupIndex===p.getter_count)wanted.push('setup_exit');
    wanted.push('step_before','step_after');patterns.push(JSON.stringify(wanted));
   }
   if(!patterns.includes(JSON.stringify(phases)))throw Error('Initial phase pattern');
   finished=true;save('completion.json',JSON.stringify(p,null,2));resolve();
  }else if(p.kind==='failure'){
   save('failure.json',JSON.stringify(p,null,2));
   throw Error(JSON.stringify(p));
  }
  else throw Error('Unexpected initial recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Initial recorder timeout')),request.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}
 finally{if(session)await session.detach();}}
