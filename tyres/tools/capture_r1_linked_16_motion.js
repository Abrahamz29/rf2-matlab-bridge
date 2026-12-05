/* Fifth observer in the constructor-gated R1 bundle. Bounded reads only. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
const MAX_STEPS=16,POOL_BYTES=504*0x108;
let closed=false,ctor=false,owner=null,rt=false,step=0,wearStep=null;
let collisionCount=0,forceCount=0,gasCount=0,couplingCount=0,frameCount=0,serial=0,forceBefore=null,scratchReads=[],scratchPtr=null,scratchLeaveValue=null,forceEntryCaptured=false;
function stop(){for(const h of hooks)h.detach();}
function fail(e){if(closed)return;closed=true;send({kind:'failure',error:String(e),step});stop();}
function read(p,n){if(n<1||n>250000||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');
 return new Uint8Array(p.readByteArray(n));}
function packet(phase,entries,extra={}){
 if(serial>=192)throw Error('Motion packet ceiling');
 let size=0;const ranges=[],chunks=[];
 for(const [label,p,n] of entries){const raw=read(p,n);ranges.push({label,address:p.toString(),offset:size,size:n});
  chunks.push(raw);size+=n;}
 if(size>250000)throw Error('Motion byte ceiling');
 const raw=new Uint8Array(size);let offset=0;for(const c of chunks){raw.set(c,offset);offset+=c.length;}
 send({kind:'snapshot',phase,step,sequence:serial++,runtime:runtime.toString(),thread:owner,
  total_bytes:size,ranges,...extra},raw.buffer);
}
function bodyEntries(){return [['ring_body',runtime.add(0xe10),0x150],
 ['ring_force',runtime.add(0xe20),0x30],['ring_torque',runtime.add(0xf38),0x18],
 ['ring_coefficients',runtime.add(0x1050),0x30],
 ['coupling_coefficients',runtime.add(0x1370),0x60],
 ['sector_moments',runtime.add(0x400),0x300],
 ['ring_flags',runtime.add(0x13d0),0x38],
 ['damping_power',runtime.add(0x1408),8]];}
function poolEntries(){const p=runtime.add(0x708).readPointer(),a=runtime.add(0xd68).readU32();
 if(runtime.add(0x700).readU32()!==504||a>504)throw Error('Pool/active count');
 const rows=[['runtime_header',runtime,0x1408],['pool',p,POOL_BYTES]];
 if(a)rows.push(['active',runtime.add(0xd70).readPointer(),a*8]);
 const cap=runtime.add(0xdd0).readU16(),n=runtime.add(0xdd2).readU16();
 if(cap<1||cap>512||n>cap)throw Error('Cache count');
 rows.push(['cache_indices',runtime.add(0xdd8).readPointer(),cap*2]);
 rows.push(['cache_records',runtime.add(0xde0).readPointer(),cap*0x60]);
 return rows;}
function collisionEntries(){const rows=[['runtime_header',runtime,0x1408],
 ['pool',runtime.add(0x708).readPointer(),POOL_BYTES],
 ['segments',runtime.add(0xdf8).readPointer(),504*48]];
 const n=runtime.add(0xd68).readU32();if(n>504)throw Error('Collision active count');
 if(n)rows.push(['active',runtime.add(0xd70).readPointer(),n*8]);
 return rows;}
function thermalEntries(){return [['runtime_header',runtime,0x1408],
 ['pool',runtime.add(0x708).readPointer(),POOL_BYTES],
 ['left',runtime.add(0xd80).readPointer(),72*0x60],
 ['right',runtime.add(0xd88).readPointer(),72*0x60]];}
function positiveWear(before,after){let count=0,max=0;
 const a=new DataView(before.buffer,before.byteOffset,before.byteLength),
       b=new DataView(after.buffer,after.byteOffset,after.byteLength);
 for(let i=0;i<504;i++){const old=a.getFloat64(i*0x108+0x30,true),
  now=b.getFloat64(i*0x108+0x30,true),delta=old-now;
  if(Number.isFinite(delta)&&delta>0){count++;max=Math.max(max,delta);}}
 return {count,max};}
hooks.push(Interceptor.attach(base.add(0x9ae430),{
 onEnter(args){this.chosen=false;if(closed||ctor||!args[0].equals(runtime))return;
  try{const name=args[4].readUtf8String();
   if(name&&name.toLowerCase()===cfg.target_filename.toLowerCase()){
    owner=this.threadId;this.chosen=true;}}
  catch(e){fail(e);}},
 onLeave(){if(this.chosen&&!closed)ctor=true;}
}));
hooks.push(Interceptor.attach(base.add(0x9ac770),{
 onEnter(args){this.chosen=false;if(closed||!ctor||!args[0].equals(runtime))return;
  try{if(rt||this.threadId!==owner||++step>MAX_STEPS)throw Error('Runtime step bound');
   this.chosen=true;rt=true;collisionCount=0;forceCount=0;gasCount=0;couplingCount=0;frameCount=0;
   packet('runtime_enter',[['runtime_header',runtime,0x1408],...bodyEntries()],
    {arg7:args[6].toString()});}
  catch(e){fail(e);}},
 onLeave(){if(!this.chosen||closed)return;try{
   if(collisionCount!==1||forceCount!==1||gasCount!==1||couplingCount!==1||frameCount!==2)
    throw Error('Missing collision/force/gas/coupling/frame step');
   packet('runtime_leave',[['runtime_header',runtime,0x1408],...bodyEntries()]);rt=false;
   if(step===MAX_STEPS){
    closed=true;send({kind:'complete',runtime:runtime.toString(),thread:owner,
     result:'fixed_16_steps',
     runtime_steps:step,wear_step:wearStep,packets:serial});stop();}}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x98f150),{
 onEnter(args){this.chosen=false;if(closed||!rt||this.threadId!==owner||!args[0].equals(runtime))return;
  try{if(++collisionCount!==1||forceCount)throw Error('Collision call order');
   this.chosen=true;packet('collision_enter',collisionEntries());}
  catch(e){fail(e);}},
 onLeave(){if(!this.chosen||closed)return;try{packet('collision_leave',collisionEntries());}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x989870),{
 onEnter(args){this.chosen=false;if(closed||!rt||this.threadId!==owner||!args[0].equals(runtime))return;
  try{if(++forceCount!==1)throw Error('Force call count');this.chosen=true;
   scratchReads=[];scratchPtr=null;scratchLeaveValue=null;forceEntryCaptured=false;}
  catch(e){fail(e);}},
 onLeave(){if(!this.chosen||closed)return;try{
   if(!forceEntryCaptured||scratchPtr===null||scratchLeaveValue===null)
    throw Error('Missing post-prolog or pre-epilog scratch phase');
   const after=read(runtime.add(0x708).readPointer(),POOL_BYTES);
   const wear=positiveWear(forceBefore,after);if(wear.count&&wearStep===null)wearStep=step;
   packet('force_leave',poolEntries(),{positive_wear_cells:wear.count,max_removal_m:wear.max,
    first_positive_step:wearStep,scratch_j1_leave_value:scratchLeaveValue,
    scratch_j1_leave_slot:scratchPtr.toString(),scratch_reads:scratchReads});forceBefore=null;}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x989897),{
 onEnter(){if(closed||!rt||this.threadId!==owner||forceCount!==1)return;
  try{if(forceEntryCaptured)throw Error('Repeated post-prolog force entry');
   scratchPtr=this.context.rbp.sub(0x34);
   const pool=runtime.add(0x708).readPointer();forceBefore=read(pool,POOL_BYTES);
   const entries=poolEntries();
   if(step===1){const material=base.add(0x1da12c8).readPointer();
    if(material.isNull())throw Error('Missing terrain material base');
    entries.push(['terrain_material_0',material,0xf0],
                 ['terrain_material_1',material.add(0xf0),0xf0],
                 ['default_rgba',base.add(0x16468b0),4]);}
   entries.push(['scratch_j1_entry',scratchPtr,4]);
   packet('force_enter',entries,{material_base:base.add(0x1da12c8).readPointer().toString(),
    scratch_prolog_rva:'0x989897'});forceEntryCaptured=true;}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x98d4e3),{
 onEnter(){if(closed||!rt||this.threadId!==owner||forceCount!==1||
             !forceEntryCaptured)return;
  try{if(scratchLeaveValue!==null)throw Error('Repeated pre-epilog scratch read');
   scratchLeaveValue=scratchPtr.readS32();}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x98cbd1),{
 onEnter(){if(closed||!rt||this.threadId!==owner||forceCount!==1||!forceEntryCaptured)return;
  try{if(scratchReads.length>=512)throw Error('Removal scratch read bound');
   const pool=runtime.add(0x708).readPointer(),contact=this.context.rdi;
   const delta=contact.sub(pool).toInt32();
   if(delta<0||delta>=POOL_BYTES||delta%0x108)throw Error('Removal contact pointer');
   const rax=this.context.rax.toInt32(),j=this.context.r12.toInt32();
   if(rax<0||rax>1||j<0||j>1)throw Error('Removal scratch slot selector');
   const slot=this.context.rbp.add(rax*4-0x38);
   scratchReads.push({step,pool_index:delta/0x108,j,slot:slot.toString(),
    value:slot.readS32(),rax,entry_scratch:slot.equals(scratchPtr)});}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x9894d0),{
 onEnter(args){this.chosen=false;if(closed||!rt||this.threadId!==owner||!args[0].equals(runtime))return;
  try{if(++gasCount!==1||forceCount!==1||couplingCount)throw Error('Gas call order');
   this.chosen=true;packet('gas_enter',thermalEntries());}
  catch(e){fail(e);}},
 onLeave(){if(!this.chosen||closed)return;try{packet('gas_leave',thermalEntries());}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x988a30),{
 onEnter(args){this.chosen=false;if(closed||!rt||this.threadId!==owner||!args[0].equals(runtime))return;
  try{if(++couplingCount!==1||forceCount!==1||gasCount!==1)throw Error('Coupling order');
   this.chosen=true;this.body=args[2];const rows=bodyEntries();
   if(!this.body.isNull())rows.push(['coupled_body',this.body,0x150]);
   packet('coupling_enter',rows,{coupled_body:this.body.toString()});}
  catch(e){fail(e);}},
 onLeave(){if(!this.chosen||closed)return;try{const rows=bodyEntries();
   if(!this.body.isNull())rows.push(['coupled_body',this.body,0x150]);
   packet('coupling_leave',rows,{coupled_body:this.body.toString()});}
  catch(e){fail(e);}}
}));
for(const [phase,rva] of [['frame_enter',0x9acd39],['frame_leave',0x9ad088]])
 hooks.push(Interceptor.attach(base.add(rva),{onEnter(){
  if(closed||!rt||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
  try{if(++frameCount>(phase==='frame_enter'?1:2))throw Error('Frame call order');
   const acceleration=this.context.rbp.add(0x7f).readPointer();
   if(acceleration.isNull())throw Error('External acceleration pointer');
   packet(phase,[['external_acceleration',acceleration,24],...bodyEntries()],
    {frame:this.context.rbp.toString(),acceleration:acceleration.toString()});}
  catch(e){fail(e);}}}));
send({kind:'armed',runtime:runtime.toString(),max_steps:MAX_STEPS,
 stop:'exactly 16 complete runtime steps; scratch read observer bounded'});
