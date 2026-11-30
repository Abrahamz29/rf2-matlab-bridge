/* Read-only, same-call 9ac770 entry -> 98f150 collision-entry R1 oracle. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
let phase=0,owner=null,caller=null,finished=false;
function detach(){for(const hook of hooks)try{hook.detach();}catch(_){}}
function fail(error){if(finished)return;finished=true;send({kind:'failure',error:String(error)});detach();}
function read(address,size){
 if(size!==0x1408||address.compare(ptr('0x10000'))<0||
    address.add(size).compare(ptr('0x800000000000'))>=0)throw Error('Runtime packet bound');
 return new Uint8Array(address.readByteArray(size));
}
for(const item of cfg.signatures){
 const actual=Array.from(new Uint8Array(base.add(item.rva).readByteArray(item.hex.length/2)),
                         x=>x.toString(16).padStart(2,'0')).join('');
 if(actual!==item.hex)throw Error('Code signature mismatch at '+item.rva);
}
function snapshot(name){
 const raw=read(runtime,0x1408);
 send({kind:'snapshot',phase:name,runtime:runtime.toString(),thread:owner,
       caller_return:caller.toString(),address:runtime.toString(),total_bytes:raw.length},raw.buffer);
}
hooks.push(Interceptor.attach(base.add(0x9ac770),{
 onEnter(args){this.selected=false;
  if(finished||!args[0].equals(runtime)||!this.returnAddress.equals(base.add(0x7dcff0)))return;
  try{
   if(phase!==0)throw Error('Repeated selected caller');
   owner=this.threadId;caller=this.returnAddress;phase=1;this.selected=true;
   snapshot('entry');
  }catch(error){fail(error);}
 },
 onLeave(){if(this.selected&&!finished)fail('Caller returned before collision entry');}
}));
hooks.push(Interceptor.attach(base.add(0x98f150),{onEnter(args){
 if(finished||phase!==1||this.threadId!==owner||!args[0].equals(runtime))return;
 try{
  if(!this.returnAddress.equals(base.add(0x9acbdb)))throw Error('Collision callsite changed');
  snapshot('collision');phase=2;finished=true;
  send({kind:'complete',runtime:runtime.toString(),thread:owner,
        caller_return:caller.toString()});detach();
 }catch(error){fail(error);}
}}));
send({kind:'armed',runtime:runtime.toString()});
