/* Read-only same-invocation Sport225 Case-1 first display-boundary packets. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const stateBytes=cfg.nodes*cfg.layers*cfg.sections*0xb0;
const selected=new Set(cfg.counters),last=cfg.counters[cfg.counters.length-1];
const hooks=[];let done=false,case0Done=false,case0Thread=null,case0Counter=null,case1Inside=false;
let activeForce=null,forceCalls=[],getterCalls=[],getterCount=0,state0=null,profile0=null,ordinal=0;
let forceBoundaryCount=0,getterForceCount=0,inIntegration=false,activeGetter=null;
function stop(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});stop();}
function read(p,n){if(n<1||n>2400000||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Pointer bound');return p.readByteArray(n);}
function hex(p,n){return Array.from(new Uint8Array(read(p,n)),x=>x.toString(16).padStart(2,'0')).join('');}
function scheduler(){const p=base.add(0x4d1bfb0);return {counter:p.add(0x18).readU32(),
 stagnant:p.add(0x20).readU32(),previous_mean:p.readDouble(),
 previous_previous_mean:p.add(8).readDouble(),reference_mean:p.add(16).readDouble()};}
function forceVectors(state){
 const count=cfg.nodes*cfg.layers*3,active=cfg.nodes*cfg.layers;
 const first=new Uint8Array(read(state,active*2*0xb0));
 const lastIndex=cfg.nodes*cfg.layers*cfg.sections-active;
 const last=new Uint8Array(read(state.add(lastIndex*0xb0),active*0xb0));
 const out=new Uint8Array(count*24);
 for(let i=0;i<count;i++){
  const section=i<active*2?first:last;
  const index=i<active*2?i:i-active*2;
  out.set(section.subarray(index*0xb0,index*0xb0+24),i*24);
 }
 return out;
}
function gate(id,counter){
 const checks=[
  ['qsa_pointer',qsa.equals(controller.add(0x16a8)),true],
  ['controller_vtable',controller.readPointer().equals(base.add(0xf9ba58)),true],
  ['controller_running',controller.add(0x23a4).readU8(),1],
  ['qsa_mode',qsa.readU8(),1],
  ['fixed_pressure',qsa.add(0x40).readU8(),1],
  ['test_id',qsa.add(0x258).readU32(),id],
  ['step_counter',qsa.add(4).readU32(),counter],
  ['layers',qsa.add(0x118).readU32(),cfg.layers],
  ['sections',qsa.add(0x11c).readU32(),cfg.sections],
  ['nodes',qsa.add(0xb40).readU32(),cfg.nodes],
  ['pressure',qsa.add(0x48).readDouble(),cfg.axes[0]+101325],
  ['temperature',qsa.add(0x60).readDouble(),cfg.axes[1]],
  ['rotation_squared',qsa.add(0x68).readDouble(),cfg.axes[2]]];
 const failed=checks.find(([name,actual,expected])=>actual!==expected);
 if(failed)throw Error('Sport structural condition '+JSON.stringify({
  target:{id,counter},field:failed[0],actual:failed[1],expected:failed[2]}));
 const state=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(state.isNull()||end.sub(state).compare(ptr(stateBytes))!==0||profile.isNull()||
    profileEnd.sub(profile).compare(ptr(cfg.nodes*0x2d0))!==0||
    state0!==null&&!state.equals(state0)||profile0!==null&&!profile.equals(profile0))
   throw Error('Structural allocation changed');
 state0=state;profile0=profile;return state;
}
function packet(kind,counter,phase){const state=gate(1,counter);
 const entries=[[qsa,0x2a0,'qsa_header'],[base.add(0x4d1bfb0),0x30,'scheduler_globals'],
  [state,stateBytes,'states']];let total=0;const rows=[];
 for(const [p,size,label] of entries){const b=read(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes:b});total+=size;}
 const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 send({kind,test_id:1,step:counter,counter,phase,thread:this.threadId,
  qsa:qsa.toString(),controller:controller.toString(),state_begin:state.toString(),
  profile_begin:profile0.toString(),force_calls:forceCalls,
  ui_getter_calls:getterCalls,ui_getter_count:getterCount,total_bytes:total,
  ranges:rows.map(({bytes,...row})=>row)},raw.buffer);
}
function case0Packet(step,schedulerState){const state=gate(0,step);
 const entries=[[qsa,0x2a0,'qsa_header'],[base.add(0x4d1bfb0),0x30,'scheduler_globals'],
  [state,stateBytes,'states']];let total=0;const rows=[];
 for(const [p,size,label] of entries){const b=read(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes:b});total+=size;}
 const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 send({kind:'case0_success',test_id:0,thread:this.threadId,step,
  scheduler:schedulerState,qsa:qsa.toString(),controller:controller.toString(),
  state_begin:state.toString(),profile_begin:profile0.toString(),
  ui_getter_calls:getterCalls.slice(),
  total_bytes:total,ranges:rows.map(({bytes,...row})=>row)},raw.buffer);
}
for(const [name,rva,signature] of [['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157'],
 ['getter',0x7e7a50,'40534883ec20488bd9488d8aa816'],
 ['metric',0x9a44c0,'40534883ec6048897c24584c8974']])
 if(hex(base.add(rva),signature.length/2)!==signature)throw Error(name+' signature');
if(hex(base.add(0xb7280),14)!==cfg.axis_force_prologue||
 cfg.counters.join(',')!=='998,999,1000')throw Error('Case-1 hook plan/signature');
if(!qsa.equals(controller.add(0x16a8))||controller.add(0x23a4).readU8()!==0||
 qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
 qsa.add(0xb40).readU32()!==cfg.nodes)throw Error('Require virgin idle controller');
const compact=qsa.add(0xb48).readPointer();
if(compact.isNull()||hex(compact,cfg.compact_hex.length/2)!==cfg.compact_hex)
 throw Error('Sport compact lookup changed');
hooks.push(Interceptor.attach(base.add(0x7e7a50),{
 onEnter(args){this.boundaryGetter=false;if(done||!args[1].equals(controller)||
   controller.add(0x23a4).readU8()!==1)return;
  const id=qsa.add(0x258).readU32();if(id!==0&&id!==1)return;
  try{getterCount++;
   if(getterCalls.length<128)getterCalls.push({index:getterCalls.length,test_id:id,
    step:qsa.add(4).readU32(),thread:this.threadId});
   if(id===1&&qsa.add(4).readU32()===999&&!case1Inside){
    if(activeGetter!==null||this.threadId!==case0Thread)
     throw Error('Case-1 boundary getter reentry/thread');
    gate(1,999);
    activeGetter={index:getterCount-1,thread:this.threadId,step:999};
    this.boundaryGetter=true;
   }}
  catch(e){fail(e);}
 },
 onLeave(){if(!this.boundaryGetter||done)return;
  try{if(activeGetter===null||activeGetter.thread!==this.threadId)
    throw Error('Case-1 boundary getter exit order');
   activeGetter=null;}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){this.id=null;if(done||!args[0].equals(qsa))return;
  const id=args[1].toUInt32();if(id===0||id===1)this.id=id;
  if(id===1){if(!case0Done||case1Inside)fail(Error('Case-1 order/reentry'));
   else case1Inside=true;}},
 onLeave(ret){if(done||this.id===null)return;
  try{if(this.id===0&&ret.toUInt32()===1){
    if(case0Done)throw Error('Duplicate Case-0 completion');
    const completed=qsa.add(4).readU32();gate(0,completed);
    const s=scheduler();if(completed<999||completed>99999||
       (completed+1)%1000!==0||s.counter!==completed+1)
     throw Error('Case-0 completion/global counter');
    case0Done=true;case0Thread=this.threadId;case0Counter=s.counter;
    case0Packet.call(this,completed,s);}
   if(this.id===1){case1Inside=false;if(!done&&ret.toUInt32()===1)
    throw Error('Case-1 completed before early-step capture');}}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0xb7280),{
 onEnter(args){this.preselected=false;this.boundary=null;
  if(done||!case0Done||!args[0].equals(qsa)||
     qsa.add(0x258).readU32()!==1)return;
  const step=qsa.add(4).readU32();
  try{
   if(step===0xffffffff){
    if(activeForce!==null||forceCalls.length>=8)throw Error('Pre-step force-call bound');
    gate(1,0xffffffff);const item={index:forceCalls.length,thread:this.threadId,
     return_rva:this.returnAddress.sub(base).toString(),refresh:args[2].toUInt32(),
     pressure:qsa.add(0x48).readDouble()};
    if(item.refresh!==0)throw Error('Unexpected pre-step rotation refresh');
    activeForce=item;this.preselected=true;
   }else if(step>=997&&step<=1001&&(case1Inside||activeGetter!==null)){
    if(this.threadId!==case0Thread||forceBoundaryCount>=16)
      throw Error('Force-boundary thread/count');
    if(activeGetter!==null&&(step!==999||case1Inside||
       this.threadId!==activeGetter.thread))
      throw Error('Force-boundary getter scope');
    const state=gate(1,step);
    this.boundary={kind:'case1_force_boundary',event_index:forceBoundaryCount++,
     test_id:1,step,thread:this.threadId,qsa:qsa.toString(),
     controller:controller.toString(),return_rva:this.returnAddress.sub(base).toString(),
     refresh:args[2].toUInt32(),in_integration:inIntegration,
     in_getter:activeGetter!==null,
     getter_index:activeGetter===null?null:activeGetter.index,
     ui_getter_count:getterCount,before:forceVectors(state)};
    if(activeGetter!==null)getterForceCount++;
   }
  }
  catch(e){fail(e);}},
 onLeave(){if(done)return;
  try{
   if(this.preselected){
    if(activeForce===null||activeForce.thread!==this.threadId)
     throw Error('Force-call thread/order');
    forceCalls.push(activeForce);activeForce=null;
   }
   if(this.boundary!==null){
    const item=this.boundary,after=forceVectors(gate(1,item.step));
    const raw=new Uint8Array(item.before.length+after.length);
    raw.set(item.before,0);raw.set(after,item.before.length);
    delete item.before;item.total_bytes=raw.length;
    send(item,raw.buffer);
   }
  }
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){this.selected=false;if(done||!case0Done||!case1Inside||!args[0].equals(qsa)||
  qsa.add(0x258).readU32()!==1)return;
  try{if(activeForce!==null||this.threadId!==case0Thread||
      args[1].toUInt32()!==1||!this.returnAddress.equals(base.add(0x9a09bc))||
      ordinal>last+1||qsa.add(4).readU32()!==((ordinal-1)>>>0))
     throw Error('Case-1 integration callsite/thread/sequence');
   gate(1,(ordinal-1)>>>0);
   if(ordinal===0){const s=scheduler();if(s.counter!==case0Counter)
      throw Error('Case-1 scheduler not carried');
    packet.call(this,'case1_entry',0xffffffff,'entry');}
   if(selected.has(ordinal-1))packet.call(this,'case1_first_display',ordinal-1,'scheduled');
   if(ordinal===last+1){done=true;send({kind:'complete',test_id:1,
     thread:this.threadId,force_call_count:forceCalls.length,qsa:qsa.toString(),
     steps_seen:ordinal,getter_count:getterCount,
     force_boundary_count:forceBoundaryCount,
     getter_force_count:getterForceCount,counters:cfg.counters});stop();return;}
   inIntegration=true;this.selected=true;}
  catch(e){fail(e);}},
 onLeave(){if(!this.selected||done)return;
  try{if(qsa.add(4).readU32()!==ordinal)throw Error('Case-1 post-step counter');
   if(selected.has(ordinal))packet.call(this,'case1_first_display',ordinal,'exit');
   inIntegration=false;
   ordinal++;if(ordinal>last+1)throw Error('Case-1 step scan bound');}
  catch(e){fail(e);}}
}));
send({kind:'armed',qsa:qsa.toString(),target:'case1_first_display_getter',
 counters:cfg.counters,max_steps:last+2,max_pre_step_force_calls:8});
