/* One read-only session: case-0 first steps, structural IDs 0-2, case-5 stages/end. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const stateBytes=cfg.nodes*cfg.layers*cfg.sections*0xb0;
const phases=['start','counter0_exit','counter0_scheduled','counter3_exit','counter3_scheduled','counter32_exit','counter32_scheduled'];
let inside=false,thread=null,ordinal=0,done=false,schedulerDone=false,stage=0,state0=null,profile0=null;
let earlyCompleted=0,earlyThread=null;
const firstPhases=['case0_start','case0_counter0_exit','case0_counter0_scheduled',
 'case0_counter3_exit','case0_counter3_scheduled'];
let case0Inside=false,case0Ordinal=0,case0Stage=0,case0Done=false;
let case0Thread=null,case0State=null,case0Profile=null;
const hooks=[];
function bytes(p,n){if(n<=0||n>2400000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Pointer bound');return p.readByteArray(n);}
function hex(p,n){return Array.from(new Uint8Array(bytes(p,n)),x=>x.toString(16).padStart(2,'0')).join('');}
function stop(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e),ordinal,stage});stop();}
function gate(){
 if(!qsa.equals(controller.add(0x16a8))||!controller.readPointer().equals(base.add(0xf9ba58))||
    controller.add(0x23a4).readU8()!==1||qsa.readU8()!==0||qsa.add(0x40).readU8()!==1||
    qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
    qsa.add(0xb40).readU32()!==cfg.nodes||qsa.add(0x258).readU32()!==5)
  throw Error('Sport case-5 identity');
 for(let i=0;i<3;i++){const b=qsa.add([0xac8,0xaf0,0xb18][i]).readPointer();
  if(b.isNull()||qsa.add([0xad0,0xaf8,0xb20][i]).readPointer().sub(b).compare(ptr(16))!==0||b.readDouble()!==cfg.axes[i])
   throw Error('Sport one-point axis');}
 const state=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(state.isNull()||end.sub(state).compare(ptr(stateBytes))!==0||profile.isNull()||
    profileEnd.sub(profile).compare(ptr(cfg.nodes*0x2d0))!==0||
    state0!==null&&!state.equals(state0)||profile0!==null&&!profile.equals(profile0))
  throw Error('Sport state/profile allocation');
 state0=state;profile0=profile;return state;
}
function case0Packet(phase,counter){
 if(phase!==firstPhases[case0Stage]||case0Thread===null||
    !qsa.equals(controller.add(0x16a8))||!controller.readPointer().equals(base.add(0xf9ba58))||
    controller.add(0x23a4).readU8()!==1||qsa.readU8()!==1||
    qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
    qsa.add(0xb40).readU32()!==cfg.nodes||qsa.add(0x258).readU32()!==0||
    qsa.add(4).readU32()!==counter||qsa.add(0x48).readDouble()!==cfg.axes[0]+101325||
    qsa.add(0x60).readDouble()!==cfg.axes[1]||qsa.add(0x68).readDouble()!==0)
  throw Error('Case-0 first-step identity');
 const state=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(state.isNull()||end.sub(state).compare(ptr(stateBytes))!==0||profile.isNull()||
    profileEnd.sub(profile).compare(ptr(cfg.nodes*0x2d0))!==0||
    case0State!==null&&!state.equals(case0State)||
    case0Profile!==null&&!profile.equals(case0Profile))
  throw Error('Case-0 first-step allocation');
 case0State=state;case0Profile=profile;
 const entries=[[qsa,0x2a0,'qsa_header'],[base.add(0x4d1bfb0),0x30,'scheduler_globals'],
  [state,stateBytes,'states']];
 let total=0;const rows=[];for(const [p,size,label] of entries){const b=bytes(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes:b});total+=size;}
 const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 send({kind:'case0_stage',phase,counter,test_id:0,thread:case0Thread,qsa:qsa.toString(),
  controller:controller.toString(),state_begin:state.toString(),profile_begin:profile.toString(),
  total_bytes:total,ranges:rows.map(({bytes,...row})=>row)},raw.buffer);case0Stage++;
}
function earlyPacket(id,tid){
 if(id!==earlyCompleted||id>2||schedulerDone||stage!==0||!case0Done||
    case0Stage!==firstPhases.length)throw Error('Structural case order');
 if(id===0&&tid!==case0Thread)throw Error('Case-0 success thread changed');
 if(earlyThread!==null&&earlyThread!==tid)throw Error('Structural caller thread changed');
 if(!qsa.equals(controller.add(0x16a8))||!controller.readPointer().equals(base.add(0xf9ba58))||
    controller.add(0x23a4).readU8()!==1||qsa.readU8()>1||qsa.add(0x40).readU8()!==1||
    qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
    qsa.add(0xb40).readU32()!==cfg.nodes||qsa.add(0x258).readU32()!==id)
  throw Error('Sport structural condition');
 for(let i=0;i<3;i++){const b=qsa.add([0xac8,0xaf0,0xb18][i]).readPointer();
  if(b.isNull()||qsa.add([0xad0,0xaf8,0xb20][i]).readPointer().sub(b).compare(ptr(16))!==0||b.readDouble()!==cfg.axes[i])
   throw Error('Sport structural axes');}
 const state=qsa.add(0x150).readPointer(),stateEnd=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 const profileBytes=cfg.nodes*0x2d0,stride=(24+4*cfg.nodes)*8;
 if(state.isNull()||stateEnd.sub(state).compare(ptr(stateBytes))!==0||
    profile.isNull()||profileEnd.sub(profile).compare(ptr(profileBytes))!==0)
  throw Error('Sport structural vector length');
 const lookup=qsa.add(0xb48).readPointer();if(lookup.isNull())throw Error('Missing lookup');
 const entries=[[qsa,0x3d8,'qsa_matrix_header'],[qsa.add(0xa88),8,'total_mass'],
  [state,stateBytes,'states'],[profile,profileBytes,'profile'],
  [lookup,stride,'lookup_record'],[base.add(0x4d1bfb0),0x28,'scheduler_globals']];
 let total=0;const rows=[];for(const [p,size,label] of entries){const b=bytes(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes:b});total+=size;}
 if(total>2400000)throw Error('Structural packet budget');
 const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 earlyThread=tid;earlyCompleted++;
 send({kind:'early',test_id:id,return_value:1,thread:tid,qsa:qsa.toString(),controller:controller.toString(),
       state_begin:state.toString(),profile_begin:profile.toString(),lookup_base:lookup.toString(),
       step:qsa.add(4).readU32(),axisymmetric:qsa.readU8()===1,total_bytes:total,
       ranges:rows.map(({bytes,...row})=>row)},raw.buffer);
}
function packet(phase,counter){
 const state=gate();if(qsa.add(4).readU32()!==counter)throw Error('Native counter boundary');
 const entries=[[qsa,0x2a0,'qsa_header'],[base.add(0x4d1bfb0),0x30,'scheduler_globals'],[state,stateBytes,'states']];
 let total=0;const rows=[];for(const [p,size,label] of entries){const b=bytes(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes:b});total+=size;}
 const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 send({kind:'stage',phase,counter,test_id:5,thread,qsa:qsa.toString(),controller:controller.toString(),
       state_begin:state.toString(),profile_begin:profile0.toString(),total_bytes:total,
       ranges:rows.map(({bytes,...row})=>row)},raw.buffer);stage++;
}
function successPacket(){
 if(!schedulerDone||thread===null||stage!==phases.length)throw Error('Scheduler checkpoints incomplete');
 const state=gate(),step=qsa.add(4).readU32();
 if(step<33||step>1000000)throw Error('ID5 completion counter');
 const records=qsa.add(0x3d8).readPointer(),recEnd=qsa.add(0x3e0).readPointer();
 if(records.isNull()||recEnd.sub(records).compare(ptr(10*0xb8))<0||
    records.add(0x80).readU8()!==1)throw Error('Successful raw record unavailable');
 const samples=records.add(0xa0).readPointer(),sampleEnd=records.add(0xa8).readPointer();
 const sampleBytes=cfg.nodes*13*0x20;
 if(samples.isNull()||sampleEnd.sub(samples).compare(ptr(sampleBytes))!==0)
  throw Error('Raw sample vector changed');
 const entries=[[qsa,0x400,'qsa_header'],[state,stateBytes,'full_state'],
   [base.add(0x4d1bfb0),0x28,'scheduler_globals'],
   [records,0xb8,'record_header'],[samples,sampleBytes,'record_samples']];
 let total=0;const rows=[];for(const [p,size,label] of entries){const b=bytes(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes:b});total+=size;}
 const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 send({kind:'success',test_id:5,thread,qsa:qsa.toString(),controller:controller.toString(),
       step,nodes:cfg.nodes,sections:cfg.sections,state_begin:state.toString(),
       profile_begin:profile0.toString(),total_bytes:total,
       ranges:rows.map(({bytes,...row})=>row)},raw.buffer);
}
for(const [name,rva,signature] of [['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157']])
 if(hex(base.add(rva),signature.length/2)!==signature)throw Error(name+' code signature changed');
if(!qsa.equals(controller.add(0x16a8))||controller.add(0x23a4).readU8()!==0||
   qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
   qsa.add(0xb40).readU32()!==cfg.nodes)throw Error('Require idle Sport controller');
const compact=qsa.add(0xb48).readPointer();
if(compact.isNull()||hex(compact,cfg.compact_hex.length/2)!==cfg.compact_hex)throw Error('Source lookup changed');
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){this.selected=false;this.early=false;
  if(done||!args[0].equals(qsa))return;
  const id=args[1].toUInt32();
  if(id<=2){this.early=true;this.earlyId=id;
   if(id===0){if(case0Inside)fail(Error('Case-0 reentry'));else case0Inside=true;}
   return;}
  if(id!==5)return;
  this.selected=true;
  if(earlyCompleted!==3||inside||thread!==null&&thread!==this.threadId)
   fail(Error('Case-5 order/thread/reentry'));
  else inside=true;},
 onLeave(ret){if(done)return;
  try{if(this.early){
       if(this.earlyId===0)case0Inside=false;
       if(ret.toUInt32()===1)earlyPacket(this.earlyId,this.threadId);return;}
      if(!this.selected)return;inside=false;
      if((ret.toUInt32()&0xff)!==1)return;
      if(this.threadId!==thread)throw Error('ID5 success thread changed');
      successPacket();done=true;stop();}
  catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){this.selected=false;this.case0Selected=false;
  if(done||!args[0].equals(qsa))return;
  if(case0Inside&&!case0Done){
   try{
    if(args[1].toUInt32()!==1||!this.returnAddress.equals(base.add(0x9a09bc))||
       case0Thread!==null&&this.threadId!==case0Thread||case0Ordinal>4)
      throw Error('Case-0 step callsite/thread/bound');
    const prior=case0Ordinal===0?0xffffffff:case0Ordinal-1;
    if(qsa.add(4).readU32()!==prior)throw Error('Case-0 step sequence');
    if(case0Thread===null)case0Thread=this.threadId;
    if(case0Ordinal===0)case0Packet('case0_start',0xffffffff);
    if(case0Ordinal===1)case0Packet('case0_counter0_scheduled',0);
    if(case0Ordinal===4){case0Packet('case0_counter3_scheduled',3);case0Done=true;
     send({kind:'case0_complete',phases:firstPhases,thread:case0Thread,
      steps_seen:4,qsa:qsa.toString()});return;}
    this.case0Selected=true;
   }catch(e){fail(e);}return;
  }
  if(schedulerDone||!inside)return;
  try{
   if(args[1].toUInt32()!==0||!this.returnAddress.equals(base.add(0x9a09bc))||
      thread!==null&&this.threadId!==thread||ordinal>33)throw Error('Step callsite/thread/bound');
   const prior=ordinal===0?0xffffffff:ordinal-1;
   if(qsa.add(4).readU32()!==prior)throw Error('Step sequence');
   if(thread===null)thread=this.threadId;
   if(ordinal===0)packet('start',0xffffffff);
   if(ordinal===1)packet('counter0_scheduled',0);
   if(ordinal===4)packet('counter3_scheduled',3);
   if(ordinal===33){packet('counter32_scheduled',32);schedulerDone=true;
    send({kind:'scheduler_complete',phases,thread,steps_seen:33,qsa:qsa.toString()});return;}
   this.selected=true;
  }catch(e){fail(e);}
 },
 onLeave(){if(done)return;
  if(this.case0Selected){
   try{if(case0Ordinal===0)case0Packet('case0_counter0_exit',0);
       if(case0Ordinal===3)case0Packet('case0_counter3_exit',3);
       case0Ordinal++;if(case0Ordinal>4)throw Error('Case-0 step limit');}
   catch(e){fail(e);}return;}
  if(!this.selected)return;
  try{if(ordinal===0)packet('counter0_exit',0);
      if(ordinal===3)packet('counter3_exit',3);
      if(ordinal===32)packet('counter32_exit',32);
      ordinal++;if(ordinal>33)throw Error('Step limit');}
  catch(e){fail(e);}
 }
}));
send({kind:'armed',qsa:qsa.toString(),case0_firststeps:true,
 early_test_ids:[0,1,2],test_id:5,max_steps:34,await_success:true});
