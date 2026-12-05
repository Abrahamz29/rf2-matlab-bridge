/* Bounded first Case7 fixed-force step after 70 preceding Patch tests. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const count=cfg.nodes*cfg.layers*cfg.sections,stateBytes=count*0xb0;
const phases=['step_entry','force_entry','feedback_entry','feedback_exit','force_exit'];
let insideTest=false,chosen=false,chosenThread=null,stage=0,done=false,setupDone=false;
const hooks=[];
function checked(p,size){if(size<=0||size>5300000||p.compare(ptr('0x10000'))<0||
 p.add(size).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');
 return p.readByteArray(size);}
function hex(p,size){return Array.from(new Uint8Array(checked(p,size)),x=>x.toString(16).padStart(2,'0')).join('');}
function detach(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e),stage});detach();}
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
  // QSA writes the lookup during earlier structural tests; check at idle only.
  const legacy=qsa.add(0xb48).readPointer();
  if(legacy.isNull()||hex(legacy,cfg.compact_hex.length/2)!==cfg.compact_hex)
   throw Error('Source compact lookup');
 }
}
let state0=null,profile0=null;
function bounds(){
 const state=qsa.add(0x150).readPointer(),stateEnd=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(state.isNull()||stateEnd.sub(state).compare(ptr(stateBytes))!==0||
    profile.isNull()||profileEnd.sub(profile).compare(ptr(cfg.nodes*0x2d0))!==0)
  throw Error('Sport state/profile vector bounds');
 if(state0!==null&&!state.equals(state0))throw Error('State allocation moved');
 if(profile0!==null&&!profile.equals(profile0))throw Error('Profile allocation moved');
 state0=state;profile0=profile;
 return [state,profile];
}
function packet(phase){
 gate(true);
 if(qsa.add(0x258).readU32()!==75||qsa.add(0x40).readU8()!==1)
  throw Error('Contact case 7 not prepared');
 const counter=qsa.add(4).readU32();
 if(counter!==(phase==='step_entry'?0xffffffff:0))
  throw Error('First contact solver step counter');
 const [state,profile]=bounds();
 const recordBase=qsa.add(0x3d8).readPointer(),recordEnd=qsa.add(0x3e0).readPointer();
 if(recordBase.isNull()||recordEnd.sub(recordBase).compare(ptr(110*0xb8))<0)
  throw Error('Contact record vector bound');
 const header=recordBase.add(70*0xb8),samples=header.add(0xa0).readPointer();
 const sampleEnd=header.add(0xa8).readPointer(),sampleBytes=cfg.nodes*13*0x20;
 if(samples.isNull()||sampleEnd.sub(samples).compare(ptr(sampleBytes))!==0)
  throw Error('Contact sample vector bound');
 const entries=[[qsa,0x2a0,'qsa_header'],
                [qsa.add(0x3d8),0x28,'qsa_contact_controls'],
                [base.add(0x4d1bfb0),0x30,'scheduler_globals'],
                [header,0xb8,'record_header'],
                [samples,sampleBytes,'record_samples'],
                [state,stateBytes,'states']];
 if(phase==='step_entry')entries.push([profile,cfg.nodes*0x2d0,'profile']);
 let total=0;const rows=[];
 for(const [p,size,label] of entries){
  const bytes=checked(p,size);rows.push({address:p.toString(),offset:total,size,label,bytes});
  total+=size;
 }
 if(total>2300000)throw Error('Stage packet ceiling');
 const raw=new Uint8Array(total);
 for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 send({kind:'stage',phase,qsa:qsa.toString(),controller:controller.toString(),
       thread:chosenThread,test_id:75,step:0,state_begin:state.toString(),
       profile_begin:profile.toString(),total_bytes:total,
       ranges:rows.map(({bytes,...row})=>row)},raw.buffer);
}
for(const [name,rva,signature] of [
 ['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157'],
 ['force',0xb82e0,'488bc4f20f114810555657415441'],
 ['feedback',0x991540,'40534883ec30f20f10919800']]){
 if(hex(base.add(rva),signature.length/2)!==signature)
  throw Error(name+' code signature differs');
}
gate(false);
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){
  const requested=args[1].toUInt32();
  this.setup=!done&&args[0].equals(qsa)&&requested===75&&
             qsa.add(0x258).readU32()!==75&&!setupDone;
  this.selected=!done&&args[0].equals(qsa)&&requested===75&&
                qsa.add(0x258).readU32()===75;
  if(!this.selected){
   if(!done&&!this.setup&&controller.add(0x23a4).readU8()===1&&
      args[0].equals(qsa)&&args[1].toUInt32()>75&&
      args[1].toUInt32()<1000000&&stage<5)
    fail(Error('Contact case 7 passed without first-step oracle'));
   return;
  }
  if(!setupDone||insideTest||chosenThread!==null&&chosenThread!==this.threadId)
   fail(Error('Contact test call/thread changed'));
  else insideTest=true;
 },
 onLeave(){
  if(this.setup&&!done){
   try{
    if(setupDone||stage!==0)throw Error('Duplicate/late Case7 setup');
    gate(true);
    const raw=checked(qsa,0x2a0);
    if(qsa.add(0x258).readU32()!==75||
       qsa.add(0xb8).readDouble()!==-2500.0||
       qsa.add(0xc0).readDouble()!==0.0)
      throw Error('Case7 fixed-force setup not selected');
    setupDone=true;
    send({kind:'setup',test_id:75,qsa:qsa.toString(),controller:controller.toString(),
          thread:this.threadId,total_bytes:0x2a0},raw);
   }catch(e){fail(e);}
  }
  if(this.selected)insideTest=false;
 }
}));
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){
  this.selected=false;
  if(done||chosen||!insideTest||!args[0].equals(qsa))return;
  try{
   if(args[1].toUInt32()!==0||qsa.add(0x258).readU32()!==75||
      !this.returnAddress.equals(base.add(0x9a09bc)))
    throw Error('First contact step callsite/mode');
   chosenThread=this.threadId;chosen=true;this.selected=true;
   packet('step_entry');stage=1;
  }catch(e){fail(e);}
 },
 onLeave(){if(this.selected&&!done&&stage!==5)fail(Error('First step returned before force oracle'));}
}));
hooks.push(Interceptor.attach(base.add(0xb82e0),{
 onEnter(args){
  this.selected=false;
  if(done||!chosen||stage!==1||!args[0].equals(qsa))return;
  try{
   if(this.threadId!==chosenThread||
      !this.returnAddress.equals(base.add(0x9a3edd)))
    throw Error('Force callsite/thread');
   packet('force_entry');stage=2;this.selected=true;
  }catch(e){fail(e);}
 },
 onLeave(){
  if(!this.selected||done)return;
  try{
   if(stage!==4||this.threadId!==chosenThread)throw Error('Feedback/force phase order');
   packet('force_exit');stage=5;done=true;
   send({kind:'complete',qsa:qsa.toString(),thread:chosenThread,test_id:75,phases});
   detach();
  }catch(e){fail(e);}
 }
}));
hooks.push(Interceptor.attach(base.add(0x991540),{
 onEnter(args){
  this.selected=false;
  if(done||!chosen||stage!==2||!args[0].equals(qsa))return;
  try{
   if(this.threadId!==chosenThread)throw Error('Feedback call thread');
   packet('feedback_entry');stage=3;this.selected=true;
  }catch(e){fail(e);}
 },
 onLeave(){
  if(!this.selected||done)return;
  try{
   if(stage!==3||this.threadId!==chosenThread)throw Error('Feedback phase order');
   packet('feedback_exit');stage=4;
  }catch(e){fail(e);}
 }
}));
send({kind:'armed',qsa:qsa.toString(),test_id:75});
