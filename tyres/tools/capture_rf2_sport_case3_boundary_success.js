/* Read-only linked Case-3 display/success and Case-4 setup recorder. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),ctl=ptr(cfg.controller);
const stateBytes=cfg.nodes*cfg.layers*cfg.sections*0xb0,profileBytes=cfg.nodes*0x2d0;
const hooks=[];let done=false,case0=false,inside=false,thread=null,state0=null,profile0=null;
let ordinal=0,getters=[],getterCount=0,entryGetterCount=0,forceCalls=[];
let case1Success=false,case2Inside=false,setupSeen=false,case2Ordinal=0;
let case2State=null,case2Profile=null,case2Cells=null,case2EntryGetterCount=0;
let case2BeforeFirstGetters=null;
let case2CallSeen=false,firstDisplayExit=false,firstDisplayScheduled=false;
let case2Success=false,case3Inside=false,case3SetupSeen=false,case3Ordinal=0;
let case3State=null,case3Profile=null,case3Cells=null;
let first3DisplayExit=false,first3DisplayScheduled=false,case3Success=false;
let case4Inside=false,case4SetupSeen=false;
const bulkSections=[0,1,cfg.sections-1],bulkCellSize=0xbf8;
const bulkBytes=bulkSections.length*(cfg.nodes-1)*bulkCellSize;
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
function case2Packet(kind,expectedStep){
 if(!case1Success||!case2Inside||!setupSeen||!qsa.equals(ctl.add(0x16a8))||
  !ctl.readPointer().equals(base.add(0xf9ba58))||ctl.add(0x23a4).readU8()!==1||
  qsa.readU8()!==1||qsa.add(0x118).readU32()!==cfg.layers||
  qsa.add(0x11c).readU32()!==cfg.sections||qsa.add(0xb40).readU32()!==cfg.nodes)
  throw Error('Case-2 setup/first-step identity');
 const step=qsa.add(4).readU32(),id=qsa.add(0x258).readU32();
 if(expectedStep!==null&&(step!==expectedStep||id!==2||
  qsa.add(0x40).readU8()!==1||qsa.add(0x48).readDouble()!==cfg.axes[0]+101325||
  qsa.add(0x60).readDouble()!==cfg.axes[1]||qsa.add(0x68).readDouble()!==cfg.axes[2]))
  throw Error('Case-2 integration condition');
 const state=qsa.add(0x150).readPointer(),stateEnd=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 const cells=qsa.add(0x168).readPointer(),cellsEnd=qsa.add(0x170).readPointer();
 if(state.isNull()||stateEnd.sub(state).compare(ptr(stateBytes))!==0||
  profile.isNull()||profileEnd.sub(profile).compare(ptr(profileBytes))!==0||
  cells.isNull()||cellsEnd.sub(cells).compare(ptr(cfg.sections*(cfg.nodes-1)*bulkCellSize))!==0||
  case2State!==null&&!case2State.equals(state)||
  case2Profile!==null&&!case2Profile.equals(profile)||
  case2Cells!==null&&!case2Cells.equals(cells))throw Error('Case-2 allocation');
 case2State=state;case2Profile=profile;case2Cells=cells;
 const entries=[[qsa,0x2a0,'qsa_header'],[base.add(0x4d1bfb0),0x30,'scheduler_globals'],
  [state,stateBytes,'states'],[profile,profileBytes,'profile'],[ctl,0x23b0,'controller']];
 let total=0;const rows=[];for(const [p,size,label] of entries){const bytes=read(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes});total+=size;}
 const bulk=new Uint8Array(bulkBytes);let at=0;
 for(const section of bulkSections)for(let cell=0;cell<cfg.nodes-1;cell++){
  bulk.set(new Uint8Array(read(cells.add((section*(cfg.nodes-1)+cell)*bulkCellSize),bulkCellSize)),at);
  at+=bulkCellSize;}
 rows.push({label:'selected_bulk',address:cells.toString(),offset:total,size:bulkBytes,
  bytes:bulk.buffer});total+=bulkBytes;
 if(total>3000000)throw Error('Case-2 packet budget');const raw=new Uint8Array(total);
 for(const r of rows)raw.set(new Uint8Array(r.bytes),r.offset);
 send({kind,test_id:id,step,thread:this.threadId,qsa:qsa.toString(),controller:ctl.toString(),
  state_begin:state.toString(),profile_begin:profile.toString(),cells_begin:cells.toString(),
  display_counter:ctl.add(0x169c).readU32(),scheduler:scheduler(),
  ui_getter_count:getterCount,ui_getter_calls:getters.slice(),
  case2_getter_calls:getters.slice(case2EntryGetterCount),
  selected_sections:bulkSections,cell_size:bulkCellSize,cells_per_section:cfg.nodes-1,
  total_bytes:total,ranges:rows.map(({bytes,...r})=>r)},raw.buffer);
}
function case3Packet(kind,expectedStep){
 if(!case2Success||!case3Inside||!case3SetupSeen||
    !qsa.equals(ctl.add(0x16a8))||
    !ctl.readPointer().equals(base.add(0xf9ba58))||
    ctl.add(0x23a4).readU8()!==1||
    qsa.add(0x118).readU32()!==cfg.layers||
    qsa.add(0x11c).readU32()!==cfg.sections||
    qsa.add(0xb40).readU32()!==cfg.nodes)
  throw Error('Case-3 setup/step identity');
 const step=qsa.add(4).readU32(),id=qsa.add(0x258).readU32();
 if(expectedStep!==null&&(step!==expectedStep||id!==3||qsa.readU8()!==0||
    qsa.add(0x40).readU8()!==1||
    qsa.add(0x48).readDouble()!==cfg.axes[0]+101325||
    qsa.add(0x60).readDouble()!==cfg.axes[1]||
    qsa.add(0x68).readDouble()!==cfg.axes[2]))
   throw Error('Case-3 full-3D condition');
 const state=qsa.add(0x150).readPointer(),stateEnd=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 const cells=qsa.add(0x168).readPointer(),cellsEnd=qsa.add(0x170).readPointer();
 if(state.isNull()||stateEnd.sub(state).compare(ptr(stateBytes))!==0||
    profile.isNull()||profileEnd.sub(profile).compare(ptr(profileBytes))!==0||
    cells.isNull()||cellsEnd.sub(cells).compare(ptr(cfg.sections*(cfg.nodes-1)*bulkCellSize))!==0||
    case3State!==null&&!case3State.equals(state)||
    case3Profile!==null&&!case3Profile.equals(profile)||
    case3Cells!==null&&!case3Cells.equals(cells))throw Error('Case-3 allocation');
 case3State=state;case3Profile=profile;case3Cells=cells;
 const entries=[[qsa,0x3d8,'qsa_header_matrix'],
    [base.add(0x4d1bfb0),0x30,'scheduler_globals'],
    [state,stateBytes,'states'],[profile,profileBytes,'profile'],
    [ctl,0x23b0,'controller']];
 let total=0;const rows=[];for(const [p,size,label] of entries){const bytes=read(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes});total+=size;}
 const bulk=new Uint8Array(bulkBytes);let at=0;
 for(const section of bulkSections)for(let cell=0;cell<cfg.nodes-1;cell++){
  bulk.set(new Uint8Array(read(cells.add((section*(cfg.nodes-1)+cell)*bulkCellSize),bulkCellSize)),at);
  at+=bulkCellSize;}
 rows.push({label:'selected_bulk',address:cells.toString(),offset:total,size:bulkBytes,
  bytes:bulk.buffer});total+=bulkBytes;
 if(total>3000000)throw Error('Case-3 packet budget');const raw=new Uint8Array(total);
 for(const r of rows)raw.set(new Uint8Array(r.bytes),r.offset);
 send({kind,test_id:id,step,thread:this.threadId,qsa:qsa.toString(),controller:ctl.toString(),
  state_begin:state.toString(),profile_begin:profile.toString(),cells_begin:cells.toString(),
  display_counter:ctl.add(0x169c).readU32(),scheduler:scheduler(),
  ui_getter_count:getterCount,ui_getter_calls:getters.slice(),
  selected_sections:bulkSections,cell_size:bulkCellSize,cells_per_section:cfg.nodes-1,
  total_bytes:total,ranges:rows.map(({bytes,...r})=>r)},raw.buffer);
}
function case2Matrix(){
 const bytes=read(qsa.add(0x2a0),0x138);
 send({kind:'case2_matrix',thread:this.threadId,qsa:qsa.toString(),
  scheduler_counter:scheduler().counter,display_counter:ctl.add(0x169c).readU32(),
  step:qsa.add(4).readU32(),test_id:qsa.add(0x258).readU32(),
  address:qsa.add(0x2a0).toString(),total_bytes:0x138},bytes);
}
function case3Matrix(){
 const bytes=read(qsa.add(0x2a0),0x138);
 send({kind:'case3_matrix',thread:this.threadId,qsa:qsa.toString(),
  scheduler_counter:scheduler().counter,display_counter:ctl.add(0x169c).readU32(),
  step:qsa.add(4).readU32(),test_id:qsa.add(0x258).readU32(),
  address:qsa.add(0x2a0).toString(),total_bytes:0x138},bytes);
}
for(const [name,rva,sig] of [['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['setup',0x9917e0,'488bc44889480855535657'],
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
 const id=qsa.add(0x258).readU32();if(id>4)return;
 try{if(++getterCount>cfg.max_getters)throw Error('Getter call bound');
  getters.push({index:getterCount-1,test_id:id,step:qsa.add(4).readU32(),
   thread:this.threadId,display_counter:ctl.add(0x169c).readU32(),
   scheduler_counter:scheduler().counter});}catch(e){fail(e);}}}));
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){this.id=null;if(done||!args[0].equals(qsa))return;
  const id=args[1].toUInt32();if(id<=4)this.id=id;
  if(id===1){if(!case0||inside)fail(Error('Case-1 order/reentry'));else inside=true;}
  if(id===2){if(!case1Success||case2Inside)fail(Error('Case-2 order/reentry'));
   else{case2Inside=true;if(!case2CallSeen){case2CallSeen=true;
    case2EntryGetterCount=getterCount;}}}
  if(id===3){if(!case2Success||case3Inside)fail(Error('Case-3 order/reentry'));
   else case3Inside=true;}
  if(id===4){if(!case3Success||case4Inside)fail(Error('Case-4 order/reentry'));
   else case4Inside=true;}},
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
    if(ctl.add(0x169c).readU32()!==69)throw Error('Case-1 success display69');
    case1Success=true;}
   else if(ordinal>=48000)throw Error('Case-1 did not succeed at 48000');}
  if(this.id===2){case2Inside=false;
   if(ret.toUInt32()===1){
    if(!firstDisplayScheduled||case2Ordinal<1000||case2Ordinal>60000||
       case2Ordinal%1000!==0||qsa.add(4).readU32()!==case2Ordinal-1||
       scheduler().counter!==68000+case2Ordinal||this.threadId!==thread)
      throw Error('Case-2 success timing/branch');
    case2Inside=true;case2Packet.call(this,'case2_success',case2Ordinal-1);
    case2Matrix.call(this);case2Success=true;
    send({kind:'success_complete',case0_steps:20000,case1_steps:48000,
      case2_steps:case2Ordinal,case2_success_display:ctl.add(0x169c).readU32(),
      getter_count:getterCount});case2Inside=false;}
   else if(case2Ordinal>=60000)throw Error('Case-2 did not converge within bound');}
  if(this.id===3){case3Inside=false;
   if(ret.toUInt32()===1){
    if(!first3DisplayScheduled||case3Ordinal<100||case3Ordinal>30000||
       case3Ordinal%100!==0||qsa.add(4).readU32()!==case3Ordinal-1||
       scheduler().counter!==98000+case3Ordinal||this.threadId!==thread)
      throw Error('Case-3 success timing/branch');
    case3Inside=true;case3Packet.call(this,'case3_success',case3Ordinal-1);
    case3Matrix.call(this);case3Success=true;case3Inside=false;
    send({kind:'case3_success_complete',case3_steps:case3Ordinal,
      case2_steps:case2Ordinal,case3_success_display:ctl.add(0x169c).readU32(),
      getter_count:getterCount});}
   else if(case3Ordinal>=30000)throw Error('Case-3 did not converge within bound');}
 }catch(e){fail(e);}}}));
hooks.push(Interceptor.attach(base.add(0x9917e0),{
 onEnter(args){this.selected=false;this.case3Selected=false;this.case4Selected=false;
  if(done||!args[0].equals(qsa))return;
  if(case3Success&&case4Inside&&!case4SetupSeen){
   if(this.threadId!==thread)fail(Error('Case-4 setup thread'));
   else this.case4Selected=true;return;}
  if(case2Success&&case3Inside&&!case3SetupSeen){
   if(this.threadId!==thread)fail(Error('Case-3 setup thread'));
   else this.case3Selected=true;return;}
  if(!case1Success||!case2Inside||setupSeen)return;
  if(this.threadId!==thread)fail(Error('Case-2 setup thread'));
  else this.selected=true;},
 onLeave(){if(done)return;try{
  if(this.case4Selected){case4SetupSeen=true;case3Inside=true;
   case3Packet.call(this,'case4_setup_exit',null);case3Inside=false;
   done=true;send({kind:'case4_setup_complete',case3_steps:case3Ordinal,
    case2_steps:case2Ordinal,getter_count:getterCount});stop();return;}
  if(this.case3Selected){case3SetupSeen=true;
   case3Packet.call(this,'case3_setup_exit',null);return;}
  if(!this.selected)return;
  setupSeen=true;case2Packet.call(this,'case2_setup_exit',null);
 }catch(e){fail(e);}}}));
hooks.push(Interceptor.attach(base.add(0xb7280),{onEnter(args){
 if(done||!case0||case1Success||!inside||qsa.add(0x258).readU32()!==1||
  qsa.add(4).readU32()!==0xffffffff||!args[0].equals(qsa))return;
 try{if(forceCalls.length>=8||args[2].toUInt32()!==0)throw Error('Pre-step force bound');
  forceCalls.push({index:forceCalls.length,thread:this.threadId,
   return_rva:this.returnAddress.sub(base).toString(),refresh:args[2].toUInt32(),
   pressure:qsa.add(0x48).readDouble()});}catch(e){fail(e);}}}));
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){this.selected=false;this.case2Selected=false;this.case3Selected=false;
  if(done||!case0||!args[0].equals(qsa))return;
  if(case3Inside&&case3SetupSeen&&qsa.add(0x258).readU32()===3){
   try{if(this.threadId!==thread||args[1].toUInt32()!==0||
       !this.returnAddress.equals(base.add(0x9a09bc))||case3Ordinal>=30000||
       qsa.add(4).readU32()!==((case3Ordinal-1)>>>0))
      throw Error('Case-3 integration callsite/thread/sequence');
    if(case3Ordinal===0){
     case3Packet.call(this,'case3_first_step_enter',0xffffffff);
     this.case3Selected=true;return;}
    if(case3Ordinal===1){case3Packet.call(this,'case3_first_step_scheduled',0);
      send({kind:'case3_complete',case0_steps:20000,
       case1_steps:48000,case2_steps:case2Ordinal,case3_steps_seen:1,
       getter_count:getterCount});}
    if(case3Ordinal===100){
     if(!first3DisplayExit)throw Error('Case-3 first display missing exit');
     case3Packet.call(this,'case3_first_display_scheduled',99);
     first3DisplayScheduled=true;}
    this.case3Selected=true;return;
   }catch(e){fail(e);}return;}
  if(case2Inside&&qsa.add(0x258).readU32()===2){
   try{if(!setupSeen||this.threadId!==thread||args[1].toUInt32()!==1||
       !this.returnAddress.equals(base.add(0x9a09bc))||case2Ordinal>=60000||
       qsa.add(4).readU32()!==((case2Ordinal-1)>>>0))
     throw Error('Case-2 integration callsite/thread/sequence');
    if(case2Ordinal===0){
     case2BeforeFirstGetters=getters.slice(case2EntryGetterCount);
     case2Packet.call(this,'case2_first_step_enter',0xffffffff);
     this.case2Selected=true;return;}
    if(case2Ordinal===1){
     case2Packet.call(this,'case2_first_step_scheduled',0);
     send({kind:'complete',case0_steps:20000,case1_steps:48000,
       case1_entry_display:22,case1_success_display:69,
       case2_steps_seen:1,case2_getters_before_first_step:
        case2BeforeFirstGetters,getter_count:getterCount});
    }
    if(case2Ordinal===1000){
     if(!firstDisplayExit)throw Error('Case-2 first display missing exit');
     case2Packet.call(this,'case2_first_display_scheduled',999);
     firstDisplayScheduled=true;
    }
    this.case2Selected=true;return;
   }catch(e){fail(e);}return;}
  if(!inside||qsa.add(0x258).readU32()!==1)return;
  try{if(this.threadId!==thread||args[1].toUInt32()!==1||
      !this.returnAddress.equals(base.add(0x9a09bc))||ordinal>=48000||
      qsa.add(4).readU32()!==((ordinal-1)>>>0))throw Error('Case-1 step order');
   gate(1,(ordinal-1)>>>0);if(ordinal===0){
    if(scheduler().counter!==20000||ctl.add(0x169c).readU32()!==22)
     throw Error('Case-1 entry display22/global20k');
    entryGetterCount=getterCount;packet.call(this,'case1_entry',1,0xffffffff,false);}
   this.selected=true;}catch(e){fail(e);}},
  onLeave(){if(this.case3Selected&&!done){try{
    if(qsa.add(4).readU32()!==case3Ordinal)throw Error('Case-3 integration exit counter');
    if(case3Ordinal===0)case3Packet.call(this,'case3_first_step_exit',0);
    if(case3Ordinal===99){case3Packet.call(this,'case3_first_display_exit',99);
      first3DisplayExit=true;}
    case3Ordinal++;
   }catch(e){fail(e);}return;}
  if(this.case2Selected&&!done){try{
    if(qsa.add(4).readU32()!==case2Ordinal)throw Error('Case-2 integration exit counter');
    if(case2Ordinal===0)case2Packet.call(this,'case2_first_step_exit',0);
    if(case2Ordinal===999){
      case2Packet.call(this,'case2_first_display_exit',999);
      firstDisplayExit=true;
    }
    case2Ordinal++;
   }catch(e){fail(e);}return;}
  if(!this.selected||done)return;try{
   if(qsa.add(4).readU32()!==ordinal)throw Error('Case-1 post-step counter');
   ordinal++;if(ordinal>48000)throw Error('Case-1 step bound');
  }catch(e){fail(e);}}}));
send({kind:'armed',qsa:qsa.toString(),target:'case3_boundary_success',
 max_case1_steps:48000,max_case2_steps:60000,max_case3_steps:30000,
 max_getters:cfg.max_getters});
