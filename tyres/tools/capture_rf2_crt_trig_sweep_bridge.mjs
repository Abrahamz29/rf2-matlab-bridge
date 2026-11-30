import fs from 'node:fs';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');
 process.stdin.on('data',chunk=>value+=chunk);process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer;
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect(message=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));
  const p=message.payload;
  if(p.kind!=='crt_trig_sweep'||p.qsa!==input.qsa||!Array.isArray(p.pairs)||p.pairs.length!==input.angles)
   throw Error('Unexpected native CRT sweep result');
  const file=`${input.out}/results.json`;
  if(fs.existsSync(file))throw Error('Existing native CRT result');
  fs.writeFileSync(file+'.tmp',JSON.stringify(p,null,2),{flag:'wx'});
  fs.renameSync(file+'.tmp',file);resolve();
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('Native CRT sweep timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
