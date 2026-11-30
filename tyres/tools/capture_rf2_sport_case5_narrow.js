/* Read-only selected case-5 node and complete persisted rotation state. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const stateBytes=cfg.nodes*cfg.layers*cfg.sections*0xb0;
const cellCount=cfg.sections*(cfg.nodes-1),cellSize=0xbf8,chunkCells=512;
const rotationBytes=10*9*8,cellPacketBytes=8*8+rotationBytes;
const chunks=Math.ceil(cellCount/chunkCells);
const selected=new Set(cfg.counters),last=cfg.counters[cfg.counters.length-1];
let inside=false,thread=null,ordinal=0,done=false,state0=null,profile0=null,cells0=null;
const hooks=[];
function bytes(p,n){if(n<=0||n>2400000||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Pointer bound');return p.readByteArray(n);}
function hex(p,n){return Array.from(new Uint8Array(bytes(p,n)),x=>x.toString(16).padStart(2,'0')).join('');}
function stop(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e),ordinal});stop();}
function gate(){
 if(!qsa.equals(controller.add(0x16a8))||!controller.readPointer().equals(base.add(0xf9ba58))||
    controller.add(0x23a4).readU8()!==1||qsa.readU8()!==0||qsa.add(0x40).readU8()!==1||
    qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
    qsa.add(0xb40).readU32()!==cfg.nodes||qsa.add(0x258).readU32()!==5||
    qsa.add(0x48).readDouble()!==cfg.axes[0]+101325||
    qsa.add(0x60).readDouble()!==cfg.axes[1]||qsa.add(0x68).readDouble()!==0)
  throw Error('Sport case-5 identity/axes');
 for(let i=0;i<3;i++){const b=qsa.add([0xac8,0xaf0,0xb18][i]).readPointer();
  if(b.isNull()||qsa.add([0xad0,0xaf8,0xb20][i]).readPointer().sub(b).compare(ptr(16))!==0||
     b.readDouble()!==cfg.axes[i])throw Error('Sport one-point axis');}
 const state=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 const cells=qsa.add(0x168).readPointer(),cellEnd=qsa.add(0x170).readPointer();
 if(state.isNull()||end.sub(state).compare(ptr(stateBytes))!==0||profile.isNull()||
    profileEnd.sub(profile).compare(ptr(cfg.nodes*0x2d0))!==0||cells.isNull()||
    cellEnd.sub(cells).compare(ptr(cellCount*cellSize))!==0||
    state0!==null&&!state.equals(state0)||profile0!==null&&!profile.equals(profile0)||
    cells0!==null&&!cells.equals(cells0))
  throw Error('Sport state/profile/cell allocation');
 state0=state;profile0=profile;cells0=cells;return [state,cells];
}
function packet(counter,phase){
 const [state,cells]=gate();if(qsa.add(4).readU32()!==counter||thread===null)
  throw Error('Midpoint counter/thread');
 const entries=[[qsa,0x2a0,'qsa_header'],[base.add(0x4d1bfb0),0x30,'scheduler_globals'],
  [state,stateBytes,'states']];
 let total=0;const rows=[];for(const [p,size,label] of entries){const b=bytes(p,size);
  rows.push({label,address:p.toString(),offset:total,size,bytes:b});total+=size;}
 const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 send({kind:'stage',phase:'counter'+counter+'_'+phase,counter,test_id:5,thread,
  qsa:qsa.toString(),controller:controller.toString(),state_begin:state.toString(),
  profile_begin:profile0.toString(),total_bytes:total,
  ranges:rows.map(({bytes,...row})=>row)},raw.buffer);
 // Capture all persisted 9-double rotations in the ten tetra records of
 // each cell. The native cell layout is 0x108 + tetra*0x118.
 for(let chunk=0;chunk<chunks;chunk++){
  const count=Math.min(chunkCells,cellCount-chunk*chunkCells);
  const out=new Uint8Array(count*cellPacketBytes);
  for(let c=0;c<count;c++){
   const cell=cells.add((chunk*chunkCells+c)*cellSize);
   out.set(new Uint8Array(bytes(cell,64)),c*cellPacketBytes);
   for(let t=0;t<10;t++){
    const at=cell.add(0x108+t*0x118);
    out.set(new Uint8Array(bytes(at,9*8)),c*cellPacketBytes+64+t*9*8);
   }
  }
  send({kind:'rotation_chunk',phase:'counter'+counter+'_'+phase,counter,
    chunk,cells:count,test_id:5,thread,qsa:qsa.toString(),
    controller:controller.toString(),state_begin:state.toString(),
    cells_begin:cells.toString(),total_bytes:out.byteLength},out.buffer);
 }
}
for(const [name,rva,signature] of [['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157'],
 ['force',0xb82e0,'488bc4f20f114810555657415441'],
 ['bulk',0xba210,'48895c2408555657415641574883'],
 ['bulk_caller',0xb84f8,'e8131d0000']])
 if(hex(base.add(rva),signature.length/2)!==signature)throw Error(name+' code signature changed');
if(!Array.isArray(cfg.counters)||cfg.counters.join(',')!=='64,65,95,96,97,128'||
   !qsa.equals(controller.add(0x16a8))||controller.add(0x23a4).readU8()!==0||
   qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||
   qsa.add(0xb40).readU32()!==cfg.nodes)throw Error('Require idle Sport controller');
const compact=qsa.add(0xb48).readPointer();
if(compact.isNull()||hex(compact,cfg.compact_hex.length/2)!==cfg.compact_hex)
 throw Error('Source lookup changed');
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){this.selected=!done&&args[0].equals(qsa)&&args[1].toUInt32()===5;
  if(!this.selected)return;
  if(inside||thread!==null&&this.threadId!==thread)fail(Error('Case-5 reentry/thread'));
  else inside=true;},
 onLeave(ret){if(!this.selected||done)return;inside=false;
  // A zero return ends one frame of the continuing case-5 solve.
  if((ret.toUInt32()&0xff)!==1)return;
  if(ordinal<=last)fail(Error('Case-5 succeeded before target counter'));}
}));
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){this.selected=false;if(done||!inside||!args[0].equals(qsa))return;
  try{
   if(args[1].toUInt32()!==0||!this.returnAddress.equals(base.add(0x9a09bc))||
      thread!==null&&this.threadId!==thread||ordinal>last+1||
      qsa.add(4).readU32()!==((ordinal-1)>>>0))
    throw Error('Case-5 step callsite/thread/sequence');
   if(thread===null)thread=this.threadId;
   // The caller's scheduler ran after the previous step returned.
   const prior=ordinal-1;
   if(selected.has(prior))packet(prior,'scheduled');
   // Step 512 has finished; the next call observes its scheduled state before
   // step 513 begins. Detach here so this recorder has a fixed capture bound.
   if(ordinal===last+1){done=true;
    send({kind:'complete',test_id:5,thread,qsa:qsa.toString(),
          counters:cfg.counters,steps_seen:ordinal});stop();return;}
   this.selected=true;
  }catch(e){fail(e);}
 },
 onLeave(){if(!this.selected||done)return;
  try{if(qsa.add(4).readU32()!==ordinal)throw Error('Case-5 post-step counter');
      if(selected.has(ordinal))packet(ordinal,'exit');
      ordinal++;if(ordinal>last+1)throw Error('Step scan bound');}
  catch(e){fail(e);}
 }
}));
send({kind:'armed',qsa:qsa.toString(),test_id:5,counters:cfg.counters,
      max_steps:last+2,phases:cfg.counters.length*2,
      rotation_chunks:cfg.counters.length*2*chunks});
