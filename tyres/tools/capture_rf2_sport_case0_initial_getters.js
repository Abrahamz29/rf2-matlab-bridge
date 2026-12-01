/* Read-only Case-0 setup, optional initial UI getters, and first integration. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),ctl=ptr(cfg.controller);
const rows=cfg.nodes*cfg.layers*cfg.sections,stateBytes=rows*0xb0;
const cellsPerSection=cfg.nodes-1,cellSize=0xbf8;
const selectedSections=[0,1,cfg.sections-1],bulkBytes=selectedSections.length*cellsPerSection*cellSize;
const hooks=[];let done=false,setupSeen=false,firstStep=false,stepDone=false;
let thread=null,getterThread=null,getter=null,getterCount=0,forceCount=0,eventCount=0;
let state0=null,profile0=null,cells0=null,metricDepth=0,forceDepth=0;
const callLog=[];
function stop(){for(const h of hooks)try{h.detach();}catch(_) {}}
function diagnostic(where,invocation){const out={where,setupSeen,firstStep,thread,getterThread,
 getter,getterCount,forceCount,eventCount,metricDepth,forceDepth,
 invocationThread:invocation?invocation.threadId:null};
 for(const [name,get] of [['controller_running',()=>ctl.add(0x23a4).readU8()],
  ['qsa_mode',()=>qsa.readU8()],['fixed_pressure',()=>qsa.add(0x40).readU8()],
  ['test_id',()=>qsa.add(0x258).readU32()],['step',()=>qsa.add(4).readU32()],
  ['display_counter',()=>ctl.add(0x169c).readU32()]])
  try{out[name]=get();}catch(e){out[name+'_error']=String(e);}
 return out;}
function fail(e,where,invocation){if(done)return;done=true;
 send({kind:'failure',error:String(e),diagnostic:diagnostic(where,invocation)});stop();}
function read(p,n){if(!Number.isInteger(n)||n<1||n>3000000||
 p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)
 throw Error('Bounded pointer');return p.readByteArray(n);}
function hex(p,n){return Array.from(new Uint8Array(read(p,n)),x=>x.toString(16).padStart(2,'0')).join('');}
function gate(phase){
 if(!qsa.equals(ctl.add(0x16a8))||!ctl.readPointer().equals(base.add(0xf9ba58))||
  ctl.add(0x23a4).readU8()!==1||qsa.readU8()!==1||
  phase!=='setup_exit'&&qsa.add(0x258).readU32()!==0||
  qsa.add(0x118).readU32()!==cfg.layers||
  qsa.add(0x11c).readU32()!==cfg.sections||qsa.add(0xb40).readU32()!==cfg.nodes)
  throw Error('Sport Case-0 condition changed');
 const fixed=qsa.add(0x40).readU8(),pressure=qsa.add(0x48).readDouble();
 const temperature=qsa.add(0x60).readDouble(),rotation=qsa.add(0x68).readDouble();
 if(setupSeen&&phase!=='setup_exit'?(fixed!==1||pressure!==cfg.axes[0]+101325||
   temperature!==cfg.axes[1]||rotation!==cfg.axes[2]):
   (fixed>1||!Number.isFinite(pressure)||!Number.isFinite(temperature)||
    !Number.isFinite(rotation)))throw Error('Sport pre/post setup axes');
 const state=qsa.add(0x150).readPointer(),stateEnd=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 const cells=qsa.add(0x168).readPointer(),cellsEnd=qsa.add(0x170).readPointer();
 if(state.isNull()||stateEnd.sub(state).compare(ptr(stateBytes))!==0||
  profile.isNull()||profileEnd.sub(profile).compare(ptr(cfg.nodes*0x2d0))!==0||
  cells.isNull()||cellsEnd.sub(cells).compare(ptr(cfg.sections*cellsPerSection*cellSize))!==0)
  throw Error('Sport allocation changed');
 state0=state;profile0=profile;cells0=cells;return [state,profile,cells];
}
function packet(phase){
 if(eventCount>=12)throw Error('Initial packet bound');
 const [state,profile,cells]=gate(phase),entries=[[qsa,0x2a0,'qsa_header'],
  [base.add(0x4d1bfb0),0x30,'scheduler_globals'],[state,stateBytes,'states']];
 let total=0;const spans=[];for(const [p,size,label] of entries){const bytes=read(p,size);
  spans.push({address:p.toString(),offset:total,size,label,bytes});total+=size;}
 const bulk=new Uint8Array(bulkBytes);let at=0;
 for(const section of selectedSections)for(let cell=0;cell<cellsPerSection;cell++){
  bulk.set(new Uint8Array(read(cells.add((section*cellsPerSection+cell)*cellSize),cellSize)),at);
  at+=cellSize;}
 spans.push({address:cells.toString(),offset:total,size:bulkBytes,label:'selected_bulk',bytes:bulk.buffer});
 total+=bulkBytes;if(total>3000000)throw Error('Initial packet budget');
 const raw=new Uint8Array(total);for(const span of spans)raw.set(new Uint8Array(span.bytes),span.offset);
 send({kind:'phase',phase,index:eventCount++,test_id:0,step:qsa.add(4).readU32(),
  thread:this.threadId,qsa:qsa.toString(),controller:ctl.toString(),
  state_begin:state.toString(),profile_begin:profile.toString(),cells_begin:cells.toString(),
  getter_index:getter===null?null:getter,metric_depth:metricDepth,force_depth:forceDepth,
  getter_count:getterCount,force_count:forceCount,return_rva:this.returnAddress?this.returnAddress.sub(base).toString():null,
  display_counter:ctl.add(0x169c).readU32(),selected_sections:selectedSections,
  cell_size:cellSize,cells_per_section:cellsPerSection,total_bytes:total,
  ranges:spans.map(({bytes,...span})=>span)},raw.buffer);
}
for(const [name,rva,signature] of [['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157'],
 ['getter',0x7e7a50,'40534883ec20488bd9488d8aa816'],
 ['metric',0x9a44c0,'40534883ec6048897c24584c8974']])
 if(hex(base.add(rva),signature.length/2)!==signature)throw Error(name+' signature');
if(hex(base.add(0xb7280),14)!==cfg.axis_force_prologue||
 !qsa.equals(ctl.add(0x16a8))||ctl.add(0x23a4).readU8()!==0||
 qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
 qsa.add(0xb40).readU32()!==cfg.nodes)throw Error('Virgin idle condition/signature');
const lookup=qsa.add(0xb48).readPointer();
if(lookup.isNull()||hex(lookup,cfg.compact_hex.length/2)!==cfg.compact_hex)
 throw Error('Compact lookup identity');
hooks.push(Interceptor.attach(base.add(0x9917e0),{
 onEnter(args){this.chosen=false;if(done||setupSeen||!args[0].equals(qsa)||
  ctl.add(0x23a4).readU8()!==1)return;
  this.chosen=true;},
 onLeave(){if(!this.chosen||done)return;try{
  if(setupSeen||firstStep||getter!==null||forceDepth!==0||metricDepth!==0)
   throw Error('Case-0 setup sequence');
  setupSeen=true;if(thread===null)thread=this.threadId;
  packet.call(this,'setup_exit');
 }catch(e){fail(e,'setup_leave',this);}}
}));
hooks.push(Interceptor.attach(base.add(0x7e7a50),{
 onEnter(args){this.chosen=false;if(done||firstStep||!args[1].equals(ctl)||
  ctl.add(0x23a4).readU8()!==1||qsa.add(0x258).readU32()!==0||
  qsa.add(4).readU32()!==0xffffffff)return;
  try{if(getter!==null||getterCount>=4)
   throw Error('Initial getter scope/count');
   if(thread===null)thread=this.threadId;
   getterThread=this.threadId;getter=getterCount++;this.chosen=true;
   packet.call(this,'getter_before');
  }catch(e){fail(e,'getter_enter',this);}},
 onLeave(){if(!this.chosen||done)return;try{
  if(getter===null||this.threadId!==getterThread||metricDepth!==0||forceDepth!==0)
   throw Error('Initial getter return order');
  packet.call(this,'getter_after');getter=null;getterThread=null;
 }catch(e){fail(e,'getter_leave',this);}}
}));
hooks.push(Interceptor.attach(base.add(0x9a44c0),{
 onEnter(args){this.chosen=false;if(done||getter===null||!args[0].equals(qsa))return;
  try{if(this.threadId!==getterThread||metricDepth!==0||args[2].toUInt32()!==1)
   throw Error('Initial getter metric mode/thread');
   metricDepth=1;this.chosen=true;callLog.push({kind:'metric',getter_index:getter,
    step:qsa.add(4).readU32(),return_rva:this.returnAddress.sub(base).toString()});
  }catch(e){fail(e,'metric_enter',this);}},
 onLeave(){if(!this.chosen||done)return;try{if(metricDepth!==1||forceDepth!==0)
  throw Error('Initial metric return order');metricDepth=0;}catch(e){fail(e,'metric_leave',this);}}
}));
hooks.push(Interceptor.attach(base.add(0xb7280),{
 onEnter(args){this.chosen=false;if(done||getter===null||metricDepth!==1||
  !args[0].equals(qsa))return;try{
  if(this.threadId!==getterThread||forceDepth!==0||args[2].toUInt32()!==0)
   throw Error('Initial getter force mode/thread');
  forceDepth=1;forceCount++;this.chosen=true;
  callLog.push({kind:'force',getter_index:getter,step:qsa.add(4).readU32(),
   refresh:args[2].toUInt32(),return_rva:this.returnAddress.sub(base).toString()});
  packet.call(this,'force_before');
 }catch(e){fail(e,'force_enter',this);}},
 onLeave(){if(!this.chosen||done)return;try{if(forceDepth!==1||metricDepth!==1)
  throw Error('Initial force return order');packet.call(this,'force_after');forceDepth=0;
 }catch(e){fail(e,'force_leave',this);}}
}));
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){this.chosen=false;if(done||firstStep||!args[0].equals(qsa)||
  qsa.add(0x258).readU32()!==0)return;
  try{if(!setupSeen||getter!==null||metricDepth!==0||forceDepth!==0||
   args[1].toUInt32()!==1||
   !this.returnAddress.equals(base.add(0x9a09bc))||
   qsa.add(4).readU32()!==0xffffffff||getterCount!==forceCount)
   throw Error('First Case-0 integration sequence');
   firstStep=true;this.chosen=true;packet.call(this,'step_before');
  }catch(e){fail(e,'step_enter',this);}},
 onLeave(){if(!this.chosen||done)return;try{
  if(stepDone||qsa.add(4).readU32()!==0)throw Error('First integration return');
  packet.call(this,'step_after');stepDone=true;done=true;
  send({kind:'complete',test_id:0,qsa:qsa.toString(),thread:this.threadId,
   getter_count:getterCount,force_count:forceCount,event_count:eventCount,
   call_log:callLog,phases:['setup_exit','getters','step_before','step_after']});stop();
  }catch(e){fail(e,'step_leave',this);}}
}));
send({kind:'armed',qsa:qsa.toString(),target:'case0_initial_getters',max_getters:4,
 max_events:12,selected_bulk_sections:selectedSections});
