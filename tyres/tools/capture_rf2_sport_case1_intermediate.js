/* Read-only same-invocation Sport225 structural Case-1 intermediate packets. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const stateBytes=cfg.nodes*cfg.layers*cfg.sections*0xb0;
const selected=new Set(cfg.counters),last=cfg.counters[cfg.counters.length-1];
const longPlan=cfg.counters.join(',')==='1999,3999,9999,17999,19998,19999';
const latePlan=cfg.counters.join(',')==='9999,10000,10099,10999,11999,13999,15999,17999';
const bulkCellSize=0xbf8,bulkCellsPerSection=cfg.nodes-1;
const bulkSections=[0,1,cfg.sections-1],bulkBytes=bulkSections.length*bulkCellsPerSection*bulkCellSize;
const hooks=[];let done=false,case0Done=false,case0Thread=null,case0Counter=null,case1Inside=false;
let activeForce=null,forceCalls=[],getterCalls=[],getterCount=0,state0=null,profile0=null,ordinal=0;
let displayExpansions=[];
function stop(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});stop();}
function read(p,n){if(n<1||n>2400000||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Pointer bound');return p.readByteArray(n);}
function hex(p,n){return Array.from(new Uint8Array(read(p,n)),x=>x.toString(16).padStart(2,'0')).join('');}
function scheduler(){const p=base.add(0x4d1bfb0);return {counter:p.add(0x18).readU32(),
 stagnant:p.add(0x20).readU32(),previous_mean:p.readDouble(),
 previous_previous_mean:p.add(8).readDouble(),reference_mean:p.add(16).readDouble()};}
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
 let cells=null;
 if(latePlan&&kind==='case1_intermediate'){
  cells=qsa.add(0x168).readPointer();const end=qsa.add(0x170).readPointer();
  if(cells.isNull()||end.sub(cells).compare(ptr(cfg.sections*bulkCellsPerSection*bulkCellSize))!==0)
   throw Error('Case-1 bulk allocation changed');
  const bulk=new Uint8Array(bulkBytes);let at=0;
  for(const section of bulkSections)for(let cell=0;cell<bulkCellsPerSection;cell++){
   const offset=(section*bulkCellsPerSection+cell)*bulkCellSize;
   bulk.set(new Uint8Array(read(cells.add(offset),bulkCellSize)),at);at+=bulkCellSize;}
  rows.push({label:'selected_bulk',address:cells.toString(),offset:total,size:bulkBytes,
   bytes:bulk.buffer});total+=bulkBytes;
 }
 if(total>3000000)throw Error('Case-1 packet budget');
 const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 send({kind,test_id:1,step:counter,counter,phase,thread:this.threadId,
  qsa:qsa.toString(),controller:controller.toString(),state_begin:state.toString(),
  profile_begin:profile0.toString(),force_calls:forceCalls,
  ui_getter_calls:getterCalls,ui_getter_count:getterCount,
  cells_begin:cells?cells.toString():null,selected_sections:cells?bulkSections:null,
  cell_size:cells?bulkCellSize:null,cells_per_section:cells?bulkCellsPerSection:null,
  display_counter:controller.add(0x169c).readU32(),total_bytes:total,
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
  display_counter:controller.add(0x169c).readU32(),
  total_bytes:total,ranges:rows.map(({bytes,...row})=>row)},raw.buffer);
}
for(const [name,rva,signature] of [['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157']])
 if(hex(base.add(rva),signature.length/2)!==signature)throw Error(name+' signature');
if(hex(base.add(0xb7280),14)!==cfg.axis_force_prologue||
 !(longPlan||latePlan||cfg.counters.join(',')==='1999,2999,3998,3999'))
 throw Error('Case-1 hook plan/signature');
if(!qsa.equals(controller.add(0x16a8))||controller.add(0x23a4).readU8()!==0||
 qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
 qsa.add(0xb40).readU32()!==cfg.nodes)throw Error('Require virgin idle controller');
const compact=qsa.add(0xb48).readPointer();
if(compact.isNull()||hex(compact,cfg.compact_hex.length/2)!==cfg.compact_hex)
 throw Error('Sport compact lookup changed');
hooks.push(Interceptor.attach(base.add(0x7e7a50),{
 onEnter(args){if(done||!args[1].equals(controller)||
   controller.add(0x23a4).readU8()!==1)return;
  const id=qsa.add(0x258).readU32();if(id!==0&&id!==1)return;
  try{getterCount++;
   if(getterCalls.length<128)getterCalls.push({index:getterCalls.length,test_id:id,
    step:qsa.add(4).readU32(),thread:this.threadId});}
  catch(e){fail(e);}
 }
}));
hooks.push(Interceptor.attach(base.add(0x9a4850),{
 onEnter(args){this.selected=false;if(done||!case0Done||!args[0].equals(qsa)||
    qsa.add(0x258).readU32()!==1)return;
  try{const step=qsa.add(4).readU32();
   if((longPlan||latePlan)?!selected.has(step):step!==3999)return;
   this.selected=true;this.event={step,thread:this.threadId,
    display_counter:controller.add(0x169c).readU32(),
    mode_before:qsa.readU8(),return_rva:this.returnAddress.sub(base).toString()};}
  catch(e){fail(e);}},
 onLeave(){if(!this.selected||done)return;
  try{if(displayExpansions.length>=8)throw Error('Expansion call bound');
   this.event.mode_after=qsa.readU8();displayExpansions.push(this.event);}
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
    if(cfg.required_case0_steps&&completed+1!==cfg.required_case0_steps)
     throw Error('Case-0 branch mismatch');
    case0Done=true;case0Thread=this.threadId;case0Counter=s.counter;
    case0Packet.call(this,completed,s);}
   if(this.id===1){case1Inside=false;if(!done&&ret.toUInt32()===1)
    throw Error('Case-1 completed before intermediate capture');}}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0xb7280),{
 onEnter(args){this.selected=false;if(done||!case0Done||activeForce!==null||
    qsa.add(0x258).readU32()!==1||qsa.add(4).readU32()!==0xffffffff||
    !args[0].equals(qsa))return;
  try{if(forceCalls.length>=8)throw Error('Pre-step force-call bound');
   gate(1,0xffffffff);const item={index:forceCalls.length,thread:this.threadId,
    return_rva:this.returnAddress.sub(base).toString(),refresh:args[2].toUInt32(),
    pressure:qsa.add(0x48).readDouble()};
   if(item.refresh!==0)throw Error('Unexpected pre-step rotation refresh');
   activeForce=item;this.selected=true;}
  catch(e){fail(e);}},
 onLeave(){if(!this.selected||done)return;
  try{if(activeForce===null||activeForce.thread!==this.threadId)
      throw Error('Force-call thread/order');
   forceCalls.push(activeForce);activeForce=null;}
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
    if(cfg.required_entry_display_counter&&
       controller.add(0x169c).readU32()!==cfg.required_entry_display_counter)
      throw Error('Case-1 display phase mismatch');
    packet.call(this,'case1_entry',0xffffffff,'entry');}
   if(selected.has(ordinal-1))packet.call(this,'case1_intermediate',ordinal-1,'scheduled');
   if(ordinal===last+1){done=true;send({kind:'complete',test_id:1,
     thread:this.threadId,force_call_count:forceCalls.length,qsa:qsa.toString(),
     steps_seen:ordinal,getter_count:getterCount,counters:cfg.counters,
     display_expansions:displayExpansions});stop();return;}
   this.selected=true;}
  catch(e){fail(e);}},
 onLeave(){if(!this.selected||done)return;
  try{if(qsa.add(4).readU32()!==ordinal)throw Error('Case-1 post-step counter');
   if(selected.has(ordinal))packet.call(this,'case1_intermediate',ordinal,'exit');
   ordinal++;if(ordinal>last+1)throw Error('Case-1 step scan bound');}
  catch(e){fail(e);}}
}));
send({kind:'armed',qsa:qsa.toString(),target:'case1_intermediate',
 counters:cfg.counters,max_steps:last+2,max_pre_step_force_calls:8});
