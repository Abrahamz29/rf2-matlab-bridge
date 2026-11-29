/* Preparation only. Host must source/profile-gate CONFIG runtime/base and
 * persist every message; no runner/attachment is provided by this file. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
let owner=null,callerDepth=0,closed=false,frameOpen=false,serial=0;
function stop(){for(const h of hooks)h.detach();}
function fail(e){closed=true;send({kind:'failure',error:String(e)});stop();}
function barrier(phase,edge,thread){
 const ranges=[];let total=0;
 function add(off,size,label){const address=runtime.add(off);const bytes=address.readByteArray(size);ranges.push({address:address.toString(),offset:total,size,label,bytes});total+=size;}
 // Bounded persistent observables only. This is NOT full contact replay data.
 add(0x400,0x300,'eight sector records');add(0xe18,0xd0,'mass force velocity position tensor orientation');
 add(0xee8,4,'rotation counter');add(0xef0,0x78,'omega momentum torque inertia');
 add(0x12b0,0x48,'gas load diagnostics');add(0x13d2,1,'integration flag');
 const raw=new Uint8Array(total);for(const r of ranges)raw.set(new Uint8Array(r.bytes),r.offset);
 send({kind:'barrier',sequence:serial++,phase,edge,thread,runtime:runtime.toString(),total_bytes:total,
       ranges:ranges.map(({bytes,...r})=>r)},raw.buffer);
}
hooks.push(Interceptor.attach(base.add(0x9ac770),{
 onEnter(args){this.chosen=false;if(closed||!args[0].equals(runtime))return;
  if(owner!==null){fail('Nested matching caller invocation');return;}
  owner=this.threadId;callerDepth=1;this.chosen=true;
  try{if(runtime.add(0x13d2).readU8()===0)throw Error('Enabled integration required');barrier('caller','enter',owner);}catch(e){fail(e);}
 },
 onLeave(){if(!this.chosen||closed)return;try{if(frameOpen)throw Error('Unclosed frame');barrier('caller','leave',owner);closed=true;send({kind:'complete'});}catch(e){fail(e);}finally{callerDepth=0;stop();}}
}));
for(const [phase,rva] of [['collision',0x98f150],['sector',0x98d510],['contacts',0x989870],['gas',0x9894d0],['coupling',0x988a30]]){
 hooks.push(Interceptor.attach(base.add(rva),{
  onEnter(args){this.chosen=!closed&&callerDepth===1&&this.threadId===owner&&args[0].equals(runtime);if(!this.chosen)return;try{barrier(phase,'enter',owner,args);}catch(e){fail(e);}},
  onLeave(){if(!this.chosen||closed)return;try{barrier(phase,'leave',owner);}catch(e){fail(e);}}
 }));
}
for(const [edge,rva] of [['enter',0x9acd39],['leave',0x9ad088]]){
 hooks.push(Interceptor.attach(base.add(rva),{onEnter(){
  if(closed||callerDepth!==1||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
  try{frameOpen=edge==='enter';barrier('frame',edge,owner,null,this.context);}catch(e){fail(e);}
 }}));
}
send({kind:'armed',runtime:runtime.toString(),scope:'same-invocation phase barriers; prepared only'});
