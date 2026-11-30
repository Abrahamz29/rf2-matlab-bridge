/* Same-call Sport225 ID5 step-512 bulk rotation-refresh oracle. Read-only. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const nodeCount=cfg.nodes*cfg.layers*cfg.sections,stateBytes=nodeCount*0xb0;
const cellCount=cfg.sections*(cfg.nodes-1),cellSize=0xbf8,chunkCells=512;
const chunks=Math.ceil(cellCount/chunkCells);
let insideTest=false,chosenThread=null,seen=0,current=null,done=false;
let state0=null,cells0=null;const hooks=[];
function checked(p,size){
 if(size<=0||size>3000000||p.compare(ptr('0x10000'))<0||
    p.add(size).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');
 return p.readByteArray(size);
}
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
  throw Error('Sport bulk dimensions/mode');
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
 const state=qsa.add(0x150).readPointer(),stateEnd=qsa.add(0x158).readPointer();
 const cells=qsa.add(0x168).readPointer(),cellEnd=qsa.add(0x170).readPointer();
 if(state.isNull()||stateEnd.sub(state).compare(ptr(stateBytes))!==0||
    cells.isNull()||cellEnd.sub(cells).compare(ptr(cellCount*cellSize))!==0)
  throw Error('Bulk state/cell vector bounds');
 if(state0!==null&&!state.equals(state0)||cells0!==null&&!cells.equals(cells0))
  throw Error('Bulk allocation moved');
 state0=state;cells0=cells;
 return [state,cells];
}
function emit(name,address,raw,groups){
 const [state,cells]=bounds();
 send({kind:'bulk_history_packet',name,test_id:5,step:cfg.target_step,
       thread:chosenThread,qsa:qsa.toString(),controller:controller.toString(),
       state_begin:state.toString(),cells_begin:cells.toString(),
       address:address.toString(),total_bytes:raw.byteLength,
       ...(groups?{group_counts:groups}:{})},raw);
}
function emitState(name){
 gate(true);
 if(qsa.add(0x258).readU32()!==5||qsa.add(4).readU32()!==cfg.target_step||
    qsa.add(0x40).readU8()!==1)throw Error('Bulk test/step/fixed-gas changed');
 const [state]=bounds(),raw=new Uint8Array(0x2a0+stateBytes);
 raw.set(new Uint8Array(checked(qsa,0x2a0)),0);
 raw.set(new Uint8Array(checked(state,stateBytes)),0x2a0);
 emit(name,qsa,raw.buffer);
}
function emitGroups(){
 const [state,cells]=bounds();
 const raw=new Uint8Array(cellCount*8),counts=[];
 let offset=0;
 for(let group=0;group<8;group++){
  const b=qsa.add(0x180+group*0x18).readPointer();
  const e=qsa.add(0x188+group*0x18).readPointer();
  if(b.isNull()&&e.isNull()){counts.push(0);continue;}
  if(b.isNull()||e.isNull()||e.compare(b)<0||e.sub(b).compare(ptr(cellCount*8))>0||
     e.sub(b).toUInt32()%8!==0)throw Error('Bulk color-vector bound');
  const size=e.sub(b).toUInt32();counts.push(size/8);
  if(size){raw.set(new Uint8Array(checked(b,size)),offset);offset+=size;}
 }
 if(offset!==raw.length)throw Error('Bulk color partition total');
 if(counts.join(',')!=='1464,1464,0,0,1464,1464,0,0')
  throw Error('Bulk color partition shape');
 emit('groups',qsa.add(0x180),raw.buffer,counts);
}
function emitCells(){
 const [,cells]=bounds();
 for(let i=0;i<chunks;i++){
  const n=Math.min(chunkCells,cellCount-i*chunkCells);
  const at=cells.add(i*chunkCells*cellSize);
  emit('cells-'+String(i).padStart(2,'0'),at,checked(at,n*cellSize));
 }
}
for(const [name,rva,signature] of [
 ['caller',0x99f260,'488bc44c8940188950104889480855'],
 ['step',0x9a3cd0,'488bc45556574154415541564157'],
 ['force',0xb82e0,'488bc4f20f114810555657415441'],
 ['bulk',0xba210,'48895c2408555657415641574883'],
 ['bulk_caller',0xb84f8,'e8131d0000']]){
 if(hex(base.add(rva),signature.length/2)!==signature)
  throw Error(name+' code signature differs');
}
gate(false);
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){
  this.selected=!done&&args[0].equals(qsa)&&args[1].toUInt32()===5;
  if(!this.selected){
   if(!done&&controller.add(0x23a4).readU8()===1&&args[0].equals(qsa)&&
      args[1].toUInt32()>5)fail(Error('ID5 ended before bulk target'));
   return;
  }
  if(insideTest||chosenThread!==null&&chosenThread!==this.threadId)
   fail(Error('Bulk test call/thread changed'));
  else insideTest=true;
 },
 onLeave(){if(this.selected)insideTest=false;}
}));
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){
  if(done||!insideTest||!args[0].equals(qsa))return;
  try{
   if(chosenThread!==null&&this.threadId!==chosenThread||
      args[1].toUInt32()!==0||!this.returnAddress.equals(base.add(0x9a09bc))||
      qsa.add(0x258).readU32()!==5)throw Error('Bulk step callsite/thread/mode');
   if(qsa.add(4).readU32()!==((seen-1)>>>0))throw Error('Bulk step sequence');
   if(seen>=cfg.max_steps)throw Error('Bulk step scan bound');
   chosenThread=this.threadId;
   current={ordinal:seen,bulkSeen:false};seen++;
  }catch(e){fail(e);}
 }
}));
hooks.push(Interceptor.attach(base.add(0xba210),{
 onEnter(args){
  this.selected=false;
  if(done||!current||current.ordinal!==cfg.target_step||!args[0].equals(qsa))return;
  try{
   if(this.threadId!==chosenThread||current.bulkSeen||
      !this.returnAddress.equals(base.add(0xb84fd))||
      qsa.add(4).readU32()!==cfg.target_step||(args[1].toUInt32()&0xff)!==1)
    throw Error('Bulk target call/thread/refresh flag');
   emitState('pre');
   this.selected=true;current.bulkSeen=true;
  }catch(e){fail(e);}
 },
 onLeave(){
  if(!this.selected||done)return;
  try{
   emitGroups();emitCells();emitState('post');done=true;
   send({kind:'complete',qsa:qsa.toString(),thread:chosenThread,
         test_id:5,step:cfg.target_step,scanned_steps:seen,packet_count:chunks+3});
   detach();
  }catch(e){fail(e);}
 }
}));
send({kind:'armed',qsa:qsa.toString(),test_id:5,target_step:cfg.target_step,
      max_steps:cfg.max_steps,packet_count:chunks+3});
