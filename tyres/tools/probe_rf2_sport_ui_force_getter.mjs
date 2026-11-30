/* Bounded read-only Frida probe for the tTool convergence getter. */
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const [pidText, snapshotPath, tgmPath, outPath] = process.argv.slice(2);
const pid = Number(pidText);
if (!Number.isSafeInteger(pid) || !snapshotPath || !tgmPath || !outPath || fs.existsSync(outPath))
  throw Error('Require PID, snapshot, TGM and fresh output path');
const before = JSON.parse(fs.readFileSync(snapshotPath, 'utf8'));
const sha = path => createHash('sha256').update(fs.readFileSync(path)).digest('hex');
const expectedExe = '0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460';
const expectedTgm = 'eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506';
if (pid !== before.pid || before.source_sha256 !== expectedExe || sha(before.source) !== expectedExe ||
    before.tgm_sha256 !== expectedTgm || sha(tgmPath) !== expectedTgm ||
    before.qsa !== '0x27952bdb248' || before.nodes !== 49 || before.layers !== 2 ||
    before.sections !== 122 || Object.values(before.ui_flags).some(Boolean))
  throw Error('Source, tyre or idle snapshot identity differs');
const frida = await import(pathToFileURL('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').href);
const code = `
const base=ptr('${before.loaded_image_base}'),qsa=ptr('${before.qsa}'),controller=ptr('${before.controller}');
const stateBytes=49*2*122*0xb0;
const module=Process.enumerateModules().find(m=>m.base.equals(base));
if(!module||!module.path.toLowerCase().endsWith('rfactor2 mod mode.exe')||
   !qsa.equals(controller.add(0x16a8))||qsa.add(0x118).readU32()!==2||
   qsa.add(0x11c).readU32()!==122||qsa.add(0xb40).readU32()!==49||
   controller.add(8).readU8()!==0||controller.add(0x23a4).readU8()!==0||
   controller.add(0x16a0).readU32()!==0||qsa.readU8()!==0)
  throw Error('Live idle identity differs');
let active=false,thread=0,done=false,hits=0;const hooks=[];
function state(){const p=qsa.add(0x150).readPointer();if(p.isNull())throw Error('No state');return p.readByteArray(stateBytes);}
function event(kind,extra={},data){send({kind,...extra},data);}
hooks.push(Interceptor.attach(base.add(0x7e7a50),{
  onEnter(args){this.selected=false;
    if(done||active||hits>=1||!args[1].equals(controller))return;
    active=true;thread=this.threadId;this.selected=true;hits++;
    event('getter_enter',{thread,return_address:this.returnAddress.toString(),counter:qsa.add(4).readU32()},state());
  },
  onLeave(){if(!this.selected)return;
    event('getter_leave',{thread:this.threadId,counter:qsa.add(4).readU32()},state());
    active=false;done=true;for(const h of hooks)try{h.detach();}catch(_){}
    event('complete',{hits});
  }
}));
hooks.push(Interceptor.attach(base.add(0x9a44c0),{
  onEnter(args){if(!active||this.threadId!==thread||!args[0].equals(qsa))return;
    event('metric_enter',{thread:this.threadId,return_address:this.returnAddress.toString(),
      mode:args[1].toUInt32()&255,recompute:args[2].toUInt32()&255});
  }
}));
hooks.push(Interceptor.attach(base.add(0xb82e0),{
  onEnter(args){if(!active||this.threadId!==thread||!args[0].equals(qsa))return;
    event('assembly_enter',{thread:this.threadId,return_address:this.returnAddress.toString()});
  },onLeave(){if(active&&this.threadId===thread)event('assembly_leave',{thread:this.threadId});}
}));
event('armed',{module:module.path,base:base.toString(),qsa:qsa.toString()});
`;
let session, script, timer, completed = false;
const events = [];
function forceDigest(buffer) {
  const raw = Buffer.from(buffer);
  const hash = createHash('sha256');
  for (let i=0; i<49*2*122; i++) hash.update(raw.subarray(i*0xb0,i*0xb0+24));
  return hash.digest('hex');
}
try {
  session = await frida.attach(pid);
  script = await session.createScript(code);
  let resolve, reject;
  const result = new Promise((yes,no)=>{resolve=yes;reject=no;});
  script.message.connect((message,data)=>{
    try {
      if (message.type==='error') throw Error(JSON.stringify(message));
      const event = {...message.payload};
      if (data) event.force_sha256 = forceDigest(data);
      events.push(event);
      if (event.kind==='complete') {completed=true;resolve();}
    } catch(error) {reject(error);}
  });
  timer = setTimeout(()=>reject(Error('Getter probe timeout')),15000);
  await script.load();
  await result;
} finally {
  clearTimeout(timer);
  try {if(script) await script.unload();} finally {if(session) await session.detach();}
}
if(!completed || events.filter(e=>e.kind==='getter_enter').length!==1 ||
   events.filter(e=>e.kind==='getter_leave').length!==1) throw Error('Incomplete getter probe');
const report={pid,source_sha256:expectedExe,tgm_sha256:expectedTgm,
  snapshot:snapshotPath,events};
fs.writeFileSync(outPath,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(report));
