/* Opt-in, bounded one-triangle BVH input/output oracle. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
let owner=null,frame=null,pending=null,firstEmpty=null,finished=false,emptyCount=0;
function stop(){for(const h of hooks)h.detach();}
function fail(e){if(finished)return;finished=true;send({kind:'failure',error:String(e)});stop();}
function read(p,n){if(n<=0||n>90848||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded read');return p.readByteArray(n);}
function packet(phase,entries,info,limit){let total=0;const ranges=[];
 for(const [p,n,label] of entries){const bytes=read(p,n);ranges.push({address:p.toString(),offset:total,size:n,label,bytes});total+=n;}
 if(total>limit)throw Error('Phase byte budget');const raw=new Uint8Array(total);
 for(const x of ranges)raw.set(new Uint8Array(x.bytes),x.offset);
 return {metadata:{kind:'snapshot',phase,runtime:runtime.toString(),thread:owner,frame:frame?frame.toString():null,
  ...info,total_bytes:total,ranges:ranges.map(({bytes,...x})=>x)},raw:raw.buffer};}
function finish(pair,result){for(const p of pair)send(p.metadata,p.raw);
 finished=true;send({kind:'complete',result,empty_triangles:emptyCount});stop();}
for(const s of cfg.signatures){const b=new Uint8Array(read(base.add(s.rva),s.hex.length/2));
 if(Array.from(b,x=>x.toString(16).padStart(2,'0')).join('')!==s.hex)throw Error('Code signature mismatch');}
hooks.push(Interceptor.attach(base.add(0x98f150),{
 onEnter(args){this.chosen=false;if(finished||!args[0].equals(runtime))return;
  if(owner!==null){fail('Nested matching invocation');return;}owner=this.threadId;this.chosen=true;},
 onLeave(){if(!this.chosen||finished)return;try{
  if(pending)throw Error('Unmatched triangle helper');
  if(firstEmpty){finish(firstEmpty,'all_observed_triangles_empty');return;}
  const a=runtime.add(0xda0).readPointer(),b=runtime.add(0xda8).readPointer();
  if(!a.equals(b))throw Error('Nonempty triangle list without helper hook');
  finish([packet('empty_list',[[runtime.add(0xda0),16,'empty triangle vector']],{},33000)],'empty_triangle_list');
 }catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x99117c),{onEnter(){
 if(finished||owner===null||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(pending)throw Error('Nested triangle helper');if(frame!==null&&!frame.equals(this.context.rbp))throw Error('Caller frame changed');
  frame=this.context.rbp;
  if(!this.context.rcx.equals(runtime.add(0xde8))||!this.context.rsp.add(0x20).readPointer().equals(runtime.add(0xdb8)))throw Error('Helper arguments');
  const listBegin=runtime.add(0xda0).readPointer(),listEnd=runtime.add(0xda8).readPointer(),ordinal=this.context.r14.toUInt32();
  if(listEnd.compare(listBegin)<0||listEnd.sub(listBegin).compare(ptr(512*8))>0)throw Error('Triangle list bound');
  const size=listEnd.sub(listBegin).toUInt32();if(size%8||ordinal>=size/8||ordinal!==emptyCount)throw Error('Triangle ordinal');
  const primitive=this.context.rsi;if(!listBegin.add(ordinal*8).readPointer().equals(primitive))throw Error('Triangle pointer membership');
  const positions=[this.context.rdx,this.context.r8,this.context.r9],allocation=this.context.r15.add(0x98).readPointer();
  read(primitive,12);const indices=[0,1,2].map(i=>primitive.add(i*4).readU32());
  for(let i=0;i<3;i++)if(!positions[i].equals(allocation.add(indices[i]*64+24)))throw Error('Vertex pointer derivation');
  const header=runtime.add(0xde8),root=header.readPointer(),nodes=runtime.add(0xdf0).readU32();
  const segments=runtime.add(0xdf8).readPointer(),map=runtime.add(0xe08).readPointer();
  if(nodes<1||nodes>2048||root.and(ptr(7)).toUInt32()||segments.and(ptr(7)).toUInt32()||map.and(ptr(1)).toUInt32())throw Error('BVH allocation bound');
  const info={ordinal,triangle_count:size/8,primitive:primitive.toString(),positions:positions.map(p=>p.toString()),
   vertex_indices:indices,vertex_allocation:allocation.toString(),node_count:nodes};
  const entries=[[header,40,'BVH container'],[root,nodes*32,'BVH nodes'],[segments,504*48,'prepared segments'],[map,504*2,'segment pool IDs']];
  for(let i=0;i<3;i++)entries.push([positions[i],24,'triangle vertex '+i]);
  pending={info,input:packet('full_tree_input',entries,info,90848),header:read(header,40),listBegin,listEnd};
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x991181),{onEnter(){
 if(finished||!pending||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(!this.context.rbp.equals(frame)||!this.context.rsi.equals(ptr(pending.info.primitive)))throw Error('Helper return identity');
  if(!runtime.add(0xda0).readPointer().equals(pending.listBegin)||!runtime.add(0xda8).readPointer().equals(pending.listEnd))throw Error('Triangle vector changed');
  const now=new Uint8Array(read(runtime.add(0xde8),40)),old=new Uint8Array(pending.header);
  if(now.some((x,i)=>x!==old[i]))throw Error('BVH header changed');
  const begin=runtime.add(0xdb8).readPointer(),end=runtime.add(0xdc0).readPointer();
  if(end.compare(begin)<0||end.sub(begin).compare(ptr(504*64))>0)throw Error('Candidate vector bound');
  const size=end.sub(begin).toUInt32();if(size%64||begin.and(ptr(7)).toUInt32()||runtime.add(0x700).readU32()!==504)throw Error('Candidate pool layout');
  const entries=[[runtime.add(0xdb8),16,'candidate vector'],[runtime.add(0x700),4,'pool count']];
  if(size)entries.push([begin,size,'candidate records']);
  const output=packet('triangle_output',entries,{...pending.info,record_count:size/64},33000);
  const pair=[pending.input,output];pending=null;
  if(size){finish(pair,'nonempty_triangle');return;}
  emptyCount++;if(firstEmpty===null)firstEmpty=pair;
 }catch(e){fail(e);}
}}));
send({kind:'armed',runtime:runtime.toString()});
