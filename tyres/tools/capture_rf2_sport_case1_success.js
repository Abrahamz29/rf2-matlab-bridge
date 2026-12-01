/* Read-only, bounded Sport225 same-invocation Case-1 success recorder. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),ctl=ptr(cfg.controller);
const stateBytes=cfg.nodes*cfg.layers*cfg.sections*0xb0,profileBytes=cfg.nodes*0x2d0;
const hooks=[];let done=false,case0=false,inside=false,thread=null,state0=null,profile0=null;
let ordinal=0,getters=[],getterCount=0,entryGetterCount=0,forceCalls=[];
function stop(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});stop();}
function read(p,n){if(n<1||n>2500000||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Pointer bound');return p.readByteArray(n);}
function hex(p,n){return Array.from(new Uint8Array(read(p,n)),x=>x.toString(16).padStart(2,'0')).join('');}
function scheduler(){const p=base.add(0x4d1bfb0);return {counter:p.add(0x18).readU32(),
 stagnant:p.add(0x20).readU32(),previous_mean:p.readDouble(),
 previous_previous_mean:p.add(8).readDouble(),reference_mean:p.add(16).readDouble()};}
function gate(id,step){
 const checks=[['qsa_pointer',qsa.equals(ctl.add(0x16a8)),true],
 ['controller_vtable',ctl.readPointer().equals(base.add(0xf9ba58)),true],
 ['controller_running',ctl.add(0x23a4).readU8(),1],['qsa_mode',qsa.readU8(),1],
 ['fixed_pressure',qsa.add(0x40).readU8(),1],['test_id',qsa.add(0x258).readU32(),id],
 ['step',qsa.add(4).readU32(),step],['layers',qsa.add(0x118).readU32(),cfg.layers],
 ['sections',qsa.add(0x11c).readU32(),cfg.sections],['nodes',qsa.add(0xb40).readU32(),cfg.nodes],
 ['pressure',qsa.add(0x48).readDouble(),cfg.axes[0]+101325],
 ['temperature',qsa.add(0x60).readDouble(),cfg.axes[1]],
 ['rotation_squared',qsa.add(0x68).readDouble(),cfg.axes[2]]];
 const bad=checks.find(([_,a,b])=>a!==b);if(bad)throw Error('Structural condition '+JSON.stringify(bad));
 const state=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(state.isNull()||end.sub(state).compare(ptr(stateBytes))!==0||profile.isNull()||
  profileEnd.sub(profile).compare(ptr(profileBytes))!==0||
  state0!==null&&!state.equals(state0)||profile0!==null&&!profile.equals(profile0))
   throw Error('Structural allocation changed');
 state0=state;profile0=profile;return {state,profile};
}
function packet(kind,id,step,full){const {state,profile}=gate(id,step);
 const entries=[[qsa,0x2a0,'qsa_header'],[base.add(0x4d1bfb0),0x30,'scheduler_globals'],
  [state,stateBytes,'states']];
 if(full)entries.push([profile,profileBytes,'profile'],[ctl,0x23b0,'controller']);
 let total=0;const rows=[];for(const [p,size,label] of entries){const bytes=read(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes});total+=size;}
 if(total>2300000)throw Error('Packet bound');const raw=new Uint8Array(total);
 for(const r of rows)raw.set(new Uint8Array(r.bytes),r.offset);
 send({kind,test_id:id,step,thread:this.threadId,qsa:qsa.toString(),controller:ctl.toString(),
  state_begin:state.toString(),profile_begin:profile.toString(),display_counter:ctl.add(0x169c).readU32(),
  scheduler:scheduler(),ui_getter_count:getterCount,ui_getter_calls:getters.slice(),
  force_calls:forceCalls.slice(),total_bytes:total,
  ranges:rows.map(({bytes,...r})=>r)},raw.buffer);
}
for(const [name,rva,sig] of [['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157']])
 if(hex(base.add(rva),sig.length/2)!==sig)throw Error(name+' signature');
if(hex(base.add(0xb7280),14)!==cfg.axis_force_prologue||
 !qsa.equals(ctl.add(0x16a8))||ctl.add(0x23a4).readU8()!==0||
 qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
 qsa.add(0xb40).readU32()!==cfg.nodes)throw Error('Require exact virgin idle controller');
const compact=qsa.add(0xb48).readPointer();
if(compact.isNull()||hex(compact,cfg.compact_hex.length/2)!==cfg.compact_hex)
 throw Error('Sport compact lookup changed');
hooks.push(Interceptor.attach(base.add(0x7e7a50),{onEnter(args){
 if(done||!args[1].equals(ctl)||ctl.add(0x23a4).readU8()!==1)return;
 const id=qsa.add(0x258).readU32();if(id!==0&&id!==1)return;
 try{if(++getterCount>cfg.max_getters)throw Error('Getter call bound');
  getters.push({index:getterCount-1,test_id:id,step:qsa.add(4).readU32(),
   thread:this.threadId,display_counter:ctl.add(0x169c).readU32(),
   scheduler_counter:scheduler().counter});}catch(e){fail(e);}}}));
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){this.id=null;if(done||!args[0].equals(qsa))return;
  const id=args[1].toUInt32();if(id===0||id===1)this.id=id;
  if(id===1){if(!case0||inside)fail(Error('Case-1 order/reentry'));else inside=true;}},
 onLeave(ret){if(done||this.id===null)return;try{
  if(this.id===0&&ret.toUInt32()===1){
   if(case0||qsa.add(4).readU32()!==19999||scheduler().counter!==20000||
      ctl.add(0x169c).readU32()!==20)throw Error('Case-0 20k/display20 branch');
   case0=true;thread=this.threadId;packet.call(this,'case0_success',0,19999,false);}
  if(this.id===1){inside=false;
   if(ret.toUInt32()===1){if(ordinal!==48000||qsa.add(4).readU32()!==47999||
      scheduler().counter!==68000||this.threadId!==thread)
     throw Error('Case-1 success timing/branch');
    packet.call(this,'case1_success',1,47999,true);
    done=true;send({kind:'complete',steps_seen:ordinal,case0_steps:20000,
     case1_entry_display:22,success_display:ctl.add(0x169c).readU32(),
     getter_count:getterCount,entry_getter_count:entryGetterCount});stop();}
   else if(ordinal>=48000)throw Error('Case-1 did not succeed at 48000');}
 }catch(e){fail(e);}}}));
hooks.push(Interceptor.attach(base.add(0xb7280),{onEnter(args){
 if(done||!case0||qsa.add(0x258).readU32()!==1||
  qsa.add(4).readU32()!==0xffffffff||!args[0].equals(qsa))return;
 try{if(forceCalls.length>=8||args[2].toUInt32()!==0)throw Error('Pre-step force bound');
  forceCalls.push({index:forceCalls.length,thread:this.threadId,
   return_rva:this.returnAddress.sub(base).toString(),refresh:args[2].toUInt32(),
   pressure:qsa.add(0x48).readDouble()});}catch(e){fail(e);}}}));
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){this.selected=false;
  if(done||!case0||!inside||!args[0].equals(qsa)||qsa.add(0x258).readU32()!==1)return;
  try{if(this.threadId!==thread||args[1].toUInt32()!==1||
      !this.returnAddress.equals(base.add(0x9a09bc))||ordinal>=48000||
      qsa.add(4).readU32()!==((ordinal-1)>>>0))throw Error('Case-1 step order');
   gate(1,(ordinal-1)>>>0);if(ordinal===0){
    if(scheduler().counter!==20000||ctl.add(0x169c).readU32()!==22)
     throw Error('Case-1 entry display22/global20k');
    entryGetterCount=getterCount;packet.call(this,'case1_entry',1,0xffffffff,false);}
   this.selected=true;}catch(e){fail(e);}},
 onLeave(){if(!this.selected||done)return;try{
   if(qsa.add(4).readU32()!==ordinal)throw Error('Case-1 post-step counter');
   ordinal++;if(ordinal>48000)throw Error('Case-1 step bound');
  }catch(e){fail(e);}}}));
send({kind:'armed',qsa:qsa.toString(),target:'case1_success',max_steps:48000,
 max_getters:cfg.max_getters});
