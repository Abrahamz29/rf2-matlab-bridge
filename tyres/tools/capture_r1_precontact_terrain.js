/* One selected R1 9ac770 -> 98f150 -> aac590 read-only observation. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
let owner=null,frame=null,terrain=null,expectedTerrain=null,callerTerrain=null,ownerMode=null,terrainShape=null;
let entry=null,materials=null,output=null,gridOutput=null,correctedGrid=null,triangles=0,consumed=0,finished=false;
let phase=0,caller=null;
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
  if(phase!==2||!entry||!materials||!output||!gridOutput||!correctedGrid||consumed!==triangles)throw Error('Incomplete terrain producer invocation');
  send(entry.metadata,entry.raw);send(materials.metadata,materials.raw);
  send(output.metadata,output.raw);send(gridOutput.metadata,gridOutput.raw);
  send(correctedGrid.metadata,correctedGrid.raw);
  finished=true;send({kind:'complete',runtime:runtime.toString(),thread:owner,
   caller_return:caller.toString(),triangles,consumed});stop();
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
hooks.push(Interceptor.attach(base.add(0x990765),{onEnter(){
 if(finished||!gridOutput||correctedGrid||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(!this.context.rbp.equals(frame)||!this.context.r15.equals(terrain)||
     this.context.r12.toUInt32()!==0||
     !this.context.r14.equals(frame.add(0xf0+392))||
     !this.context.rsi.equals(frame.add(0x418+1176)))
    throw Error('Post-height grid identity/49 iterations');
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
send({kind:'armed',runtime:runtime.toString()});
