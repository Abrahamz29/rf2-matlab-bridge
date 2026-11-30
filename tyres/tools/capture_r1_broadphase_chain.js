/* One selected R1 9ac770 -> 98f150 -> aac590 and six aaac90 rows. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
let owner=null,frame=null,terrain=null,expectedTerrain=null,callerTerrain=null,ownerMode=null,terrainShape=null;
let entry=null,materials=null,output=null,gridOutput=null,heightInputs=null,correctedGrid=null,triangles=0,consumed=0,finished=false;
let phase=0,caller=null;
let bvhSnapshot=null,currentRow=null;
const broadRows=[];
const heightTrace=Array.from({length:49},()=>({firstArgs:null,firstReturn:null,secondArgs:null,secondReturn:null}));
function stop(){for(const h of hooks)h.detach();}
function fail(e){if(finished)return;finished=true;send({kind:'failure',error:String(e)});stop();}
function read(p,n){if(!Number.isInteger(n)||n<1||n>262144||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded canonical read');return p.readByteArray(n);}
function packet(phase,entries,info,ceiling){let size=0;const ranges=[];
 for(const [p,n,label] of entries){const bytes=read(p,n);ranges.push({address:p.toString(),offset:size,size:n,label,bytes});size+=n;}
 if(size>ceiling)throw Error('Phase budget');const raw=new Uint8Array(size);
 for(const r of ranges)raw.set(new Uint8Array(r.bytes),r.offset);
 return {metadata:{kind:'snapshot',phase,runtime:runtime.toString(),thread:owner,frame:frame.toString(),
  terrain:terrain.toString(),image_base:base.toString(),caller_r9:callerTerrain.toString(),
  caller_return:caller.toString(),...info,total_bytes:size,
  ranges:ranges.map(({bytes,...rest})=>rest)},raw:raw.buffer};}
function xmmLow64(value){if(!(value instanceof ArrayBuffer)||value.byteLength<8)throw Error('XMM3 unavailable');
 return Array.from(new Uint8Array(value.slice(0,8)),v=>v.toString(16).padStart(2,'0')).join('');}
function xmmBytes(value,size){if(!(value instanceof ArrayBuffer)||value.byteLength<size)throw Error('XMM lane unavailable');
 return new Uint8Array(value.slice(0,size));}
function heightSlot(context){if(finished||!gridOutput||correctedGrid||context.rdi.compare(runtime)!==0||
   context.rbp.compare(frame)!==0||context.r15.compare(terrain)!==0||context.r12.toUInt32()<1||
   context.r12.toUInt32()>49)throw Error('Height helper invocation identity');
 const slot=49-context.r12.toUInt32();
 if(!context.r14.equals(frame.add(0xf0+slot*8))||!context.rsi.equals(frame.add(0x418+slot*24))||
    context.r14.readPointer().isNull())throw Error('Height helper slot/pointer');
 return slot;}
function recordHeight(context,field,value){const slot=heightSlot(context),record=heightTrace[slot];
 if(record[field]!==null)throw Error('Repeated height helper lane');record[field]=value;}
function heightPacket(){const globalBase=base.add(0x1da12c8).readPointer();
 const raw=new Uint8Array(24+49*64),view=new DataView(raw.buffer);
 raw.set(new Uint8Array(read(base.add(0x1da12c8),8)),0);
 raw.set(new Uint8Array(read(base.add(0x100b148),8)),8);
 raw.set(new Uint8Array(read(base.add(0x100a4b0),4)),16);
 view.setUint32(20,49,true);
 const primitiveBase=ptr(terrainShape.primitiveBase),primitiveEnd=primitiveBase.add(terrainShape.primitives*24);
 let nonnull=0;
 for(let slot=0;slot<49;slot++){
  const p=frame.add(0xf0+slot*8).readPointer(),trace=heightTrace[slot],at=24+slot*64;
  raw.set(new Uint8Array(read(frame.add(0xf0+slot*8),8)),at);
  if(p.isNull()){
   if(Object.values(trace).some(v=>v!==null))throw Error('Null height slot has helper call');
   continue;
  }
  if(globalBase.isNull()||p.compare(primitiveBase)<0||p.compare(primitiveEnd)>=0||
     p.sub(primitiveBase).toUInt32()%24!==0||Object.values(trace).some(v=>v===null))
    throw Error('Height material/trace allocation');
  const id=p.add(0x13).readU8(),material=globalBase.add(id*0xf0);
  view.setUint32(at+8,id,true);
  raw.set(new Uint8Array(read(material.add(0x38),4)),at+12);
  raw.set(new Uint8Array(read(material.add(0x40),8)),at+16);
  raw.set(trace.firstReturn,at+24);raw.set(trace.secondReturn,at+28);
  raw.set(trace.firstArgs,at+32);raw.set(trace.secondArgs,at+48);
  nonnull++;
 }
 return {metadata:{kind:'snapshot',phase:'terrain_height_inputs',runtime:runtime.toString(),
  thread:owner,frame:frame.toString(),terrain:terrain.toString(),image_base:base.toString(),
  caller_r9:callerTerrain.toString(),caller_return:caller.toString(),format:'header24_slots49x64',
  material_base:globalBase.toString(),nonnull_count:nonnull,total_bytes:raw.byteLength,
  source_addresses:{materials:base.add(0x1da12c8).toString(),pi:base.add(0x100b148).toString(),
    k:base.add(0x100a4b0).toString()}},raw:raw.buffer};}
function runtimePacket(name){const raw=read(runtime,0x1408);send({kind:'snapshot',phase:name,
 runtime:runtime.toString(),address:runtime.toString(),thread:owner,caller_return:caller.toString(),
 total_bytes:0x1408},raw);}
for(const s of cfg.signatures){const bytes=new Uint8Array(read(base.add(s.rva),s.hex.length/2));
 if(Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('')!==s.hex)throw Error('Code signature mismatch');}
hooks.push(Interceptor.attach(base.add(0x9ac770),{
 onEnter(args){this.chosen=false;
  if(finished||!args[0].equals(runtime)||!this.returnAddress.equals(base.add(0x7dcff0)))return;
  try{if(phase!==0)throw Error('Repeated selected caller');
   owner=this.threadId;caller=this.returnAddress;phase=1;this.chosen=true;runtimePacket('entry');
  }catch(e){fail(e);}},
 onLeave(){if(this.chosen&&!finished)fail('Selected caller returned before complete collision');}
}));
hooks.push(Interceptor.attach(base.add(0x98f150),{
 onEnter(args){this.chosen=false;
  if(finished||phase!==1||this.threadId!==owner||!args[0].equals(runtime))return;
  try{if(!this.returnAddress.equals(base.add(0x9acbdb)))throw Error('Collision callsite changed');
   runtimePacket('collision');phase=2;
   callerTerrain=args[3];expectedTerrain=args[3].isNull()?base.add(0x4d3d8a0):args[3];
   ownerMode=args[3].isNull()?'global-fallback':'supplied';this.chosen=true;
  }catch(e){fail(e);}},
 onLeave(){if(!this.chosen||finished)return;try{
  if(phase!==2||!entry||!materials||!output||!gridOutput||!heightInputs||!correctedGrid||consumed!==triangles||
     !bvhSnapshot||broadRows.length!==6||broadRows.some(r=>!r.query||!r.buckets)||currentRow!==null)
    throw Error('Incomplete terrain/broadphase invocation');
  send(entry.metadata,entry.raw);send(materials.metadata,materials.raw);
  send(output.metadata,output.raw);send(gridOutput.metadata,gridOutput.raw);
  send(heightInputs.metadata,heightInputs.raw);
  send(correctedGrid.metadata,correctedGrid.raw);
  send(bvhSnapshot.metadata,bvhSnapshot.raw);
  for(const row of broadRows){send(row.query.metadata,row.query.raw);send(row.buckets.metadata,row.buckets.raw);}
  finished=true;send({kind:'complete',runtime:runtime.toString(),thread:owner,
   caller_return:caller.toString(),triangles,consumed,broadphase_rows:6});stop();
 }catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x9906b8),{onEnter(){
 if(finished||phase!==2||owner===null||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(entry||output)throw Error('Repeated terrain producer');
  frame=this.context.rbp;terrain=this.context.r15;
  if(!terrain.equals(expectedTerrain))throw Error('Terrain owner differs from 98f150 R9');
  if(!this.context.rcx.equals(terrain)||!this.context.rdx.equals(this.context.rsp.add(0x40))||
   this.context.r8.toUInt32()!==7||!this.context.rsp.add(0x30).readPointer().equals(runtime.add(0xda0))||
   !this.context.rsp.add(0x20).readPointer().equals(frame.add(0x410))||
   !this.context.rsp.add(0x28).readPointer().equals(frame.add(0xf0)))throw Error('aac590 argument identity');
  const nodes=terrain.add(0x70).readU32(),primitives=terrain.add(0x88).readU32(),vertices=terrain.add(0x8c).readU32();
  if(nodes<1||nodes>2048||primitives<1||primitives>4096||vertices<3||vertices>4096)
   throw Error('Terrain allocation count ceiling');
  const nodeBase=terrain.add(0x68).readPointer(),primitiveBase=terrain.add(0x80).readPointer(),
    vertexBase=terrain.add(0x98).readPointer(),materialBase=terrain.add(0xb0).readPointer();
  terrainShape={nodes,primitives,vertices,nodeBase:nodeBase.toString(),
    primitiveBase:primitiveBase.toString(),vertexBase:vertexBase.toString()};
  const entries=[[terrain,0xa8,'terrain header'],[this.context.rdx,64,'query'],
   [frame.add(0xf0),392,'sample pointer grid'],[frame.add(0x410),1176,'sample position grid'],
   [runtime.add(0xda0),16,'triangle vector header'],
   [nodeBase,nodes*32,'terrain BVH nodes'],[primitiveBase,primitives*24,'terrain primitives'],
   [vertexBase,vertices*64,'terrain vertices']];
  entry=packet('terrain_input',entries,{resolution:7,stack:this.context.rsp.toString(),
    xmm3_low64:xmmLow64(this.context.xmm3),owner_mode:ownerMode,...terrainShape},430000);
  const primitiveBytes=new Uint8Array(entry.raw,1816+nodes*32,primitives*24);let materialCount=0;
  for(let i=0;i<primitives;i++)if(primitiveBytes[i*24+12]&8)
    materialCount=Math.max(materialCount,primitiveBytes[i*24+19]+1);
  if(materialCount&&materialBase.isNull())throw Error('Missing special-grid material array');
  const materialEntries=[[terrain.add(0xb0),8,'material pointer']];
  if(materialCount)materialEntries.push([materialBase,materialCount*4,'material heights']);
  materials=packet('terrain_materials',materialEntries,{material_base:materialBase.toString(),
    material_count:materialCount,primitive_count:primitives},8+256*4);
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x9906bd),{onEnter(){
 if(finished||!entry||output||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(!this.context.rbp.equals(frame)||!this.context.r15.equals(terrain))throw Error('aac590 return identity');
  if(terrain.add(0x70).readU32()!==terrainShape.nodes||terrain.add(0x88).readU32()!==terrainShape.primitives||
   terrain.add(0x8c).readU32()!==terrainShape.vertices||
   !terrain.add(0x68).readPointer().equals(ptr(terrainShape.nodeBase))||
   !terrain.add(0x80).readPointer().equals(ptr(terrainShape.primitiveBase))||
   !terrain.add(0x98).readPointer().equals(ptr(terrainShape.vertexBase))||
   !terrain.add(0xb0).readPointer().equals(ptr(materials.metadata.material_base)))throw Error('Terrain allocation changed');
  const begin=runtime.add(0xda0).readPointer(),end=runtime.add(0xda8).readPointer();
  if(end.compare(begin)<0||end.sub(begin).compare(ptr(512*8))>0||
   end.sub(begin).toUInt32()%8)throw Error('Triangle pointer-vector bound');
  triangles=end.sub(begin).toUInt32()/8;
  const vertexBase=ptr(terrainShape.vertexBase);
  const entries=[[runtime.add(0xda0),16,'triangle vector header']];
  if(triangles)entries.push([begin,triangles*8,'triangle pointers']);
  const indices=[],primitives=[];
  for(let i=0;i<triangles;i++){
   const p=begin.add(i*8).readPointer();primitives.push(p.toString());
   const raw=new DataView(read(p,12));const row=[0,1,2].map(j=>raw.getUint32(j*4,true));
   if(row.some(v=>v>=terrainShape.vertices))throw Error('Vertex index outside captured allocation');indices.push(row);
   entries.push([p,12,'triangle indices '+i]);
   for(let j=0;j<3;j++)entries.push([vertexBase.add(row[j]*64+24),24,'triangle vertex '+i+'.'+j]);
  }
  output=packet('terrain_output',entries,{triangle_count:triangles,vertex_base:vertexBase.toString(),
    primitives,vertex_indices:indices},50000);
  gridOutput=packet('terrain_grid_output',[[frame.add(0xf0),392,'post sample pointer grid'],
    [frame.add(0x410),1176,'post sample position grid']],{},1568);
 }catch(e){fail(e);}
}}));
for(const [rva,field,kind] of [[0x99071f,'firstArgs','args'],[0x990724,'firstReturn','return'],
                                [0x990737,'secondArgs','args'],[0x99073c,'secondReturn','return']])
 hooks.push(Interceptor.attach(base.add(rva),{onEnter(){
  if(finished||!gridOutput||correctedGrid||this.threadId!==owner)return;
  try{recordHeight(this.context,field,kind==='args'
    ?new Uint8Array([...xmmBytes(this.context.xmm1,8),...xmmBytes(this.context.xmm2,8)])
    :xmmBytes(this.context.xmm0,4));}catch(e){fail(e);}
 }}));
hooks.push(Interceptor.attach(base.add(0x990765),{onEnter(){
 if(finished||!gridOutput||correctedGrid||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(!this.context.rbp.equals(frame)||!this.context.r15.equals(terrain)||
     this.context.r12.toUInt32()!==0||
     !this.context.r14.equals(frame.add(0xf0+392))||
     !this.context.rsi.equals(frame.add(0x418+1176)))
    throw Error('Post-height grid identity/49 iterations');
  heightInputs=heightPacket();
  correctedGrid=packet('terrain_grid_corrected',
    [[frame.add(0xf0),392,'corrected pointer grid'],
     [frame.add(0x410),1176,'corrected position grid']],{},1568);
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x99117c),{onEnter(){
 if(finished||!output||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(!this.context.rbp.equals(frame)||!this.context.r15.equals(terrain)||
   this.context.r14.toUInt32()!==consumed||consumed>=triangles||
   !this.context.rsi.equals(ptr(output.metadata.primitives[consumed])))throw Error('Triangle consumption identity');
  consumed++;
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x9907c9),{onEnter(){
 if(finished||!correctedGrid||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(!this.context.rbp.equals(frame)||currentRow!==null||broadRows.length>=6)throw Error('Broadphase row/frame order');
  const row=this.context.r14.toUInt32(),originAddress=this.context.rax.sub(0x138);
  if(row!==broadRows.length*7||!originAddress.equals(frame.add(0x420+row*24)))
    throw Error('Broadphase origin identity');
  currentRow={row,originAddress};
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x9908c4),{onEnter(){
 if(finished||!correctedGrid||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(!currentRow||!this.context.rbp.equals(frame))throw Error('Missing broadphase origin');
  const start=frame.add(0x1b20),end=this.context.rax;
  if(end.compare(start)<0||end.sub(start).compare(ptr(504*4))>0||end.sub(start).toUInt32()%4)
    throw Error('Broadphase index ceiling/alignment');
  const n=end.sub(start).toUInt32()/4;
  if(!bvhSnapshot){
   const root=runtime.add(0xde8).readPointer(),nodes=runtime.add(0xdf0).readU32();
   const segments=runtime.add(0xdf8).readPointer(),map=runtime.add(0xe00).readPointer(),inverse=runtime.add(0xe08).readPointer();
   if(nodes<1||nodes>2048||root.isNull()||segments.isNull()||map.isNull()||inverse.isNull())
    throw Error('Updated BVH allocation');
   bvhSnapshot=packet('segment_bvh',[[runtime.add(0xde8),40,'segment BVH header'],
     [root,nodes*32,'updated segment BVH nodes'],[map,504*2,'source to slot map'],
     [inverse,504*2,'slot to source map'],[runtime.add(0x728),8,'inverse row spacing']],
     {node_count:nodes,root:root.toString(),segments:segments.toString(),mapping:map.toString(),inverse:inverse.toString()},68000);
  }
  const entries=[[frame.sub(0x70),24,'binary32 row query'],[currentRow.originAddress,8,'row origin']];
  if(n)entries.push([start,n*4,'ordered broadphase indices']);
  const map=ptr(bvhSnapshot.metadata.mapping),segments=ptr(bvhSnapshot.metadata.segments),permitted=new Set();
  for(let i=0;i<504;i++)permitted.add(map.add(i*2).readU16());
  const seen=new Set();
  for(let i=0;i<n;i++){
   const id=start.add(i*4).readU32();
   if(!permitted.has(id)||id>4095)throw Error('Broadphase index outside bounded mapping');
   if(!seen.has(id)){entries.push([segments.add(id*48),48,'referenced segment '+id]);seen.add(id);}
  }
  currentRow.n=n;currentRow.start=start;
  currentRow.query=packet('broadphase_query_'+broadRows.length,entries,
    {row:currentRow.row,index_count:n,query_address:frame.sub(0x70).toString(),segment_ids:[...seen]},27000);
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x990a66),{onEnter(){
 if(finished||!correctedGrid||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(!currentRow||!currentRow.query||!this.context.rbp.equals(frame))throw Error('Missing broadphase query');
  const n=currentRow.n,entries=[[frame,48,'six bucket starts'],[frame.add(0x50),48,'six bucket ends']];
  for(let j=0;j<6;j++){
   const a=frame.add(j*8).readPointer(),b=frame.add(0x50+j*8).readPointer();
   const expected=currentRow.start.add((j+1)*n*4);
   if(!a.equals(expected)||b.compare(a)<0||b.sub(a).compare(ptr(n*4))>0||b.sub(a).toUInt32()%4)
    throw Error('Broadphase bucket slab');
   if(!b.equals(a))entries.push([a,b.sub(a).toUInt32(),'ordered bucket '+j]);
  }
  currentRow.buckets=packet('broadphase_buckets_'+broadRows.length,entries,
    {row:currentRow.row,index_count:n},12200);
  broadRows.push(currentRow);currentRow=null;
 }catch(e){fail(e);}
}}));
send({kind:'armed',runtime:runtime.toString()});
