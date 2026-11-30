/* Read-only first Sport225 structural Case-1 integration input. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const stateBytes=cfg.nodes*cfg.layers*cfg.sections*0xb0;
const hooks=[];let done=false,case0Done=false,case0Thread=null,case1Inside=false;
let activeForce=null,forceCalls=[],state0=null,profile0=null;
function stop(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});stop();}
function read(p,n){if(n<1||n>2400000||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Pointer bound');return p.readByteArray(n);}
function hex(p,n){return Array.from(new Uint8Array(read(p,n)),x=>x.toString(16).padStart(2,'0')).join('');}
function scheduler(){const p=base.add(0x4d1bfb0);return {counter:p.add(0x18).readU32(),
 stagnant:p.add(0x20).readU32(),previous_mean:p.readDouble(),
 previous_previous_mean:p.add(8).readDouble(),reference_mean:p.add(16).readDouble()};}
function gate(id,counter){
 if(!qsa.equals(controller.add(0x16a8))||!controller.readPointer().equals(base.add(0xf9ba58))||
    controller.add(0x23a4).readU8()!==1||qsa.readU8()!==1||qsa.add(0x40).readU8()!==1||
    qsa.add(0x258).readU32()!==id||qsa.add(4).readU32()!==counter||
    qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
    qsa.add(0xb40).readU32()!==cfg.nodes||
    qsa.add(0x48).readDouble()!==cfg.axes[0]+101325||
    qsa.add(0x60).readDouble()!==cfg.axes[1]||qsa.add(0x68).readDouble()!==cfg.axes[2])
  throw Error('Sport structural condition');
 const state=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(state.isNull()||end.sub(state).compare(ptr(stateBytes))!==0||profile.isNull()||
    profileEnd.sub(profile).compare(ptr(cfg.nodes*0x2d0))!==0||
    state0!==null&&!state.equals(state0)||profile0!==null&&!profile.equals(profile0))
   throw Error('Structural allocation changed');
 state0=state;profile0=profile;return state;
}
function packet(){const state=gate(1,0xffffffff);
 const entries=[[qsa,0x2a0,'qsa_header'],[base.add(0x4d1bfb0),0x30,'scheduler_globals'],
  [state,stateBytes,'states']];let total=0;const rows=[];
 for(const [p,size,label] of entries){const b=read(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes:b});total+=size;}
 const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 send({kind:'case1_entry',test_id:1,step:0xffffffff,thread:this.threadId,
  qsa:qsa.toString(),controller:controller.toString(),state_begin:state.toString(),
  profile_begin:profile0.toString(),force_calls:forceCalls,total_bytes:total,
  ranges:rows.map(({bytes,...row})=>row)},raw.buffer);
}
for(const [name,rva,signature] of [['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157']])
 if(hex(base.add(rva),signature.length/2)!==signature)throw Error(name+' signature');
if(hex(base.add(0xb7280),14)!==cfg.axis_force_prologue)throw Error('Axis force signature');
if(!qsa.equals(controller.add(0x16a8))||controller.add(0x23a4).readU8()!==0||
 qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
 qsa.add(0xb40).readU32()!==cfg.nodes)throw Error('Require virgin idle controller');
const compact=qsa.add(0xb48).readPointer();
if(compact.isNull()||hex(compact,cfg.compact_hex.length/2)!==cfg.compact_hex)
 throw Error('Sport compact lookup changed');
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){this.id=null;if(done||!args[0].equals(qsa))return;
  const id=args[1].toUInt32();if(id===0||id===1)this.id=id;
  if(id===1){if(!case0Done||case1Inside)fail(Error('Case-1 order/reentry'));
   else case1Inside=true;}},
 onLeave(ret){if(done||this.id===null)return;
  try{if(this.id===0&&ret.toUInt32()===1){
    if(case0Done)throw Error('Duplicate Case-0 completion');
    gate(0,19999);const s=scheduler();if(s.counter!==20000)
     throw Error('Case-0 global counter');case0Done=true;case0Thread=this.threadId;
    send({kind:'case0_success',test_id:0,thread:case0Thread,step:19999,
      scheduler:s,qsa:qsa.toString(),controller:controller.toString()});}
   if(this.id===1){case1Inside=false;if(!done&&ret.toUInt32()===1)
    throw Error('Case-1 completed before entry capture');}}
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
 onEnter(args){if(done||!case0Done||!case1Inside||!args[0].equals(qsa)||
  qsa.add(0x258).readU32()!==1)return;
  try{if(activeForce!==null||this.threadId!==case0Thread||
      args[1].toUInt32()!==1||!this.returnAddress.equals(base.add(0x9a09bc)))
     throw Error('First Case-1 integration callsite/thread');
   gate(1,0xffffffff);const s=scheduler();if(s.counter!==20000)
     throw Error('Case-1 scheduler not carried');
   packet.call(this);send({kind:'complete',test_id:1,thread:this.threadId,
     force_call_count:forceCalls.length,qsa:qsa.toString()});done=true;stop();}
  catch(e){fail(e);}}
}));
send({kind:'armed',qsa:qsa.toString(),target:'case1_first_integration_entry',
 max_pre_step_force_calls:8});
