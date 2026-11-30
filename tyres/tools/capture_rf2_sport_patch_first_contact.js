/* First Sport225 ID5 force step with native positive plane-contact scalar. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const count=cfg.nodes*cfg.layers*cfg.sections,stateBytes=count*0xb0;
const phases=['force_entry','post_bulk','force_exit','step_exit'];
let insideTest=false,chosenThread=null,seen=0,current=null,done=false;
let state0=null,profile0=null;const hooks=[];
function checked(p,size){if(size<=0||size>5300000||p.compare(ptr('0x10000'))<0||
 p.add(size).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');
 return p.readByteArray(size);}
function hex(p,size){return Array.from(new Uint8Array(checked(p,size)),x=>x.toString(16).padStart(2,'0')).join('');}
function detach(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e),seen});detach();}
function gate(running){
 if(!qsa.equals(controller.add(0x16a8))||
    !controller.readPointer().equals(base.add(0xf9ba58)))
  throw Error('Stale tTool controller/QSA');
 if(controller.add(0x23a4).readU8()!==(running?1:0)||
    qsa.add(0x118).readU32()!==cfg.layers||
    qsa.add(0x11c).readU32()!==cfg.sections||
    qsa.add(0xb40).readU32()!==cfg.nodes||qsa.readU8()!==0)
  throw Error('Sport contact dimensions/mode');
 for(let i=0;i<3;i++){
  const o=[0xac8,0xaf0,0xb18][i],b=qsa.add(o).readPointer(),e=qsa.add(o+8).readPointer();
  if(b.isNull()||e.sub(b).compare(ptr(16))!==0||b.readDouble()!==cfg.axes[i])
   throw Error('Sport one-point axis');
 }
 if(!running){
  const legacy=qsa.add(0xb48).readPointer();
  if(legacy.isNull()||hex(legacy,cfg.compact_hex.length/2)!==cfg.compact_hex)
   throw Error('Source compact lookup at idle');
 }
}
function bounds(){
 const state=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(state.isNull()||end.sub(state).compare(ptr(stateBytes))!==0||
    profile.isNull()||profileEnd.sub(profile).compare(ptr(cfg.nodes*0x2d0))!==0)
  throw Error('Contact state/profile vector bounds');
 if(state0!==null&&!state.equals(state0))throw Error('State allocation moved');
 if(profile0!==null&&!profile.equals(profile0))throw Error('Profile allocation moved');
 state0=state;profile0=profile;return [state,profile];
}
function makePacket(phase,ordinal){
 gate(true);
 if(qsa.add(0x258).readU32()!==5||qsa.add(0x40).readU8()!==1||
    qsa.add(4).readU32()!==ordinal)
  throw Error('Contact test/step changed');
 const [state,profile]=bounds();
 const recordBase=qsa.add(0x3d8).readPointer(),recordEnd=qsa.add(0x3e0).readPointer();
 if(recordBase.isNull()||recordEnd.sub(recordBase).compare(ptr(10*0xb8))<0)
  throw Error('Contact record vector bound');
 const samples=recordBase.add(0xa0).readPointer(),sampleEnd=recordBase.add(0xa8).readPointer();
 const sampleBytes=cfg.nodes*13*0x20;
 if(samples.isNull()||sampleEnd.sub(samples).compare(ptr(sampleBytes))!==0)
  throw Error('Contact sample vector bound');
 const entries=[[qsa,0x2a0,'qsa_header'],[qsa.add(0x3d8),0x28,'qsa_contact_controls'],
   [base.add(0x4d1bfb0),0x30,'scheduler_globals'],
   [recordBase,0xb8,'record_header'],[samples,sampleBytes,'record_samples'],
   [state,stateBytes,'states']];
 if(phase==='force_entry')entries.push([profile,cfg.nodes*0x2d0,'profile']);
 let total=0;const rows=[];
 for(const [p,size,label] of entries){
  const bytes=checked(p,size);rows.push({address:p.toString(),offset:total,size,label,bytes});
  total+=size;
 }
 if(total>2300000)throw Error('Contact phase packet ceiling');
 const raw=new Uint8Array(total);
 for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 return {raw:raw.buffer,ranges:rows.map(({bytes,...row})=>row),total,
         state_begin:state.toString(),profile_begin:profile.toString()};
}
function positiveScalars(packet){
 const state=packet.ranges.find(row=>row.label==='states');
 if(!state)throw Error('Missing full state packet');
 const view=new DataView(packet.raw,state.offset,state.size);
 let positive=0,maximum=0;
 for(let i=0;i<count;i++){
  const scalar=view.getFloat64(i*0xb0+0x90,true);
  if(!Number.isFinite(scalar))throw Error('Nonfinite plane-contact scalar');
  if(scalar>0){positive++;maximum=Math.max(maximum,scalar);}
 }
 return {positive,maximum};
}
function emit(phase,ordinal,packet,contact){
 send({kind:'stage',phase,test_id:5,step:ordinal,thread:chosenThread,
       qsa:qsa.toString(),controller:controller.toString(),
       state_begin:packet.state_begin,profile_begin:packet.profile_begin,
       total_bytes:packet.total,ranges:packet.ranges,contact},packet.raw);
}
for(const [name,rva,signature] of [
 ['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157'],
 ['force',0xb82e0,'488bc4f20f114810555657415441'],
 ['bulk',0xba210,'48895c2408555657415641574883']]){
 if(hex(base.add(rva),signature.length/2)!==signature)
  throw Error(name+' code signature differs');
}
gate(false);
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){
  this.selected=!done&&args[0].equals(qsa)&&args[1].toUInt32()===5;
  if(!this.selected){
   if(!done&&controller.add(0x23a4).readU8()===1&&args[0].equals(qsa)&&
      args[1].toUInt32()>5)fail(Error('ID5 ended before positive contact'));
   return;
  }
  if(insideTest||chosenThread!==null&&chosenThread!==this.threadId)
   fail(Error('Contact test call/thread changed'));
  else insideTest=true;
 },
 onLeave(){if(this.selected)insideTest=false;}
}));
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){
  this.selected=false;
  if(done||!insideTest||!args[0].equals(qsa))return;
  try{
   if(this.threadId!==chosenThread&&chosenThread!==null||
      args[1].toUInt32()!==0||!this.returnAddress.equals(base.add(0x9a09bc))||
      qsa.add(0x258).readU32()!==5)throw Error('Contact step callsite/thread/mode');
   const prior=qsa.add(4).readU32();
   if(prior!==((seen-1)>>>0))throw Error('Contact step sequence');
   if(seen>=cfg.max_steps)throw Error('Contact step scan bound');
   chosenThread=this.threadId;
   current={ordinal:seen,forcePhase:0,entry:null,bulk:null,hit:false};
   seen++;this.selected=true;
  }catch(e){fail(e);}
 },
 onLeave(){
  if(!this.selected||done)return;
  try{
   if(!current||current.forcePhase!==3)throw Error('Force phase incomplete');
   if(current.hit){
    const packet=makePacket('step_exit',current.ordinal);
    emit('step_exit',current.ordinal,packet,current.contact);
    done=true;send({kind:'complete',qsa:qsa.toString(),thread:chosenThread,
                    test_id:5,step:current.ordinal,scanned_steps:seen,phases});
    detach();
   }else current=null;
  }catch(e){fail(e);}
 }
}));
hooks.push(Interceptor.attach(base.add(0xb82e0),{
 onEnter(args){
  this.selected=false;
  if(done||!current||current.forcePhase!==0||!args[0].equals(qsa))return;
  try{
   if(this.threadId!==chosenThread||
      !this.returnAddress.equals(base.add(0x9a3edd)))
    throw Error('Contact force callsite/thread');
   current.entry=makePacket('force_entry',current.ordinal);
   current.forcePhase=1;this.selected=true;
  }catch(e){fail(e);}
 },
 onLeave(){
  if(!this.selected||done)return;
  try{
   if(!current||current.forcePhase!==2)throw Error('Contact bulk/force order');
   const exit=makePacket('force_exit',current.ordinal);
   const contact=positiveScalars(exit);
   current.forcePhase=3;
   if(contact.positive){
    current.hit=true;current.contact=contact;
    emit('force_entry',current.ordinal,current.entry,contact);
    emit('post_bulk',current.ordinal,current.bulk,contact);
    emit('force_exit',current.ordinal,exit,contact);
   }else{
    current.entry=null;current.bulk=null;
   }
  }catch(e){fail(e);}
 }
}));
hooks.push(Interceptor.attach(base.add(0xba210),{
 onEnter(args){
  this.selected=false;
  if(done||!current||current.forcePhase!==1||!args[0].equals(qsa))return;
  try{if(this.threadId!==chosenThread)throw Error('Contact bulk thread');
   this.selected=true;}catch(e){fail(e);}
 },
 onLeave(){
  if(!this.selected||done)return;
  try{
   if(!current||current.forcePhase!==1)throw Error('Contact bulk return order');
   current.bulk=makePacket('post_bulk',current.ordinal);
   current.forcePhase=2;
  }catch(e){fail(e);}
 }
}));
send({kind:'armed',qsa:qsa.toString(),test_id:5,max_steps:cfg.max_steps});
