import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const input=await new Promise(resolve=>{let value='';process.stdin.setEncoding('utf8');process.stdin.on('data',chunk=>value+=chunk);process.stdin.on('end',()=>resolve(JSON.parse(value)));});
const frida=await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
let session,script,timer,received=false;
function save(name,data){const path=`${input.out}/${name}`;if(fs.existsSync(path))throw Error('Existing capture file');fs.writeFileSync(path+'.tmp',data,{flag:'wx'});fs.renameSync(path+'.tmp',path);}
try{
 session=await frida.attach(input.pid);script=await session.createScript(input.script);
 let resolve,reject;const done=new Promise((yes,no)=>{resolve=yes;reject=no;});
 script.message.connect((message,data)=>{try{
  if(message.type==='error')throw Error(JSON.stringify(message));const p=message.payload;
  if(p.kind==='armed'){if(p.qsa!==input.qsa||received)throw Error('Arm identity');console.log('ARMED bounded QSA matrix recorder');}
  else if(p.kind==='matrix'){
   const expectedTest=input.expected_test_id??4;
   if(!Number.isInteger(expectedTest)||expectedTest<0||expectedTest>=5||received||p.qsa!==input.qsa||p.controller!==input.controller||p.test_id!==expectedTest||p.grid_index!==Math.floor(p.test_id/5)||!Number.isInteger(p.thread))throw Error('Matrix identity');
   const raw=Buffer.from(data);if(raw.length!==p.total_bytes||raw.length>5300000||!Array.isArray(p.ranges)||p.ranges.length!==10)throw Error('Matrix packet budget');
   p.sha256=createHash('sha256').update(raw).digest('hex');save('matrix.bin',raw);save('matrix-ranges.json',JSON.stringify(p,null,2));received=true;resolve();
  }else if(p.kind==='failure')throw Error(p.error);else throw Error('Unexpected recorder message');
 }catch(error){reject(error);}});
 timer=setTimeout(()=>reject(Error('QSA matrix timeout')),input.timeout*1000);
 await script.load();await done;
}catch(error){console.error(String(error));process.exitCode=1;}
finally{clearTimeout(timer);try{if(script)await script.unload();}finally{if(session)await session.detach();}}
